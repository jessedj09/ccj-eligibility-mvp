# -*- coding: utf-8 -*-
"""흥신소 카드의 공고문 분석 상태·잔여세대 확인필요·입주자 모집 아닌 공고(2026-12-06 — '분석 요청' 빈 약속 정리, docs/12).

- 이미 자동 분석했는데 막힌 공고에 '공고문 올리면 바로 확정'을 약속하지 않는다(같은 공고문은 같은 분석 → 다시 막힘).
- 분양 사업의 잔여세대·추가 모집은 같은 사업의 다른 공고로 미리 판정하지 않고 '실제 공고문 확인필요'(사용자 결정). 이 공고문 분석으로 확정되면 그대로.
- 단지 안 가정어린이집 운영자 모집은 입주자 모집이 아니라 판정하지 않는다.
- 수집 요약: 막힌 공고는 '분석 대기'가 아니라 이유별로 따로, 이유를 남기기 전의 기록은 저장된 분석본에서 채운다(다시 분석하지 않음).
"""
import os
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
os.environ.setdefault("CCJ_STORE", "off")

import coverage as V  # noqa: E402
import find as F  # noqa: E402
import live_notices as L  # noqa: E402
import store as S  # noqa: E402
from matcher import MasterProfile  # noqa: E402

TODAY = date(2026, 12, 6)
VER = "v3-지금판"
PDF = "https://apply.lh.or.kr/lhapply/lhFile.do?fileid=1"
REASON = "판정에 꼭 필요한 값을 원문에서 확인하지 못했습니다: 거주 요건 시·군(주민등록 등재)"


def row(title, kind, ext="X", source=L.LH_SOURCE, issuer="LH", pdf=None, auto=None, announced="2026-11-30"):
    n = L.link(L.LiveNotice(source=source, external_id=ext, title=title, issuer=issuer, kind=kind, region="", announced=announced,
                            window_start="2026-12-14", window_end="2026-12-18", status="공고중", url="u"))
    dk = {}
    if pdf:
        dk["pdf"] = pdf
    if auto:
        dk["auto"] = auto
    return dict(n.as_dict(), detail_key=dk, related=[], request_count=0)


def auto(result, ver=VER, pdf=PDF, **kw):
    return dict({"pdf": pdf, "result": result, "ver": ver, "sha": "a" * 64}, **kw)


def test_daycare_operator_recruitment_is_not_judged_as_housing():
    for t, kind in (("위례 A2-7블록 신혼희망타운 행복주택 가정어린이집 운영예정자 모집공고", "가정어린이집"),
                    ("충북혁신도시 센텀클래스(B3-1BL) 10년공공임대리츠 가정어린이집 운영예정자 모집 공고", "가정어린이집")):
        n = L.link(L.LiveNotice(source="lh", external_id="X", title=t, issuer="LH", kind=kind, region="", announced="2026-12-01",
                                window_start=None, window_end=None, status="공고중", url=""))
        assert (n.template, n.route) == (None, L.UNSUPPORTED), t
        card, matches = F.judge_row(MasterProfile(), dict(n.as_dict(), related=[]), TODAY)
        assert card["result"] == F.UNJUDGED and card["layers"] == [] and matches == []
    # 같은 사업의 진짜 입주자 모집은 그대로 판정 틀
    assert L.link(L.LiveNotice(source="lh", external_id="X", title="충북혁신 4단지 10년분양전환공공임대주택 예비입주자 모집공고",
                               issuer="LH", kind="공공임대", region="", announced="2026-12-01", window_start=None, window_end=None,
                               status="공고중", url="")).route == L.TEMPLATE


def test_sale_remainder_is_verify_not_preview(monkeypatch):
    monkeypatch.setattr(F, "_analysis_version", lambda: VER)
    for t in ("의정부우정 A-1블록 공공분양주택 잔여세대 추가입주자모집공고(순번추첨 동호지정)",
              "[정정공고]익산평화 공공분양주택 추가 입주자모집(5년 무이자할부)",
              "고양장항 A-2, A-4, A-5블록 신혼희망타운(공공분양) 잔여세대 추가입주자모집공고"):
        r = row(t, "분양주택" if "공공분양주택" in t else "공공분양(신혼희망)", pdf=PDF, auto=auto("blocked", reason=REASON))
        assert r["route"] == L.TEMPLATE and r["template"] in F.SALE_TEMPLATES, t     # 판정 틀은 그대로(자동 분석 대상)
        card, matches = F.judge_row(MasterProfile(), r, TODAY)
        assert (card["result"], card["basis"], card["basis_note"]) == (F.VERIFY, F.NONE, L.REMAINDER_NOTE), t
        assert card["layers"] == [] and matches == [] and card["preview_from"] is None
        assert card["analysis"]["state"] == F.BLOCKED
    # 같은 사업의 일반 모집은 예전처럼 예비 판정
    plain = row("양주회천 A-26블록 공공분양주택 입주자모집공고", "분양주택")
    assert F.judge_row(MasterProfile(), plain, TODAY)[0]["basis"] == F.PREVIEW
    # 임대 사업의 추가 모집은 본 모집과 같은 자격 — 예비 판정 그대로
    rent = row("정선사북 행복주택 입주자 추가모집", "행복주택")
    assert rent["template"] == "lh.happy_housing" and F.judge_row(MasterProfile(), rent, TODAY)[0]["basis"] == F.PREVIEW


