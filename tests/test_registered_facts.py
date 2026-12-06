# -*- coding: utf-8 -*-
"""test_registered_facts.py — 등록 공고 '추가 확인 사실'의 미리 계산한 표(src/registered_facts, 2026-12-06).

화면 점검(web e2e)이 가끔 실패하던 원인: 첫 /match가 등록 공고 75건 원문을 모두 읽었다(CI 41초·운영 9초).
- 표는 지금 원문에서 계산한 것과 같아야 한다 — 새 공고를 등록했거나 src/extra_facts.py를 고쳤으면 다시 만든다.
- 서버(/match·/form·흥신소 확정 카드)는 등록 공고 원문을 읽지 않는다.
- 옛 표(extra_facts.py가 바뀐 뒤)·표에 없는 공고는 원문에서 — 예전과 같은 답.
"""
import json
from datetime import date

import extra_facts as XF
import pytest
import registered_facts as RF
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)
REBUILD = "python tools/build_registered_facts.py 로 표를 다시 만드세요"
PROFILE = {"schema": "ccj-profile/1",
           "master": {"birth_date": "1996-01-01", "home_self": "무주택", "home_household": "무주택"},
           "common": {"marital_status": "미혼", "household_size": 1}}


def test_table_is_what_the_pdfs_give_now():
    want = RF.build()
    text = RF.TABLE.read_text(encoding="utf-8").replace("\r\n", "\n")
    got = json.loads(text)
    assert got["code"] == want["code"], f"src/extra_facts.py가 바뀜 — {REBUILD}"
    diff = {nid: (got["facts"].get(nid), f) for nid, f in want["facts"].items() if got["facts"].get(nid) != f}
    extra = sorted(set(got["facts"]) - set(want["facts"]))
    assert not diff and not extra, f"표와 원문 계산이 다름(새 공고 등록?) — {REBUILD}: {diff} {extra}"
    assert text == RF.dumps(want)                          # 도구가 쓴 그대로(손으로 고치지 않음)
    assert RF.table() == want["facts"]                    # 서버가 실제로 이 표를 쓴다(옛 표로 버려지지 않음)
    assert all(RF.for_registered(nid) == XF.for_registered(nid) for nid in ("N1", "N38", "N49"))


def _boom(*_a, **_k):
    raise AssertionError("등록 공고 원문을 읽음")


def test_server_paths_do_not_read_registered_pdfs(monkeypatch):
    import find
    import source_verify as sv
    from profile_io import master_from_dict
    monkeypatch.setattr(XF, "for_registered", _boom)
    monkeypatch.setattr(sv, "pdf_pages", _boom)
    r = client.post("/match", json={"profile": PROFILE})
    assert r.status_code == 200 and r.json()["matches"]
    f = client.get("/form", params={"notice_id": "N1", "layer": "신혼부부"}).json()
    assert [x["name"] for x in f["fields"] if x["name"].startswith("fact.")] == ["fact.past_happy_housing",
                                                                                 "fact.account_converting"]
    row = {"source": "lh", "external_id": "x1", "title": "서울공릉 행복주택 입주자 모집공고", "issuer": "LH",
           "kind": "행복주택", "region": "서울특별시", "announced": "2026-07-29", "window_start": None, "window_end": None,
           "status": "공고중", "url": "u", "program": None, "template": None, "registered_id": "N1", "route": None,
           "related": []}
    card, _ = find.judge_row(master_from_dict(PROFILE), row, date(2026, 7, 30))
    assert card["basis"] == find.CONFIRMED and card["layers"]


@pytest.fixture
def fresh(monkeypatch):
    RF.table.cache_clear()
    yield monkeypatch
    RF.table.cache_clear()


def test_old_or_missing_table_falls_back_to_the_pdfs(fresh, tmp_path):
    calls = []
    fresh.setattr(XF, "for_registered", lambda nid: calls.append(nid) or {"from_pdf": 1})
    good = dict(json.loads(RF.TABLE.read_text(encoding="utf-8")), code=RF.code_hash())
    path = tmp_path / "registered_facts.json"
    fresh.setattr(RF, "TABLE", path)
    assert RF.for_registered("N1") == {"from_pdf": 1}                          # 표 없음
    path.write_text(json.dumps(dict(good, code="0" * 16)), encoding="utf-8")   # extra_facts.py가 바뀐 뒤의 옛 표 — 통째로 안 씀
    RF.table.cache_clear()
    assert RF.table() == {} and RF.for_registered("N49") == {"from_pdf": 1}
    path.write_text("{", encoding="utf-8")                                      # 깨진 파일
    RF.table.cache_clear()
    assert RF.table() == {}
    path.write_text(json.dumps(dict(good, facts={k: v for k, v in good["facts"].items() if k != "N1"})), encoding="utf-8")
    RF.table.cache_clear()                                                      # 표에 없는 공고(등록 직후) — 그 공고만 원문에서
    assert RF.for_registered("N1") == {"from_pdf": 1} and RF.for_registered("N49") == good["facts"]["N49"]
    assert calls == ["N1", "N49", "N1"]


def test_build_tool_check_mode():
    import build_registered_facts as B
    assert B.main(["--check"]) == 0
