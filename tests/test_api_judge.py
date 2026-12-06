# -*- coding: utf-8 -*-
"""test_api_judge.py — 2단계 API 판정자(tools/api_judge.py, docs/14). 키·네트워크·운영 DB 없이 가짜 클라이언트로.

지키는 것: 원문 전체·다른 판정자 답을 보내지 않음 / 지침 앞부분이 공고마다 같음(캐시) / 어떤 실패든 기록 안 함 /
두 판정자가 모두 성공했을 때만 둘 다 done=True로 기록 / 묵은 묶음·이미 완료한 판정자는 기록 안 함 / 키는 CCJ_ANTHROPIC_API_KEY만.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import api_judge as AJ  # noqa: E402
import clause_resolution as CR  # noqa: E402
from test_r3_dual import IN_AREA, OUTSIDE, SHA, ToolStore, base, d  # noqa: E402,F401 — 픽스처 재사용

OPUS, SONNET = AJ.Judge("claude-opus-5-5", "high"), AJ.Judge("claude-sonnet-5-5", "high")
FACTS = [{"id": "past_happy_housing", "question": "q", "help": "h"}]


def _packet(ids=("aaaa:3:111111111111", "aaaa:12:222222222222"), **kw):
    p = {"format": AJ.PACKET_FORMAT, "sha256": "a" * 64, "title": "시험", "template": "t", "guideline": "지침 원문",
         "answer_format": "옛 답 형식", "basis": {"layers": []}, "facts": FACTS,
         "sentences": [{"sentence_id": i, "page": 3, "sentence": f"문장 {i}", "tier": "required", "layers": ["청년"],
                        "context": {"page": 3, "page_text": "쪽 글"}} for i in ids],
         "full_text": [{"page": 1, "text": "공고 전체 원문 — 보내면 안 됨"}]}
    p.update(kw)
    return p


def _answer(packet, verdict="조건 아님", **over):
    items = [{"sentence_id": s["sentence_id"], "verdict": verdict, "reason": "d) 같은 내용",
              "direction": "좁힘" if verdict == "새 조건" else None, "fact": None} for s in packet["sentences"]]
    return {"verdicts": items, **over}


def _msg(data, stop="end_turn", text=None):
    usage = SimpleNamespace(input_tokens=1000, output_tokens=200, cache_creation_input_tokens=3000, cache_read_input_tokens=0)
    body = text if text is not None else json.dumps(data, ensure_ascii=False)
    return SimpleNamespace(content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=body)],
                           stop_reason=stop, stop_details=None, usage=usage, id="msg_1")


class FakeClient:
    """messages.stream(**요청) → 판정자(모델)별로 정한 응답. 받은 요청을 남긴다."""

    def __init__(self, by_model):
        self.by_model, self.requests = by_model, []
        self.messages = self

    def stream(self, **kw):
        self.requests.append(kw)
        out = self.by_model[kw["model"]]
        if isinstance(out, Exception):
            raise out
        msg = out(kw) if callable(out) else out

        class _S:
            def __enter__(s):
                return s

            def __exit__(s, *a):
                return False

            def get_final_message(s):
                return msg
        return _S()


# ------------------------------------------------------------------ 요청
def test_request_sends_queue_only_with_cached_guideline_and_fixed_schema():
    p1, p2 = _packet(), _packet(ids=("bbbb:5:333333333333",), title="다른 공고")
    r1, r2 = AJ.build_request(p1, OPUS), AJ.build_request(p2, OPUS)
    user = r1["messages"][0]["content"][0]["text"]
    assert "공고 전체 원문" not in user and "옛 답 형식" not in user and "full_text" not in user
    assert "aaaa:3:111111111111" in user and "쪽 글" in user
    assert r1["system"] == r2["system"] and r1["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "지침 원문" in r1["system"][0]["text"] and "대기열 문장" in r1["system"][0]["text"]
    assert r1["output_config"] == r2["output_config"] and r1["output_config"]["effort"] == "high"
    schema = r1["output_config"]["format"]["schema"]
    assert "done" not in schema["properties"] and "findings" not in schema["properties"]   # done은 호출 쪽이 정함
    assert "fallbacks" not in r1 and "thinking" not in r1 and "temperature" not in r1


def test_basis_text_is_sent_when_present():
    r = AJ.build_request(_packet(basis=None, basis_text="판정 틀 글 — 청년 계층 조건 목록"), OPUS)
    payload = json.loads(r["messages"][0]["content"][0]["text"].split("\n\n", 1)[1])
    assert "basis" not in payload and "청년 계층 조건 목록" in payload["basis_text"]
    both = _payload(AJ.build_request(_packet(basis_text="같은 내용 글"), OPUS))      # basis가 있으면 같은 내용 글은 보내지 않음
    assert "basis_text" not in both and both["basis"] == {"layers": []}


def _payload(req):
    return json.loads(req["messages"][0]["content"][0]["text"].split("\n\n", 1)[1])


def test_page_text_is_sent_once_per_page():
    p = _packet(ids=("a:3:1", "a:3:2", "a:4:3"))
    p["sentences"][2]["context"] = {"page": 4, "page_text": "넷째 쪽 글", "prev_page_tail": "셋째 쪽 끝", "heading": "II.›4."}
    u = _payload(AJ.build_request(p, OPUS))
    assert u["pages"] == {"3": "쪽 글", "4": "넷째 쪽 글"} and u["prev_page_tails"] == {"4": "셋째 쪽 끝"}
    assert all("page_text" not in s.get("context", {}) for s in u["sentences"]) and u["sentences"][2]["context"]["heading"] == "II.›4."
    assert json.dumps(u, ensure_ascii=False).count("쪽 글") == 2


def test_system_uses_repository_guideline_when_packet_has_none():
    r = AJ.build_request(_packet(guideline=None), SONNET)
    assert "미분류 문장 판정 지침" in r["system"][0]["text"]


def test_judge_names_and_parsing():
    assert OPUS.name == "api-opus-5-5-high" and AJ.Judge.parse("claude-sonnet-5-5").name == "api-sonnet-5-5-high"
    with pytest.raises(ValueError):
        AJ.Judge.parse("gpt-5:high")
    with pytest.raises(ValueError):
        AJ.Judge.parse("claude-opus-5-5:extreme")


def test_packet_kinds_other_than_sentence_are_refused_without_calling():
    p = _packet()
    p["sentences"][0]["kind"] = "standard"
    client = FakeClient({})
    res = AJ.judge_packet(client, p, [OPUS, SONNET])
    assert not client.requests and not any(r.ok for r in res) and "kind" in res[0].problems[0]
    q = _packet()
    q["sentences"][0]["kind"] = "sentence"
    assert AJ.check_packet(q) == []


# ------------------------------------------------------------------ 답 검증·호출 실패
def test_validate_requires_every_sentence_once_with_valid_words():
    p = _packet()
    ok, probs = AJ.validate(p, _answer(p))
    assert not probs and len(ok) == 2
    ids = [s["sentence_id"] for s in p["sentences"]]
    bad = [
        {"verdicts": [_answer(p)["verdicts"][0]]},                                                     # 빠짐
        {"verdicts": _answer(p)["verdicts"] + [_answer(p)["verdicts"][0]]},                            # 중복
        {"verdicts": _answer(p)["verdicts"] + [{"sentence_id": "x", "verdict": "조건 아님"}]},          # 모르는 id
        {"verdicts": [{**v, "verdict": "아마도"} for v in _answer(p)["verdicts"]]},
        {"verdicts": [{**v, "direction": "옆으로"} for v in _answer(p, "새 조건")["verdicts"]]},
        {"verdicts": [{**v, "fact": "없는사실"} for v in _answer(p, "새 조건")["verdicts"]]},
        {"nope": []}, [],
    ]
    for data in bad:
        assert AJ.validate(p, data)[1], data
    # '조건 아님'에 섞여 온 방향·사실은 버림, '새 조건'의 null 방향은 그대로(기록 때 좁힘으로 침)
    mixed = {"verdicts": [{"sentence_id": ids[0], "verdict": "조건 아님", "reason": "", "direction": "넓힘", "fact": "past_happy_housing"},
                          {"sentence_id": ids[1], "verdict": "새 조건", "reason": "1)", "direction": None, "fact": "past_happy_housing"}]}
    out, probs = AJ.validate(p, mixed)
    assert not probs and (out[0]["direction"], out[0]["fact"]) == (None, None) and out[1]["fact"] == "past_happy_housing"


@pytest.mark.parametrize("resp, why", [
    (RuntimeError("connection reset"), "RuntimeError"),
    (_msg({}, stop="refusal"), "stop_reason=refusal"),
    (_msg({}, stop="max_tokens"), "stop_reason=max_tokens"),
    (_msg(None, text="{깨진 json"), "JSON"),
])
def test_any_call_failure_is_not_ok(resp, why):
    r = AJ.call_judge(FakeClient({OPUS.model: resp}), _packet(), OPUS)
    assert not r.ok and why in r.error


def test_success_records_usage_cost_and_time():
    p = _packet()
    r = AJ.call_judge(FakeClient({OPUS.model: _msg(_answer(p))}), p, OPUS)
    assert r.ok and r.usage["cache_creation_input_tokens"] == 3000
    assert r.cost_usd == pytest.approx((1000 * 4 + 200 * 20 + 3000 * 4 * 1.25) / 1e6)
    row = AJ.run_row(p, r, pair=True)
    assert row["judge"] == "api-opus-5-5-high" and row["cost_usd"] == r.cost_usd and row["new"] == 0


def test_cost_table_and_batch_discount():
    u = {"input_tokens": 1_000_000, "output_tokens": 1_000_000, "cache_read_input_tokens": 1_000_000}
    assert AJ.cost_usd("claude-sonnet-5-5", u) == pytest.approx(2 + 10 + 0.10)
    assert AJ.cost_usd("claude-sonnet-5-5", u, batch=True) == pytest.approx((2 + 10 + 0.10) / 2)


def test_judges_are_called_independently_with_the_same_packet():
    p = _packet()
    client = FakeClient({OPUS.model: _msg(_answer(p)), SONNET.model: _msg(_answer(p, "새 조건"))})
    res = AJ.judge_packet(client, p, [OPUS, SONNET])
    assert [r.ok for r in res] == [True, True] and AJ.pair_ok(res)
    a, b = sorted(client.requests, key=lambda k: k["model"])
    assert a["messages"] == b["messages"]                     # 같은 묶음 — 다른 판정자의 답은 들어가지 않음
    assert not AJ.pair_ok([res[0], res[0]]) and not AJ.pair_ok(res[:1])


# ------------------------------------------------------------------ 운영 기록(두 판정자 모두 성공할 때만)
@pytest.fixture
def op(d, monkeypatch):
    s = ToolStore(d)
    monkeypatch.setattr(s, "get_pdf", lambda sha: None)
    p = AJ.operational_packet(s, SHA)
    assert "full_text" not in p and {x["sentence_id"] for x in p["sentences"]} == {CR.sentence_id(SHA, *IN_AREA), CR.sentence_id(SHA, *OUTSIDE)}
    return s, p


def _results(p, a=("조건 아님", None), b=("조건 아님", None)):
    out = []
    for judge, resp in ((OPUS, a), (SONNET, b)):
        if isinstance(resp, Exception):
            out.append(AJ.call_judge(FakeClient({judge.model: resp}), p, judge))
        else:
            out.append(AJ.call_judge(FakeClient({judge.model: _msg(_answer(p, resp[0]))}), p, judge))
    return out


def test_both_ok_records_both_as_session_with_api_names_and_done(op):
    s, p = op
    got = AJ.record_pair(s, p, _results(p))
    assert got["recorded"] and not got["warning"]
    assert s.judged_by(SHA) == {OPUS.name, SONNET.name}
    rows = s.resolutions_for(SHA)
    assert {(r.source, r.judge) for r in rows} == {("session", OPUS.name), ("session", SONNET.name)} and len(rows) == 4


def test_one_failure_records_nothing(op):
    s, p = op
    got = AJ.record_pair(s, p, _results(p, b=RuntimeError("overloaded")))
    assert not got["recorded"] and s.resolutions_for(SHA) == [] and s.judged_by(SHA) == frozenset()


def test_stale_packet_and_already_judged_record_nothing(op):
    s, p = op
    stale = dict(p, sentences=p["sentences"] + [{"sentence_id": SHA[:16] + ":9:ffffffffffff", "page": 9, "sentence": "옛 문장"}])
    got = AJ.record_pair(s, stale, _results(stale))
    assert not got["recorded"] and "묵은 묶음" in got["why"] and s.resolutions_for(SHA) == []
    s.mark_judged(SHA, OPUS.name)
    got = AJ.record_pair(s, p, _results(p))
    assert not got["recorded"] and "이미" in got["why"] and s.resolutions_for(SHA) == []


def test_new_condition_with_direction_and_fact_is_recorded(op):
    s, p = op
    res = _results(p, a=("새 조건", None), b=("새 조건", None))
    got = AJ.record_pair(s, p, res)
    assert got["recorded"] and {r.verdict for r in s.resolutions_for(SHA)} == {CR.NEW_CONDITION}


# ------------------------------------------------------------------ CLI·키
def test_offline_dry_run_needs_no_key_and_writes_requests(tmp_path, monkeypatch):
    monkeypatch.delenv(AJ.KEY_ENV, raising=False)
    f = tmp_path / "p.json"
    f.write_text(json.dumps(_packet(), ensure_ascii=False), encoding="utf-8")
    assert AJ.main(["offline", str(f), "--judge", "claude-opus-5-5:high", "--judge", "claude-sonnet-5-5:medium",
                    "--out", str(tmp_path / "out"), "--dry-run"]) == 0
    reqs = sorted((tmp_path / "out" / "requests").glob("*.json"))
    assert [x.name.split(".")[1] for x in reqs] == ["api-opus-5-5-high", "api-sonnet-5-5-medium"]
    assert "공고 전체 원문" not in reqs[0].read_text(encoding="utf-8")


def test_key_only_from_ccj_env(monkeypatch):
    monkeypatch.delenv(AJ.KEY_ENV, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-be-used")
    with pytest.raises(SystemExit) as e:
        AJ.client_from_env()
    assert "sk-" not in str(e.value)


def test_offline_run_writes_answers_and_run_log(tmp_path, monkeypatch):
    p = _packet()
    f = tmp_path / "p.json"
    f.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    client = FakeClient({OPUS.model: _msg(_answer(p)), SONNET.model: RuntimeError("boom")})
    monkeypatch.setattr(AJ, "client_from_env", lambda: client)
    out = tmp_path / "out"
    assert AJ.main(["offline", str(f), "--judge", "claude-opus-5-5:high", "--judge", "claude-sonnet-5-5:high", "--out", str(out)]) == 0
    ans = json.loads((out / f"{'a' * 12}.api-opus-5-5-high.json").read_text(encoding="utf-8"))
    assert ans["done"] is True and ans["findings"] == [] and len(ans["verdicts"]) == 2
    assert not (out / f"{'a' * 12}.api-sonnet-5-5-high.json").exists()
    rows = [json.loads(x) for x in (out / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(r["judge"], r["ok"], r["pair_ok"]) for r in rows] == [("api-opus-5-5-high", True, False), ("api-sonnet-5-5-high", False, False)]


# ------------------------------------------------------------------ 판정 대기 공고 차례로(run — Actions용)
def _live(sha=SHA, start="2026-12-01", end="2099-12-31", status="접수중", title="시험 행복주택", **kw):
    """수집 공고 행 — 수집 작업이 그 공고문을 직접 내려받아 분석했다(detail_key.auto = 그 지문)."""
    row = {"source": "lh", "external_id": f"x-{(sha or 'none')[:6]}-{title}", "title": title, "issuer": "LH", "kind": "행복주택",
           "region": "서울", "announced": "2026-11-20", "window_start": start, "window_end": end, "status": status,
           "url": "", "detail_key": {"auto": {"sha": sha}} if sha else {}, "program": None, "template": None,
           "registered_id": None, "route": None}
    row.update(kw)
    return row


class RoundStore(ToolStore):
    available = True                    # 운영 저장소처럼 연결된 상태(DualStore는 NullStore 바탕이라 False)

    def __init__(self, d, live=None):
        super().__init__(d)
        self.live = [_live()] if live is None else live

    def judge_rounds(self):
        return {sha: {j: "t" for j in js} for sha, js in self.done.items()}

    def live_notices(self, open_only=True, limit=500):
        return list(self.live)          # 시험에서는 open_only로 거르지 않는다 — 마감 걸러내기는 api_judge가 직접 하는지 본다


TODAY = __import__("datetime").date(2026, 12, 5)


@pytest.mark.parametrize("row, picked", [
    (_live(), "open"),                                                        # 접수 중
    (_live(start="2026-12-08", end="2026-12-12"), "upcoming"),                # 접수 예정
    (_live(start=None, end=None, status="공고중"), "unknown"),                # 날짜 못 읽음 + 모집 상태
    (_live(start=None, end=None, status="정정공고중"), None),                 # 날짜 못 읽음 + 그 밖 상태 — 빼기
    (_live(start="2026-11-20", end="2026-12-04"), None),                      # 어제 마감
    (_live(start=None, end=None, status="접수마감"), None),                   # 마감 상태
    (_live(sha=None), None),                                                  # 수집 목록에 안 이어진 분석(업로드 등)
])
def test_scope_keeps_open_and_upcoming_only(d, row, picked):
    s = RoundStore(d, live=[row])
    got = AJ.pending_for(s, [OPUS, SONNET], today=TODAY)
    assert [r["schedule"]["code"] for r, _ in got] == ([picked] if picked else [])


def test_scope_orders_by_deadline_and_uses_earliest_row(d, monkeypatch):
    other = "b" * 64
    s = RoundStore(d, live=[_live(other, end="2026-12-20"), _live(SHA, end="2026-12-15", title="가"),
                            _live(SHA, end="2026-12-07", title="나"), _live(other, start=None, end=None, status="모집중", title="다")])
    monkeypatch.setattr(s, "analyzed_notices", lambda days=120, version=None: [{"sha256": SHA}, {"sha256": other}])
    monkeypatch.setattr(CR, "pending_rounds", lambda store: [({"sha256": other}, 3, {}), ({"sha256": SHA}, 2, {})])
    got = AJ.pending_for(s, [OPUS, SONNET], today=TODAY)
    assert [(r["sha256"], r["schedule"]["end"]) for r, _ in got] == [(SHA, "2026-12-07"), (other, "2026-12-20")]


def test_scope_empty_without_live_rows(d):
    assert AJ.pending_for(RoundStore(d, live=[]), [OPUS, SONNET], today=TODAY) == []


def test_run_judges_pending_records_only_with_flag_and_skips_when_done(d, tmp_path, monkeypatch):
    import store as S
    s = RoundStore(d)
    monkeypatch.setattr(s, "get_pdf", lambda sha: None)
    S.reset_store(s)
    monkeypatch.setattr(AJ, "client_from_env", lambda: FakeClient({OPUS.model: lambda kw: _msg(_echo(kw)), SONNET.model: lambda kw: _msg(_echo(kw))}))
    args = ["run", "--judge", "claude-opus-5-5:high", "--judge", "claude-sonnet-5-5:high", "--out", str(tmp_path)]
    assert [r["sha256"] for r, _ in AJ.pending_for(s, [OPUS, SONNET])] == [SHA]
    assert AJ.main(args) == 0 and s.resolutions_for(SHA) == []                   # --record 없음 = 답 파일만
    pk = json.loads((tmp_path / f"{SHA[:12]}.packet.json").read_text(encoding="utf-8"))   # 보낸 묶음 그대로 답 옆에(표본 대조용)
    ans = json.loads((tmp_path / f"{SHA[:12]}.{OPUS.name}.json").read_text(encoding="utf-8"))
    assert pk["format"] == AJ.PACKET_FORMAT and "full_text" not in pk
    assert [x["sentence_id"] for x in pk["sentences"]] == [v["sentence_id"] for v in ans["verdicts"]]
    assert AJ.main(args + ["--record"]) == 0 and s.judged_by(SHA) == {OPUS.name, SONNET.name}
    assert AJ.pending_for(s, [OPUS, SONNET]) == []                               # 다 끝난 공고는 다시 안 함


def test_run_failure_exits_nonzero_and_records_nothing(d, tmp_path, monkeypatch):
    import store as S
    s = RoundStore(d)
    monkeypatch.setattr(s, "get_pdf", lambda sha: None)
    S.reset_store(s)
    monkeypatch.setattr(AJ, "client_from_env", lambda: FakeClient({OPUS.model: lambda kw: _msg(_echo(kw)), SONNET.model: _msg({}, stop="refusal")}))
    args = ["run", "--judge", "claude-opus-5-5:high", "--judge", "claude-sonnet-5-5:high", "--out", str(tmp_path), "--record"]
    assert AJ.main(args) == 1 and s.resolutions_for(SHA) == [] and s.judged_by(SHA) == frozenset()
    assert (tmp_path / f"{SHA[:12]}.packet.json").exists()                       # 실패해도 보낸 묶음은 남김
    assert not (tmp_path / f"{SHA[:12]}.{SONNET.name}.json").exists()            # 실패한 답은 파일 없음


def test_run_fails_loudly_when_db_down(d, tmp_path, monkeypatch):
    import store as S
    s = RoundStore(d)
    s.available = False                                                          # 접속 실패 뒤의 저장소 — 빈 결과를 줌
    S.reset_store(s)
    monkeypatch.setattr(AJ, "client_from_env", lambda: pytest.fail("DB 없이 모델을 부르면 안 됨"))
    with pytest.raises(SystemExit) as e:
        AJ.main(["run", "--judge", "claude-opus-5-5:high", "--judge", "claude-sonnet-5-5:high", "--out", str(tmp_path), "--record"])
    assert "운영 DB" in str(e.value.code)


def _echo(kw):
    """요청에 든 문장마다 '조건 아님' — 가짜 모델."""
    payload = json.loads(kw["messages"][0]["content"][0]["text"].split("\n\n", 1)[1])
    return {"verdicts": [{"sentence_id": x["sentence_id"], "verdict": "조건 아님", "reason": "a)", "direction": None, "fact": None}
                         for x in payload["sentences"]]}


# ------------------------------------------------------------------ 빈틈 4 — 판정 완료 뒤 새로 생긴 미분류 문장(사용자 결정 12-06 (나))
NEW = (3, "신청자는 공고일 현재 과거 5년 이내 공공임대주택에서 퇴거한 사실이 없어야 합니다")   # 다시 분석해 새로 생긴 필수 문장
RUN = ["run", "--judge", "claude-opus-5-5:high", "--judge", "claude-sonnet-5-5:high"]


def _reanalyzed(s, d, unclassified):
    """같은 공고를 새 판으로 다시 분석해 미분류가 바뀐 상황(문장 id = 공고·쪽·문장이라 같은 문장은 같은 id)."""
    import dataclasses
    import draft
    d2 = dataclasses.replace(d, unclassified=list(unclassified))
    s.snap = draft.to_snapshot(d2, SHA)
    return d2


def _judged_store(d, tmp_path, monkeypatch):
    import store as S
    s = RoundStore(d)
    monkeypatch.setattr(s, "get_pdf", lambda sha: None)
    S.reset_store(s)
    client = FakeClient({OPUS.model: lambda kw: _msg(_echo(kw)), SONNET.model: lambda kw: _msg(_echo(kw))})
    monkeypatch.setattr(AJ, "client_from_env", lambda: client)
    assert AJ.main(RUN + ["--out", str(tmp_path / "1"), "--record"]) == 0 and s.judged_by(SHA) == {OPUS.name, SONNET.name}
    return s, client


def _left(s, d2):
    return CR.apply(d2, SHA, s.resolutions_for(SHA, d2.template), done=s.judged_by(SHA), rounds=s.judge_rounds()).unclassified


def test_gap4_new_sentence_after_reanalysis_is_judged_alone(d, tmp_path, monkeypatch):
    s, client = _judged_store(d, tmp_path, monkeypatch)
    d2 = _reanalyzed(s, d, [IN_AREA, OUTSIDE, NEW])
    assert _left(s, d2) == [NEW]                                                  # 빈틈: 완료 표시가 있어도 새 문장은 판정 기록이 없어 보류
    assert [(r["sha256"], n) for r, n in AJ.pending_for(s, [OPUS, SONNET])] == [(SHA, 1)]   # 그 문장 하나 때문에 다시 대기
    sent = len(client.requests)
    assert AJ.main(RUN + ["--out", str(tmp_path / "2"), "--record"]) == 0
    pk = json.loads((tmp_path / "2" / f"{SHA[:12]}.packet.json").read_text(encoding="utf-8"))
    assert [x["sentence_id"] for x in pk["sentences"]] == [CR.sentence_id(SHA, *NEW)]     # 이미 판정한 두 문장은 다시 보내지 않음
    assert len(client.requests) == sent + 2                                               # 판정자 둘 × 공고 하나
    assert AJ.pending_for(s, [OPUS, SONNET]) == [] and _left(s, d2) == []
    per = {}
    for r in s.resolutions_for(SHA):
        per[(r.judge, r.sentence_id)] = per.get((r.judge, r.sentence_id), 0) + 1
    assert len(per) == 6 and set(per.values()) == {1}                                     # 판정자 둘 × 문장 셋, 겹친 기록 없음


def test_gap4_unchanged_sentences_cost_nothing(d, tmp_path, monkeypatch):
    s, client = _judged_store(d, tmp_path, monkeypatch)
    _reanalyzed(s, d, [OUTSIDE, IN_AREA])                                         # 판만 바뀌고 문장은 그대로(실측: 판 변경 뒤 새 문장 0)
    sent = len(client.requests)
    assert AJ.pending_for(s, [OPUS, SONNET]) == []
    assert AJ.main(RUN + ["--out", str(tmp_path / "2"), "--record"]) == 0 and len(client.requests) == sent


def test_gap4_supplement_refuses_packet_with_already_judged_sentence(d, tmp_path, monkeypatch):
    s, client = _judged_store(d, tmp_path, monkeypatch)
    _reanalyzed(s, d, [IN_AREA, OUTSIDE, NEW])
    p = AJ.operational_packet(s, SHA)
    stale = dict(p, sentences=p["sentences"] + [dict(p["sentences"][0], sentence_id=CR.sentence_id(SHA, *IN_AREA),
                                                      page=IN_AREA[0], sentence=IN_AREA[1])])
    got = AJ.record_pair(s, stale, AJ.judge_packet(client, stale, [OPUS, SONNET]))
    assert not got["recorded"] and "이미 두 판정자가 판정한 문장 1개" in got["why"]
    assert AJ.record_pair(s, p, AJ.judge_packet(client, p, [OPUS, SONNET]))["recorded"]


def test_gap4_partial_vote_and_human_record(d, tmp_path, monkeypatch):
    s, _ = _judged_store(d, tmp_path, monkeypatch)
    d2 = _reanalyzed(s, d, [IN_AREA, OUTSIDE, NEW])
    rows = lambda: s.resolutions_for(SHA, d2.template)                            # noqa: E731
    CR.record(s, d2, SHA, *NEW, CR.NOT_CONDITION, "session", OPUS.name)           # 한 판정자만 기록 — 아직 빠진 문장
    assert CR.unjudged(d2, SHA, rows(), s.judged_by(SHA)) == [NEW]
    assert CR.unjudged(d2, SHA, rows(), {OPUS.name}) == []                        # 완료 판정자 둘 미만 = 처음 판정 중(보충 아님)
    CR.record(s, d2, SHA, *NEW, CR.NOT_CONDITION, "operator", "운영자")           # 사람이 확인한 문장은 판정자에게 보내지 않음
    assert CR.unjudged(d2, SHA, rows(), s.judged_by(SHA)) == [] and AJ.pending_for(s, [OPUS, SONNET]) == []


def test_gap4_skips_notice_completed_by_other_judges(d, tmp_path, monkeypatch):
    s = RoundStore(d)
    s.mark_judged(SHA, "pc-a"), s.mark_judged(SHA, "pc-b")                        # 다른 판정자 둘이 완료 — 판정 기록은 없음
    assert [(r["sha256"], n) for r, n, _ in CR.pending_rounds(s)] == [(SHA, 2)]   # 운영자 화면에는 빠진 문장으로 보임
    assert AJ.pending_for(s, [OPUS, SONNET]) == []                                # 이 판정자들이 기록하면 완료 넷이 되어 섞임 — 고르지 않음
