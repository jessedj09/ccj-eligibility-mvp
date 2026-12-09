# -*- coding: utf-8 -*-
"""test_d4_api_upload.py — v3 ④-2: 판정 API의 공고 업로드 판정(api/main.py /upload, /evaluate sha256).

API는 화면과 같은 판정이어야 한다: 등록 공고는 검증된 규칙, 미등록 공고는 자동 분석(공개 스위치가 켜졌을 때만) +
사용자 단위 확정(grading.judge). 결과에는 화면 3상태·원문 확인할 곳·공통 문구가 함께 온다.
"""
import dataclasses
import hashlib

import golden_cases as gc
import grading
import notice_identify as ni
import pytest
import source_verify as sv
from display_status import COMMON_NOTE
from profile_io import HOUSEHOLD_FIELDS, _dump
from rule_data import load_notice
from rule_engine import evaluate
import store as S
from store import NullStore

pytest.importorskip("fastapi")
pytest.importorskip("multipart")
from fastapi.testclient import TestClient  # noqa: E402

import api.main as api  # noqa: E402

# 추가 확인 사실(src/extra_facts)은 모두 '아니오' — 이 파일은 엔진·분석 판정이 등록 판정과 같은지를 본다(사실은 test_extra_facts)
import extra_facts  # noqa: E402
NO_FACTS = {f.id: False for f in extra_facts.FACTS}
client = TestClient(api.app)


@pytest.fixture(scope="module")
def n12():
    return sv.pdf_path("N12").read_bytes()


def _unregistered(data):
    """등록 공고 원문을 처음 보는 공고처럼(화면 점검 tools/ui_fixture_draft.py와 같은 방법)."""
    got = ni.identify_pages(hashlib.sha256(data).hexdigest(), sv.extract_pages_bytes(data, label="<시험>", cache=False))
    return dataclasses.replace(got, status=ni.UNREGISTERED, notice_id=None, ambiguous=[], reason="(시험) 미등록 공고")


def _body(p):
    return {k: _dump(getattr(p, k)) for k in HOUSEHOLD_FIELDS if k != "profile_id"}


def _post(data, name="notice.pdf"):
    return client.post("/upload", files={"file": (name, data, "application/pdf")})


@pytest.fixture
def unregistered(monkeypatch):
    monkeypatch.setattr(api, "identify_pdf", _unregistered)
    api._drafts.clear()
    yield
    api._drafts.clear()


def test_registered_upload_points_to_verified_rules(n12):
    r = _post(n12)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["identification"]["status"] == ni.REGISTERED
    assert {k: j["judge"][k] for k in ("by", "notice_id", "title", "layers")} == {
        "by": "registered", "notice_id": "N12", "title": load_notice("N12").title, "layers": list(load_notice("N12").layers)}


def test_rejects_non_pdf_and_too_large(monkeypatch):
    assert _post(b"hello", "a.txt").status_code == 422
    monkeypatch.setattr(api, "MAX_UPLOAD", 10)
    assert _post(b"%PDF-1.7 " + b"x" * 20).status_code == 413


def test_unregistered_is_not_judged_until_public(n12, unregistered, monkeypatch):
    monkeypatch.delenv(api.PUBLIC_ENV, raising=False)
    j = _post(n12).json()
    assert j["judge"]["by"] == "none" and j["identification"]["status"] == ni.UNREGISTERED
    assert "공개 전" in j["judge"]["reason"] and j["judge"]["auto_public"] is False
    assert "LH 청년매입임대" in j["judge"]["supported_programs"] and j["judge"]["registered"] == len(api.ALL_NOTICES)
    p = next(p for _, _, p in gc.cases(only=[("N12", "청년")]))
    r = client.post("/evaluate", json={"sha256": j["sha256"], "layer": "청년", "profile": _body(p), "facts": NO_FACTS})
    assert r.status_code == 403


def test_unregistered_upload_then_evaluate_equals_registered(n12, unregistered, monkeypatch):
    monkeypatch.setenv(api.PUBLIC_ENV, "1")
    j = _post(n12).json()
    assert j["judge"]["by"] == "analysis" and set(j["judge"]["grades"].values()) == {grading.AUTO}
    assert j["judge"]["layers"] == list(load_notice("N12").layers)
    reg = load_notice("N12")
    seen = set()
    for _, _, p in gc.cases(only=[("N12", "청년")]):
        want = evaluate(p, reg, "청년").verdict
        if want in seen:
            continue
        seen.add(want)
        r = client.post("/evaluate", json={"sha256": j["sha256"], "layer": "청년", "profile": _body(p), "facts": NO_FACTS})
        assert r.status_code == 200, r.text
        got = r.json()
        assert got["verdict"] == want and got["checks"] == [] and got["common_note"] == COMMON_NOTE
    assert len(seen) >= 2