def test_remainder_confirmed_by_its_own_analysis_stays_confirmed(monkeypatch):
    """이 공고문 자체의 분석(업로드·자동 분석)으로 확정되면 잔여세대여도 확정 판정 — 바꾸는 것은 다른 공고로 미리 판정하던 것만."""
    import grading
    from notices_data import ALL_NOTICES
    from rule_engine import evaluate
    monkeypatch.setattr(grading, "judge", lambda d, p, layer, raw=None: (raw or evaluate(p, d.notice, layer), []))
    d = SimpleNamespace(notice=ALL_NOTICES["N46"], facts=None)
    r = row("시흥하중 A1블록 신혼희망타운(공공분양) 잔여세대 추가입주자모집공고", "공공분양(신혼희망)")
    card, _ = F.judge_row(MasterProfile(), r, TODAY, analyzed=lambda _r: d)
    assert card["basis"] == F.CONFIRMED and card["layers"] and card["analysis"] is None


def test_analysis_state_from_auto_record(monkeypatch):
    monkeypatch.setattr(F, "_analysis_version", lambda: VER)
    t, k = "구미황상3 영구임대주택 예비입주자 모집", "영구임대"
    st = lambda r: (F.analysis_state(r)["state"], F.analysis_state(r)["upload"])  # noqa: E731
    assert st(row(t, k, source=L.SEOUL_SOURCE, issuer="SH", pdf=PDF)) == (F.NO_PDF, True)      # 자동으로 받지 않는 출처
    assert st(row(t, k)) == (F.NO_PDF, True)                                                     # LH인데 공고문 주소 없음
    assert st(row(t, k, pdf=PDF)) == (F.QUEUED, True)                                            # 아직 분석 전
    assert st(row(t, k, pdf=PDF, auto=auto("blocked", ver="v3-옛판"))) == (F.QUEUED, True)      # 판이 바뀌어 다시 분석 대기
    assert st(row(t, k, pdf=PDF, auto=auto("blocked", pdf=PDF + "0"))) == (F.QUEUED, True)      # 정정으로 주소가 바뀜
    for res in ("blocked", "unsupported", "unreadable", "not_notice"):
        assert st(row(t, k, pdf=PDF, auto=auto(res))) == (F.BLOCKED, False), res               # 올려도 같은 결과
    assert F.analysis_state(row(t, k, pdf=PDF, auto=auto("blocked", reason=REASON)))["reason"] == REASON
    assert st(row(t, k, pdf=PDF, auto=auto("ok"))) == (F.UNUSED, False)                          # 분석했지만 흥신소가 쓰지 않음(멈춤 등)
    for res in ("download_error", "analysis_error", "registered"):
        assert st(row(t, k, pdf=PDF, auto=auto(res))) == (F.FAILED, True), res


def test_blocked_preview_card_does_not_promise_upload(monkeypatch):
    monkeypatch.setattr(F, "_analysis_version", lambda: VER)
    t, k = "구미황상3 영구임대주택 예비입주자 모집", "영구임대"
    card, _ = F.judge_row(MasterProfile(), row(t, k, pdf=PDF, auto=auto("blocked", reason=REASON)), TODAY)
    assert card["basis"] == F.PREVIEW and card["analysis"] == {"state": F.BLOCKED, "upload": False, "reason": REASON}
    note = card["basis_note"]
    assert "올리면 바로 확정" not in note and "올려도 확정되지 않으니" in note and f"({REASON})" in note
    assert card["preview_from"]["title"] in note                                  # 대표 공고 안내는 그대로
    odd = F.judge_row(MasterProfile(), row(t, k, pdf=PDF, auto=auto("blocked", reason="값 {x} 확인 못 함")), TODAY)[0]
    assert "값 {x} 확인 못 함" in odd["basis_note"]                              # 이유에 중괄호가 있어도 깨지지 않는다
    nowhy = F.judge_row(MasterProfile(), row(t, k, pdf=PDF, auto=auto("blocked")), TODAY)[0]
    assert "올려도 확정되지 않으니" in nowhy["basis_note"] and "()" not in nowhy["basis_note"]
    unused = F.judge_row(MasterProfile(), row(t, k, pdf=PDF, auto=auto("ok")), TODAY)[0]
    assert "점검 중" in unused["basis_note"] and "올리면 바로 확정" not in unused["basis_note"]
    queued = F.judge_row(MasterProfile(), row(t, k, pdf=PDF), TODAY)[0]
    assert queued["basis"] == F.PREVIEW and "올리면 바로 확정" in queued["basis_note"] and queued["analysis"]["upload"] is True
    reg = F.judge_row(MasterProfile(), dict(row(t, k), registered_id="N33"), TODAY)[0]
    assert reg["basis"] == F.CONFIRMED and reg["analysis"] is None                # 확정 카드에는 분석 상태를 붙이지 않는다


