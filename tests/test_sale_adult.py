# -*- coding: utf-8 -*-
"""test_sale_adult.py — 분양 판정 틀의 성년 요건(2026-12-05 사용자 결정, docs/10 '분양 판정 틀의 성년 요건').

원문(공고마다 같은 표준 문장): "「민법」상미성년자는직계존속의사망,실종선고및행방불명등으로형제자매를부양해야하거나,자녀를부양하여야하는
세대주만신청가능" — N49 p.13, N51 p.5 등. 2024 사전청약(N56·N57)은 "…형제자매를부양하거나,자녀를양육하는세대주만신청가능".
판정: 19세 이상 충족 · 18세 이하 수동 확인(예외는 묻지 않음) · 모름 정보 부족. 청년 계층은 19~39세 조건이 따로 있어 넣지 않는다.
"""
import pytest
from rule_data import load_notice
from rule_engine import HouseholdProfile, ReviewNeeded

SALE = ["N45", "N46", "N47", "N48", "N49", "N50", "N51", "N52", "N56", "N57", "N63", "N64"]


def _adult(nid, layer):
    rs = load_notice(nid).layers[layer]
    return [c for c in rs.conditions if c.rule_id.endswith("-adult")]


@pytest.mark.parametrize("nid", SALE)
def test_every_non_youth_sale_layer_has_one_adult_condition(nid):
    for layer in load_notice(nid).layers:
        got = _adult(nid, layer)
        assert len(got) == (0 if layer == "청년" else 1), (nid, layer)


@pytest.mark.parametrize("nid", SALE)
def test_adult_is_met_from_19_review_at_18_unknown_without_age(nid):
    layer = next(l for l in load_notice(nid).layers if l != "청년")
    c = _adult(nid, layer)[0]
    check = lambda age: c.check(HouseholdProfile(profile_id="T", age=age, marital_status="혼인중", home_ownership="무주택"))   # noqa: E731
    assert check(19) is True and check(40) is True
    assert isinstance(check(18), ReviewNeeded) and "세대주" in check(18).detail
    assert check(None) is None
