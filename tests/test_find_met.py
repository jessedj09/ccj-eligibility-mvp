# -*- coding: utf-8 -*-
"""흥신소 카드 '충족한 조건' 칩(met, 2026-12-12 화면 요청 — v5 결과 카드 '✓무주택 ✓소득').

지킬 것: 이 공고문으로 확정한 판정(CONFIRMED)의 지원 가능·확인 필요 카드만, 최대 3개, MET_ORDER 순.
예비 판정(다른 공고 기준)·지원 어려움·판정하지 않는 카드는 []. 소득을 범위로 골랐으면 두 끝 모두 충족할 때만 '소득'."""

import pytest

import test_find as T  # noqa: E402 — 경로 설정 포함
import test_find_status3 as S  # noqa: E402
import find as F  # noqa: E402
import live_notices as L  # noqa: E402
from matcher import Match, evaluate_layer  # noqa: E402
from notices_data import ALL_NOTICES  # noqa: E402
from profile_io import master_from_dict  # noqa: E402


def _check(c):
    met = c["met"]
    assert isinstance(met, list) and len(met) <= F.MAX_MET
    assert met == [x for x in F.MET_ORDER if x in met]                    # 순서·중복 없음
    if c["basis"] != F.CONFIRMED or c["status3"] not in (F.S_ELIGIBLE, F.S_CHECK):
        assert met == []


@pytest.mark.parametrize("profile", S.PROFILES, ids=range(len(S.PROFILES)))
def test_met_invariants_over_profiles(profile):
    for c in S.run(profile)["items"]:
        _check(c)


def test_preview_cards_have_no_met():
    cards = [c for p in S.PROFILES for c in S.run(p)["items"] if c["basis"] == F.PREVIEW]
    assert cards, "예비 판정 카드가 없으면 이 시험이 뜻이 없다"
    assert all(c["met"] == [] for c in cards)


def _registered_row(nid):
    n = ALL_NOTICES[nid]
    return {"source": "registered", "external_id": nid, "title": n.title, "issuer": n.meta.get("issuer"), "kind": "",
            "region": "", "announced": n.announcement_date.isoformat(), "window_start": None, "window_end": None,
            "status": "", "url": "", "program": n.meta.get("program"), "template": None, "registered_id": nid,
            "route": L.REGISTERED, "related": []}


YOUTH_1 = {"schema": "ccj-profile/1",
           "master": {"birth_date": "1995-03-01", "home_self": "무주택", "home_household": "무주택",
                      "income_household": 3_000_000, "assets_household": 50_000_000, "car_household": 0},
           "common": {"marital_status": "미혼", "household_size": 1, "house_head_status": "세대주",
                      "residence_area": "서울특별시", "has_subscription_account": True, "children_birth_dates": []}}


def test_eligible_registered_cards_show_home_and_income():
    m = master_from_dict(YOUTH_1)
    cards = [F.judge_row(m, _registered_row(nid), T.AT.date())[0] for nid in ALL_NOTICES]
    for c in cards:
        _check(c)
    eligible = [c for c in cards if c["status3"] == F.S_ELIGIBLE]
    assert eligible
    assert all(c["met"] and c["met"][0] == "무주택" for c in eligible)      # 지원 가능이면 무주택 조건은 늘 충족
    assert any("소득" in c["met"] for c in eligible)


def _with_income(**inc):
    p = {**YOUTH_1, "master": {k: v for k, v in YOUTH_1["master"].items() if k != "income_household"}}
    p["master"].update(inc)
    return master_from_dict(p)


def test_income_chip_with_range_only_when_both_ends_meet():
    rng = _with_income(income_household_min=2_500_000, income_household_max=4_000_000)
    lo, hi = _with_income(income_household=2_500_000), _with_income(income_household=3_999_999)
    straddle = 0
    for n in ALL_NOTICES.values():
        for layer in n.layers:
            chips = {k: F._met_chips(Match(n, layer, evaluate_layer(x, n, layer))) for k, x in
                     (("rng", rng), ("lo", lo), ("hi", hi))}
            both = "소득" in chips["lo"] and "소득" in chips["hi"]
            assert ("소득" in chips["rng"]) == both, (n.notice_id, layer, chips)
            straddle += ("소득" in chips["lo"]) != ("소득" in chips["hi"])
    assert straddle, "기준선에 걸친 계층이 없으면 이 시험이 뜻이 없다"


def test_unlikely_and_unjudged_cards_have_no_met():
    home_owner = {**YOUTH_1, "master": {**YOUTH_1["master"], "home_self": "유주택", "home_household": "유주택"}}
    m = master_from_dict(home_owner)
    cards = [F.judge_row(m, _registered_row(nid), T.AT.date())[0] for nid in ALL_NOTICES]
    assert any(c["status3"] == F.S_UNLIKELY for c in cards)
    assert all(c["met"] == [] for c in cards if c["status3"] in (F.S_UNLIKELY, None))
    for c in cards:
        assert "무주택" not in c["met"]                                       # 유주택이면 '무주택' 칩은 나오지 않는다


# ---- 올린 공고 초안(grading.judge) — 원문으로 확인하지 못한 조건은 엔진이 충족으로 셌어도 ✓를 붙이지 않는다(검토 review/eval-r5 4528447)
def _draft_card(nid, held=None, **kw):
    import draft as D
    import test_find_analysis_state as A
    n = ALL_NOTICES[nid]
    import json
    from pathlib import Path
    doc = json.loads((Path(__file__).resolve().parents[1] / "rules" / "notices" / f"{nid}.json").read_text(encoding="utf-8"))
    d = D.Draft(D.OK, notice=n, held_conditions=held or {}, doc=doc, **kw)
    r = A.row(n.title, n.meta.get("program") or "행복주택")
    r["template"], r["registered_id"], r["region"] = "lh.happy_housing", None, ""
    return F.judge_row(master_from_dict(YOUTH_1), r, T.AT.date(), analyzed=lambda _r: d)[0]


def _income_eligible_notice():
    m = master_from_dict(YOUTH_1)
    for nid, n in ALL_NOTICES.items():
        for layer in n.layers:
            r = evaluate_layer(m, n, layer)
            if r.verdict == "ELIGIBLE" and "소득" in F._met_chips(Match(n, layer, r)) and len(n.layers) == 1:
                ids = [c.rule_id for c in n.layers[layer].conditions if F.MET_CHIPS.get(c.field) == "소득"]
                if ids:
                    return nid, layer, ids
    raise AssertionError("소득 칩이 붙는 한 계층 공고가 없다")


def test_draft_held_income_condition_gets_no_income_chip():
    nid, layer, income_ids = _income_eligible_notice()
    plain = _draft_card(nid)
    assert plain["basis"] == F.CONFIRMED and plain["status3"] == F.S_ELIGIBLE and "소득" in plain["met"]
    held = _draft_card(nid, {layer: set(income_ids)})
    assert held["basis"] == F.CONFIRMED and held["status3"] == F.S_CHECK      # 보류 조건 → 확인 필요
    assert "소득" not in held["met"] and held["met"]                           # 다른 충족 조건은 그대로


@pytest.mark.parametrize("kw", [{"first_come": True}, {"relaxed": "p.3 입주자격 완화"}])
def test_draft_first_come_or_relaxed_has_no_met(kw):
    nid, _, _ = _income_eligible_notice()
    card = _draft_card(nid, **kw)
    assert card["status3"] == F.S_CHECK and card["met"] == []
