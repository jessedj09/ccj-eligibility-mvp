# -*- coding: utf-8 -*-
"""재판소 공고문 분석 진행 단계 — POST /upload/start, GET /upload/progress/{job_id}(src/upload_progress.py, 베타 UX v5 B1, 2026-12-12).

분석 코드(analysis.CODE)는 고치지 않고 바깥에서 단계 함수 호출만 지켜본다(사용자 결정). 확인할 것:
단계가 실제 차례대로 넘어가는지, 숫자가 실제 분석 값인지, 결과가 /upload와 같은지, 지켜보기가 분석 결과를 바꾸지 않는지,
감쌀 함수 이름이 바뀌면 시험이 실패하는지.
"""
import dataclasses
import hashlib
import time

import notice_identify as ni
import pytest
import source_verify as sv
from store import NullStore

pytest.importorskip("fastapi")
pytest.importorskip("multipart")
from fastapi.testclient import TestClient  # noqa: E402

import api.main as api  # noqa: E402
import upload_progress as UP  # noqa: E402

client = TestClient(api.app)


@pytest.fixture(scope="module")
def n12():
    return sv.pdf_path("N12").read_bytes()


def _unregistered(data):
    got = ni.identify_pages(hashlib.sha256(data).hexdigest(), sv.extract_pages_bytes(data, label="<시험>", cache=False))
    return dataclasses.replace(got, status=ni.UNREGISTERED, notice_id=None, ambiguous=[], reason="(시험) 미등록 공고")


@pytest.fixture
def unregistered(monkeypatch):
    monkeypatch.setattr(api, "identify_pdf", _unregistered)
    monkeypatch.setenv(api.PUBLIC_ENV, "1")
    api._drafts.clear()
    yield
    api._drafts.clear()


def _start(data, name="notice.pdf"):
    return client.post("/upload/start", files={"file": (name, data, "application/pdf")})


def _wait(job_id, limit=180):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        j = client.get(f"/upload/progress/{job_id}").json()
        if j["done"]:
            return j
        time.sleep(0.1)
    pytest.fail("분석 작업이 끝나지 않았다")


@pytest.fixture
def order(monkeypatch):
    """단계가 열린 차례(Job.begin 호출)를 적는다."""
    seen = []
    real = UP.Job.begin

    def begin(self, key, detail=""):
        seen.append(key)
        return real(self, key, detail)
    monkeypatch.setattr(UP.Job, "begin", begin)
    return seen


def test_stages_follow_the_real_analysis_and_result_equals_upload(n12, unregistered, order):
    r = _start(n12)
    assert r.status_code == 200 and set(r.json()) == {"job_id"}
    j = _wait(r.json()["job_id"])
    assert j["error"] is None and j["current"] is None
    assert [s["key"] for s in j["stages"]] == UP.KEYS and all(s["state"] == UP.DONE for s in j["stages"])
    assert order == UP.KEYS                                         # 받기 → 읽기 → 찾기 → 대조 → 기타, 한 번씩 차례대로
    detail = {s["key"]: s["detail"] for s in j["stages"]}
    pages = sv.extract_pages_bytes(n12, label="<시험>", cache=False)
    assert detail["receive"] == "새 공고" and detail["read"] == f"{len(pages)}쪽"
    total = len(j["found"])
    ok = sum(1 for f in j["found"] if f["ok"])
    assert total > 0 and detail["find"] == f"조건 {total}개" and detail["verify"] == f"원문 대조 {ok}/{total}"
    assert detail["other"].startswith("규칙에 없는 조건형 문장")
    assert all(set(f) == {"text", "page", "ok"} and isinstance(f["ok"], bool) for f in j["found"])
    api._drafts.clear()
    same = client.post("/upload", files={"file": ("notice.pdf", n12, "application/pdf")}).json()
    assert j["result"] == same                                      # /upload와 같은 답


def test_watching_does_not_change_the_analysis(n12, unregistered):
    """지켜보며 분석한 결과와 그냥 분석한 결과가 같다(스냅샷 비교)."""
    import draft
    UP.install()
    plain = draft.to_snapshot(draft.make_draft(n12), "x")
    box = {}

    def run(job):
        with UP.analyzing(job):
            box["d"] = draft.make_draft(n12)
        return {}
    job = UP.start_job(run, lambda e: {"status": 500, "detail": str(e)})
    _wait(job.id)
    assert draft.to_snapshot(box["d"], "x") == plain
    assert job.view()["stages"][2]["detail"].startswith("조건 ")       # 실제로 지켜봤다