def test_summary_splits_blocked_by_reason_from_waiting(monkeypatch):
    monkeypatch.setattr(F, "_analysis_version", lambda: VER)
    rows = [row("구미황상3 영구임대주택 예비입주자 모집", "영구임대", ext="A", pdf=PDF, auto=auto("blocked", reason=REASON)),
            row("속초청초1 영구임대 예비입주자 모집 공고", "영구임대", ext="B", pdf=PDF, auto=auto("blocked", reason=REASON)),
            row("영월주천 고령자복지주택 예비입주자 모집", "영구임대", ext="C", pdf=PDF, auto=auto("blocked")),
            row("원주시지역 영구임대주택 예비입주자 모집", "영구임대", ext="D", pdf=PDF)]
    waiting = V.pending(rows, [])
    blocked, really = V.split_blocked(waiting)
    assert [r["external_id"] for r in blocked] == ["A", "B", "C"] and [r["external_id"] for r in really] == ["D"]
    got = V.block_reasons(blocked)
    assert [(w, [r["external_id"] for r in rs]) for w, rs in got] == [
        ("확인 못 한 값: 거주 요건 시·군(주민등록 등재)", ["A", "B"]), ("이유 기록 없음(blocked)", ["C"])]
    md = V.summary_markdown(V.coverage(rows, []), waiting, [], set(), TODAY)
    assert "자동 분석했지만 막힌 공고" in md and "| 확인 못 한 값: 거주 요건 시·군(주민등록 등재) | 2 |" in md
    waiting_part = md.split("### 분석 대기 공고")[1]
    assert "원주시지역" in waiting_part and "구미황상3" not in waiting_part


class Rec(S.NullStore):
    def __init__(self, snaps):
        self.snaps, self.merged = snaps, []

    def latest_analysis(self, sha, version):
        return self.snaps.get((sha, version))

    def merge_live_detail(self, source, external_id, data):
        self.merged.append((external_id, data))
        return True


def test_fill_block_reasons_from_saved_analysis_without_reanalysis():
    import collect_live_notices as C
    rows = [row("구미황상3 영구임대주택 예비입주자 모집", "영구임대", ext="A", pdf=PDF, auto=auto("blocked")),
            row("속초청초1 영구임대", "영구임대", ext="B", pdf=PDF, auto=auto("blocked", reason="이미 있음")),
            row("원주시지역 영구임대주택", "영구임대", ext="C", pdf=PDF, auto=auto("ok")),
            row("나주용산1 영구임대주택", "영구임대", ext="D", pdf=PDF, auto=dict(auto("blocked"), sha="b" * 64))]
    store = Rec({("a" * 64, VER): {"reason": REASON, "held_fields": ["city"]}})       # D는 분석본 없음 — 건너뜀
    assert C.fill_block_reasons(store, rows) == 1
    ext, data = store.merged[0]
    assert ext == "A" and data["auto"]["reason"] == REASON and data["auto"]["held"] == ["city"]
    assert data["auto"]["result"] == "blocked" and data["auto"]["ver"] == VER and data["auto"]["pdf"] == PDF   # 다른 값은 그대로
    assert rows[0]["detail_key"]["auto"]["reason"] == REASON and rows[0]["detail_key"]["pdf"] == PDF
    assert C.fill_block_reasons(store, rows) == 0                                    # 한 번 채우면 다시 읽지 않는다


def test_auto_analyze_records_block_reason(monkeypatch):
    import analysis
    import collect_live_notices as C
    import draft
    import notice_identify as ni
    monkeypatch.setattr(C, "AUTO_PAUSE", 0)
    monkeypatch.setattr(C, "_get_bytes", lambda url: b"%PDF-1.4 x")
    monkeypatch.setattr(ni, "identify_pdf", lambda data: SimpleNamespace(status=ni.UNREGISTERED, issuer="LH", program="영구임대주택",
                                                                         announcement="2026-11-30"))
    monkeypatch.setattr(analysis, "analyze", lambda *a, **k: draft.Draft(status=draft.BLOCKED, reason=REASON, held_fields=["city"],
                                                                        template="lh.permanent_rental"))
    monkeypatch.setattr(analysis, "overall_grade", lambda d: None)
    store = Rec({})
    out = C.auto_analyze(store, [row("구미황상3 영구임대주택 예비입주자 모집", "영구임대", ext="A", pdf=PDF)], [], TODAY)
    rec = out[0][1]
    assert (rec["result"], rec["reason"], rec["held"]) == ("blocked", REASON, ["city"])
    assert store.merged[0][1]["auto"]["reason"] == REASON