def test_evaluate_reads_analysis_from_store_after_restart(n12, unregistered, monkeypatch):
    """프로세스가 다시 떠서 메모리의 분석이 없어도 공유 저장소에 있으면 판정한다."""
    import analysis
    import draft

    monkeypatch.setenv(api.PUBLIC_ENV, "1")
    sha = _post(n12).json()["sha256"]
    snap = draft.to_snapshot(api._drafts[sha], sha)
    api._drafts.clear()

    class Saved(NullStore):
        def latest_analysis(self, s, version):
            return snap if (s, version) == (sha, analysis.analysis_version()) else None

        def count(self, *a, **k):
            return True

    monkeypatch.setattr(api, "get_store", lambda: Saved())
    p = next(p for _, _, p in gc.cases(only=[("N12", "청년")]))
    r = client.post("/evaluate", json={"sha256": sha, "layer": "청년", "profile": _body(p), "facts": NO_FACTS})
    assert r.status_code == 200 and r.json()["verdict"] == evaluate(p, load_notice("N12"), "청년").verdict
    assert client.post("/evaluate", json={"sha256": "0" * 64, "layer": "청년", "profile": _body(p), "facts": NO_FACTS}).status_code == 404
    assert client.post("/evaluate", json={"sha256": sha, "layer": "없음", "profile": _body(p), "facts": NO_FACTS}).status_code == 404


def test_evaluate_needs_exactly_one_target_and_shows_display():
    body = {"age": 25, "marital_status": "미혼", "home_ownership": "무주택", "household_size": 1}
    assert client.post("/evaluate", json={"layer": "청년", "profile": body}).status_code == 422
    assert client.post("/evaluate", json={"notice_id": "N12", "sha256": "x", "layer": "청년",
                                          "profile": body}).status_code == 422
    j = client.post("/evaluate", json={"notice_id": "N12", "layer": "청년", "profile": body}).json()
    assert j["display"]["group"] in ("지원 가능", "보류", "지원 불가") and j["checks"] == [] and j["common_note"] == COMMON_NOTE


def test_held_condition_check_reaches_the_api(n12, unregistered, monkeypatch):
    """확실하지 않은 조건이 그 사용자의 결론을 바꿀 수 있으면 보류 + 확인할 곳(쪽·문장)이 응답에 온다."""
    monkeypatch.setenv(api.PUBLIC_ENV, "1")
    sha = _post(n12).json()["sha256"]
    d = api._drafts[sha]
    home = next(c for c in d.doc["layers"]["청년"]["conditions"] if c["id"].endswith("-home"))
    api._drafts[sha] = dataclasses.replace(d, held_conditions=dict(d.held_conditions, **{"청년": {home["id"]}}))
    reg = load_notice("N12")
    p = next(p for _, _, p in gc.cases(only=[("N12", "청년")]) if evaluate(p, reg, "청년").verdict == "ELIGIBLE")
    j = client.post("/evaluate", json={"sha256": sha, "layer": "청년", "profile": _body(p), "facts": NO_FACTS}).json()
    assert j["verdict"] == "MANUAL_REVIEW" and j["display"]["title"].endswith("원문 확인 1건")
    assert j["checks"][0]["kind"] == "held" and j["checks"][0]["page"] == home["source"]["page"]


class Memory(NullStore):
    """식별 캐시·사업 멈춤만 흉내 내는 저장소(A2·A3)."""
    def __init__(self, demoted=()):
        self.idents, self.demoted, self.reads = {}, frozenset(demoted), 0

    def save_ident(self, sha, version, data):
        self.idents[(sha, version)] = data
        return True

    def get_ident(self, sha, version):
        self.reads += 1
        return self.idents.get((sha, version))

    def demoted_programs(self):
        return self.demoted


