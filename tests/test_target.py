# -*- coding: utf-8 -*-
"""GET /target — 재판소가 공고 하나를 열 때(첫 화면 카드 → /court, 2026-12-12). /upload 답의 judge와 같은 모양이어야 화면이 같은 코드로 그린다."""
import dataclasses
import hashlib

import notice_identify as ni
import pytest
import source_verify as sv

pytest.importorskip("fastapi")
pytest.importorskip("multipart")
from fastapi.testclient import TestClient  # noqa: E402

import api.main as api  # noqa: E402

client = TestClient(api.app)


@pytest.fixture(scope="module")
def n12():
    return sv.pdf_path("N12").read_bytes()


def _upload(data):
    return client.post("/upload", files={"file": ("notice.pdf", data, "application/pdf")}).json()


def _unregistered(data):
    got = ni.identify_pages(hashlib.sha256(data).hexdigest(), sv.extract_pages_bytes(data, label="<시험>", cache=False))
    return dataclasses.replace(got, status=ni.UNREGISTERED, notice_id=None, ambiguous=[], reason="(시험) 미등록 공고")


def test_registered_equals_upload_judge(n12):
    up = _upload(n12)["judge"]
    assert up["by"] == "registered"
    got = client.get("/target", params={"notice_id": up["notice_id"]})
    assert got.status_code == 200 and got.json() == up


def test_registered_lists_unsupported_layers():
    nid = next((k for k, n in api.ALL_NOTICES.items() if n.meta.get("unsupported_layers")), None)
    if nid is None:
        pytest.skip("미지원 계층이 있는 등록 공고가 없음")
    j = client.get("/target", params={"notice_id": nid}).json()
    assert j["unsupported_layers"] and set(j["unsupported_layers"][0]) == {"name", "note", "page"}


def test_analysis_equals_upload_judge(n12, monkeypatch):
    monkeypatch.setattr(api, "identify_pdf", _unregistered)
    monkeypatch.setenv(api.PUBLIC_ENV, "1")
    api._drafts.clear()
    try:
        up = _upload(n12)
        assert up["judge"]["by"] == "analysis"
        j = client.get("/target", params={"sha256": up["sha256"]}).json()
        assert j == {**up["judge"], "sha256": up["sha256"]}
        monkeypatch.setattr(api, "_paused", lambda d, store: "멈춤")              # 사업 멈춤 — 지금 판정할 수 없음
        assert client.get("/target", params={"sha256": up["sha256"]}).status_code == 404
        monkeypatch.delenv(api.PUBLIC_ENV)                                         # 자동 판정 공개 전
        monkeypatch.setattr(api, "_paused", lambda d, store: None)
        assert client.get("/target", params={"sha256": up["sha256"]}).status_code == 404
    finally:
        api._drafts.clear()


def test_not_found_and_bad_requests(monkeypatch):
    monkeypatch.setenv(api.PUBLIC_ENV, "1")
    for q in ({"notice_id": "N9999"}, {"sha256": "0" * 64}):                          # 없는 공고·분석 없음 — 같은 안내 문구
        r = client.get("/target", params=q)
        assert r.status_code == 404 and r.json()["detail"] == api.TARGET_MISS
    assert client.get("/target").status_code == 422
    assert client.get("/target", params={"notice_id": "N12", "sha256": "0" * 64}).status_code == 422