def test_wrapped_functions_exist():
    """감싸는 단계 함수 이름이 분석 코드에서 바뀌면 여기서 실패 — 신호가 조용히 끊기지 않게."""
    import draft
    import sheet_extract as X
    import source_verify as S
    import templates as T
    UP.install()
    for mod, name in ((S, "extract_pages_bytes"), (X, "extract"), (T, "build"), (X, "gate"), (draft, "_unclassified")):
        assert getattr(getattr(mod, name), "_progress_wrapped", False), f"{mod.__name__}.{name}"


def test_registered_notice_skips_analysis_stages(n12, monkeypatch):
    monkeypatch.setattr(api, "identify_pdf", ni.identify_pdf)
    j = _wait(_start(n12).json()["job_id"])
    assert j["result"]["judge"]["by"] == "registered" and j["found"] == []
    detail = {s["key"]: s["detail"] for s in j["stages"]}
    assert detail["receive"] == "등록된 공고"
    assert all(detail[k].startswith("건너뜀") for k in ("read", "find", "verify", "other"))


def test_stored_analysis_is_shown_as_previous_result(n12, unregistered, monkeypatch):
    import analysis
    import draft
    sha = hashlib.sha256(n12).hexdigest()
    snap = draft.to_snapshot(draft.make_draft(n12), sha)

    class Saved(NullStore):
        def latest_analysis(self, s, version):
            return snap if (s, version) == (sha, analysis.analysis_version()) else None

        def count(self, *a, **k):
            return True
    monkeypatch.setattr(api, "get_store", lambda: Saved())
    j = _wait(_start(n12).json()["job_id"])
    detail = {s["key"]: s["detail"] for s in j["stages"]}
    assert detail["read"] == "전에 분석한 결과" and detail["verify"].endswith("(전에 분석한 결과)")
    assert j["found"] and all(isinstance(f["ok"], bool) for f in j["found"])
    assert j["result"]["judge"]["by"] == "analysis"


def test_errors(n12, unregistered, monkeypatch):
    assert client.post("/upload/start", files={"file": ("a.pdf", b"hello", "application/pdf")}).status_code == 422
    assert client.get("/upload/progress/없는작업").status_code == 404

    def boom(data, store):
        raise RuntimeError("시험 오류")
    monkeypatch.setattr(api, "_identify", boom)
    j = _wait(_start(n12).json()["job_id"])
    assert j["result"] is None and j["error"]["status"] == 500 and "시험 오류" not in j["error"]["detail"]


def test_finished_jobs_expire(monkeypatch):
    job = UP.start_job(lambda j: {"ok": True}, lambda e: {})
    _wait(job.id)
    monkeypatch.setattr(UP, "TTL", -1)
    assert UP.progress(job.id) is None


def test_concurrent_analysis_cap(n12, monkeypatch):
    """동시에 도는 분석은 MAX_RUNNING개까지 — 넘으면 429, 진행 중인 작업은 정리에서 지우지 않는다(검토 권고 12-12)."""
    import threading
    gate = threading.Event()
    jobs = [UP.start_job(lambda j: gate.wait(30) and {}, lambda e: {}) for _ in range(UP.MAX_RUNNING)]
    try:
        assert UP.busy()
        r = _start(n12)
        assert r.status_code == 429 and r.json()["detail"] == UP.BUSY
        with pytest.raises(UP.Busy):
            UP.start_job(lambda j: {}, lambda e: {})
        monkeypatch.setattr(UP, "MAX_JOBS", 0)                 # 상한이 넘쳐도 진행 중인 작업은 남는다
        with UP._jobs_lock:
            UP._sweep(time.monotonic())
        assert all(UP.progress(j.id) is not None for j in jobs)
    finally:
        gate.set()
    end = time.monotonic() + 30
    while any(not j.done for j in jobs) and time.monotonic() < end:     # 정리로 지워졌어도 작업 객체로 확인
        time.sleep(0.05)
    assert all(j.done for j in jobs) and not UP.busy()


def test_progress_note_errors_do_not_break_analysis(n12, unregistered, monkeypatch):
    """단계 기록에서 오류가 나도 분석·결과는 그대로 — 그 단계 표시만 덜 채워진다."""
    def broken(*a, **k):
        raise RuntimeError("기록 오류(시험)")
    monkeypatch.setattr(UP, "_found_from_doc", broken)
    j = _wait(_start(n12).json()["job_id"])
    assert j["error"] is None and j["result"]["judge"]["by"] == "analysis"