def test_identification_is_reused_from_store(n12, unregistered, monkeypatch):
    """같은 파일을 다시 올리면 저장해 둔 식별 결과를 쓴다 — PDF를 다시 읽지 않는다(A2)."""
    mem = Memory()
    monkeypatch.setattr(api, "get_store", lambda: mem)
    first = _post(n12).json()
    assert len(mem.idents) == 1
    monkeypatch.setattr(api, "identify_pdf", lambda data: pytest.fail("PDF를 다시 읽었다"))
    again = _post(n12).json()
    assert again["identification"] == first["identification"]


def test_paused_program_is_not_judged(n12, unregistered, monkeypatch):
    """비교에서 위험이 나와 멈춘 사업은 자동 분석이 끝나도 판정하지 않고 이유를 보인다(A3)."""
    monkeypatch.setenv(api.PUBLIC_ENV, "1")
    mem = Memory()
    monkeypatch.setattr(api, "get_store", lambda: mem)
    assert _post(n12).json()["judge"]["by"] == "analysis"          # 판정해 오던 사업을
    mem.demoted = frozenset({"lh.youth_rental"})                   # 멈추면
    j = _post(n12).json()
    assert j["judge"]["by"] == "none" and "정확도 점검 중" in j["judge"]["reason"]
    p = next(p for _, _, p in gc.cases(only=[("N12", "청년")]))
    r = client.post("/evaluate", json={"sha256": j["sha256"], "layer": "청년", "profile": _body(p), "facts": NO_FACTS})
    assert r.status_code == 403 and "정확도 점검 중" in r.json()["detail"]


def test_upload_rate_limit_per_client(monkeypatch):
    """한 접속자가 한 시간에 정해진 수보다 많이 올리면 429 — 형식이 틀린 파일은 세지 않는다(C9). IP는 저장하지 않는다."""
    monkeypatch.setattr(api, "UPLOAD_PER_HOUR", 2)
    monkeypatch.setattr(api, "_uploads", {})
    monkeypatch.setattr(api, "identify_pdf", lambda data: ni.Identification(ni.NOT_NOTICE, sha256="x", reason="(시험)"))
    pdf = b"%PDF-1.7 test"
    a = {"X-Forwarded-For": "203.0.113.5, 10.0.0.1"}
    b = {"X-Forwarded-For": "198.51.100.7"}
    assert client.post("/upload", files={"file": ("a.txt", b"hello", "text/plain")}, headers=a).status_code == 422
    for _ in range(2):
        assert client.post("/upload", files={"file": ("n.pdf", pdf, "application/pdf")}, headers=a).status_code == 200
    r = client.post("/upload", files={"file": ("n.pdf", pdf, "application/pdf")}, headers=a)
    assert r.status_code == 429 and "한 시간에 2건" in r.json()["detail"]
    assert client.post("/upload", files={"file": ("n.pdf", pdf, "application/pdf")}, headers=b).status_code == 200
    assert all("203.0.113.5" not in k for k in api._uploads)


def test_store_outage_pauses_auto_judging_but_not_registered(n12, unregistered, monkeypatch):
    """피드백 A4: 멈춘 사업 목록을 읽지 못하면(DB 장애) 빈 목록이 아니라 '모두 멈춤' — 위험 때문에 멈춘 사업이 장애 중에
    다시 판정되지 않게. 등록 공고(원문 지문 일치)는 계속 판정한다."""
    monkeypatch.setenv(api.PUBLIC_ENV, "1")
    mem = Memory()
    monkeypatch.setattr(api, "get_store", lambda: mem)
    assert _post(n12).json()["judge"]["by"] == "analysis"
    mem.demoted = S.UNKNOWN_DEMOTED
    j = _post(n12).json()
    assert j["judge"]["by"] == "none" and "서버 점검 중" in j["judge"]["reason"]
    p = next(p for _, _, p in gc.cases(only=[("N12", "청년")]))
    r = client.post("/evaluate", json={"sha256": j["sha256"], "layer": "청년", "profile": _body(p), "facts": NO_FACTS})
    assert r.status_code == 403 and "서버 점검 중" in r.json()["detail"]
    # 등록 공고: fixture의 '미등록으로 보기'와 식별 캐시를 걷어 내고 같은 장애 상태에서 올린다
    monkeypatch.setattr(api, "identify_pdf", ni.identify_pdf)
    down = Memory(demoted=())
    down.demoted = S.UNKNOWN_DEMOTED
    monkeypatch.setattr(api, "get_store", lambda: down)
    reg = _post(n12).json()
    assert reg["judge"]["by"] == "registered"
    assert client.post("/evaluate", json={"notice_id": "N12", "layer": "청년", "profile": _body(p), "facts": NO_FACTS}).status_code == 200


