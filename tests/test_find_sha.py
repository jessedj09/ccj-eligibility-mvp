# -*- coding: utf-8 -*-
"""흥신소 카드 sha256(2026-12-12 화면 요청 — 결과 화면 '판결문 보기' → 재판소 /court?sha256=).

지킬 것: 분석 공고로 확정한 카드에만, 재판소(/target)가 열 수 있을 때만(자동 판정 공개·사업 멈춤 아님·지역 어긋남 없음 —
/live/summary sha_of와 같은 조건). 등록 공고·예비·판정 안 함·선착순 등은 None(등록 공고는 registered_id)."""

import json
from pathlib import Path

import test_live_summary as LS  # noqa: E402 — 경로 설정·고정 행·가짜 저장소
import find as F  # noqa: E402
import draft as D  # noqa: E402
from notices_data import ALL_NOTICES  # noqa: E402
from profile_io import master_from_dict  # noqa: E402

SHA = "a" * 64
NID = "N30"                     # 국민임대(lh.national_rental) — 고정 행 A1~A3과 같은 사업
YOUTH = {"schema": "ccj-profile/1",
         "master": {"birth_date": "1995-03-01", "home_self": "무주택", "home_household": "무주택",
                    "income_household": 3_000_000, "assets_household": 50_000_000, "car_household": 0},
         "common": {"marital_status": "미혼", "household_size": 1, "house_head_status": "세대주",
                    "residence_area": "경기도", "has_subscription_account": True, "children_birth_dates": []}}


def _draft():
    doc = json.loads((Path(__file__).resolve().parents[1] / "rules" / "notices" / f"{NID}.json").read_text(encoding="utf-8"))
    return D.Draft(D.OK, notice=ALL_NOTICES[NID], doc=doc, template="lh.national_rental", program="국민임대")


def _rows():
    return F.relink([dict(r) for r in LS.ROWS])


def test_judge_row_sha_only_for_card_confirmed_by_analysis():
    m, d = master_from_dict(YOUTH), _draft()
    for r in _rows():
        card, _ = F.judge_row(m, r, LS.AT.date(), analyzed=lambda _r: d, sha_of=lambda _r: SHA)
        if card["basis"] == F.CONFIRMED and not card["registered_id"]:
            assert card["sha256"] == SHA, card["title"]
        else:
            assert card["sha256"] is None, card["title"]                 # 등록 공고·판정 안 함
    some = [F.judge_row(m, r, LS.AT.date(), analyzed=lambda _r: d, sha_of=lambda _r: SHA)[0] for r in _rows()]
    assert any(c["sha256"] for c in some) and any(c["registered_id"] for c in some)


def test_no_sha_without_analysis_or_sha_of():
    m = master_from_dict(YOUTH)
    for r in _rows():
        assert F.judge_row(m, r, LS.AT.date())[0]["sha256"] is None              # 분석 없음 → 예비·판정 안 함
        assert F.judge_row(m, r, LS.AT.date(), analyzed=lambda _r: _draft())[0]["sha256"] is None   # sha_of 없음


def test_region_clash_gives_no_sha(monkeypatch):
    monkeypatch.setattr(F, "region_clash", lambda d, row: "지역이 다름")
    m, d = master_from_dict(YOUTH), _draft()
    for r in _rows():
        assert F.judge_row(m, r, LS.AT.date(), analyzed=lambda _r: d, sha_of=lambda _r: SHA)[0]["sha256"] is None


def _api_shas(monkeypatch, public=True, paused=None):
    import api.main as M
    monkeypatch.setattr(M, "get_store", lambda: LS._Reader())
    monkeypatch.setattr(M, "_live", dict(M._live, t=0.0))
    monkeypatch.setattr(F, "match_analyzed", lambda row, cands, peers=None: SHA if row.get("template") else None)
    monkeypatch.setattr(M, "_draft_for", lambda sha: _draft())
    monkeypatch.setattr(M, "_paused", lambda d, store: paused)
    monkeypatch.setattr(M, "auto_public", lambda: public)
    r = LS._client().post("/find", json={"profile": YOUTH, "at": LS.AT.isoformat()})
    assert r.status_code == 200
    return {c["key"]: (c["basis"], c["sha256"]) for c in r.json()["items"]}


def test_api_sha_follows_target_conditions(monkeypatch):
    on = _api_shas(monkeypatch)
    assert {s for b, s in on.values() if b == F.CONFIRMED} >= {SHA}
    assert all(s is None for b, s in on.values() if b != F.CONFIRMED)
    off = _api_shas(monkeypatch, public=False)                                   # 공개 전 — /target이 404
    assert all(s is None for _, s in off.values())
    stopped = _api_shas(monkeypatch, paused="멈춤")                              # 사업 멈춤 — 확정도 sha도 없음
    assert all(s is None for _, s in stopped.values())