def test_correction_by_file_name_is_analyzed_not_bound_to_old_rules(monkeypatch):
    """피드백 B3: 등록 공고의 다른 파일인데 파일 이름에 '정정'이 있으면(LH·SH 정정 공고는 이름에만 표시) 옛 등록 규칙으로 판정하자고
    묻지 않고 새로 분석한다. 이름에 없으면 지금처럼 확인(confirm)."""
    import io
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter()
    for page in PdfReader(str(sv.pdf_path("N12"))).pages:
        w.add_page(page)
    buf = io.BytesIO()
    w.write(buf)
    data = buf.getvalue()
    assert data != sv.pdf_path("N12").read_bytes()
    monkeypatch.setattr(api, "get_store", lambda: NullStore())
    plain = client.post("/upload", files={"file": ("청년매입.pdf", data, "application/pdf")}).json()
    assert plain["identification"]["status"] == ni.SAME_NOTICE_OTHER_FILE and plain["judge"]["by"] == "confirm"
    fixed = client.post("/upload", files={"file": ("정정)청년매입.pdf", data, "application/pdf")}).json()
    assert fixed["identification"]["status"] == ni.UNREGISTERED and fixed["identification"]["corrects"] == "N12"
    assert "정정 공고" in fixed["identification"]["reason"] and fixed["judge"]["by"] in ("analysis", "none")


def test_previous_engine_analysis_is_used_until_reanalyzed(n12, unregistered, monkeypatch):
    """직전 판 분석으로 잇기(2026-12-03 사용자 결정): 분석 판이 바뀐 뒤 다시 분석되기 전까지 가장 최근 분석(이전 판)으로 판정하고,
    판정 근거에 쓴 판을 남긴다. 안전 관련 판 변경이면 NO_STALE_BEFORE로 그 이전 분석은 잇지 않는다(지금처럼)."""
    from datetime import datetime, timezone

    import analysis
    import draft

    monkeypatch.setenv(api.PUBLIC_ENV, "1")
    sha = _post(n12).json()["sha256"]
    snap = draft.to_snapshot(api._drafts[sha], sha)
    made = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)        # 장부 수정판 배포(NO_STALE_BEFORE 기본값) 뒤
    api._drafts.clear()
    api._stale.clear()

    class Old(NullStore):
        def latest_analysis(self, s, version):
            return None                                             # 지금 판 분석은 아직 없음

        def latest_analysis_any(self, s):
            return (snap, "v3-old000000", made) if s == sha else None

        def count(self, *a, **k):
            return True

    monkeypatch.setattr(api, "get_store", lambda: Old())
    p = next(p for _, _, p in gc.cases(only=[("N12", "청년")]))
    body = {"sha256": sha, "layer": "청년", "profile": _body(p), "facts": NO_FACTS}
    r = client.post("/evaluate", json=body)
    assert r.status_code == 200 and r.json()["verdict"] == evaluate(p, load_notice("N12"), "청년").verdict
    assert r.json()["basis"]["analysis_version"] == "v3-old000000"
    assert api._drafts.get(sha) is None                           # 프로세스 기억에는 넣지 않음 — 다시 분석되면 바로 새 판
    # 안전 관련 판 변경: 그 이전에 만든 분석은 잇지 않음
    api._stale.clear()
    monkeypatch.setattr(analysis, "NO_STALE_BEFORE", "2026-12-03T00:00:00+09:00")
    assert client.post("/evaluate", json=body).status_code == 404
    monkeypatch.undo()
    assert not analysis.stale_usable(datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc), snap["template"])   # 기본값: 장부 수정판 전 분석은 잇지 않음
    assert analysis.stale_usable(made, snap["template"])
    monkeypatch.setenv(api.PUBLIC_ENV, "1")
    monkeypatch.setattr(api, "get_store", lambda: Old())
    api._stale.clear()
    monkeypatch.setattr(analysis, "NO_STALE_BEFORE", None)
    monkeypatch.setattr(analysis, "STALE_OK", False)
    assert client.post("/evaluate", json=body).status_code == 404
    api._stale.clear()
