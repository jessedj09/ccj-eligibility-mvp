# -*- coding: utf-8 -*-
"""test_age_unknown.py — 나이 모름(생년월일 미입력) = 나이 조건 '정보 부족' (2026-12-05 사용자 결정 B).

전에는 두 경로가 따로 틀렸다: 공고 하나 판정 API(/evaluate)는 age=null이면 입력 검사에서 TypeError로 500,
흥신소(match_all·/match·/find)는 생년월일이 없으면 나이를 0세로 채워 성년 조건은 '수동 확인', 청년 나이 조건은
'지원 불가'로 오판했다. 화면은 두 곳 다 생년월일을 필수로 받아 이 경로에 가지 않지만, API를 직접 부르거나 나중에
'작성 중' 조건으로 찾기를 붙이면 드러난다.
"""
from datetime import date

import pytest
from matcher import MasterProfile, match_all
from notices_data import ALL_NOTICES
from rule_engine import HouseholdProfile, validate_profile

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

import api.main as api  # noqa: E402

client = TestClient(api.app)
AGE_RULE = ("-adult", "-age")


def _age_rules(ids):
    return [r for r in ids if r.endswith(AGE_RULE)]


def test_validate_profile_accepts_unknown_age_but_still_checks_range():
    ok = HouseholdProfile(profile_id="T", age=None, marital_status="혼인중", home_ownership="무주택")
    assert validate_profile(ok) == []
    bad = HouseholdProfile(profile_id="T", age=150, marital_status="혼인중", home_ownership="무주택")
    assert validate_profile(bad) == ["나이는 0~120 사이여야 합니다."]


@pytest.mark.parametrize("nid", ["N48", "N1"])     # N48: 분양 성년 조건 있음 / N1: 나이 조건 없음 — 둘 다 전에는 500
def test_evaluate_with_null_age_is_not_a_server_error(nid):
    r = client.post("/evaluate", json={"notice_id": nid, "layer": "신혼부부",
                                       "profile": {"age": None, "marital_status": "혼인중", "home_ownership": "무주택"}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert not _age_rules(x["rule_id"] for x in body["failed"])
    assert not _age_rules(x["rule_id"] for x in body["review"])
    if nid == "N48":
        assert "N48-NM-adult" in [x["rule_id"] for x in body["unknown"]]


def test_evaluate_out_of_range_age_is_still_rejected():
    r = client.post("/evaluate", json={"notice_id": "N48", "layer": "신혼부부",
                                       "profile": {"age": 150, "marital_status": "혼인중", "home_ownership": "무주택"}})
    assert r.status_code == 422


@pytest.mark.parametrize("marital", ["미혼", "혼인중", "예비신혼", "한부모"])
def test_match_without_birth_date_puts_age_conditions_in_needs_info(marital):
    m = MasterProfile(home_self="무주택", home_household="무주택", common={"marital_status": marital, "household_size": 2})
    rows = match_all(m, ALL_NOTICES)
    assert rows
    asked = 0
    for x in rows:
        r = x.result
        assert not _age_rules(r.failed), (x.notice.notice_id, x.layer, r.failed)          # 0세로 '지원 불가' 없음
        assert not _age_rules(r.review_reasons), (x.notice.notice_id, x.layer)            # 0세로 '수동 확인' 없음
        asked += len(_age_rules(r.unknown))
    assert asked > 0                                                                      # 나이 조건은 정보 부족으로


def test_match_with_minor_birth_date_still_goes_to_manual_review():
    m = MasterProfile(home_self="무주택", home_household="무주택", birth_date=date(2010, 1, 1),
                      common={"marital_status": "혼인중", "household_size": 2})
    rows = [x for x in match_all(m, ALL_NOTICES) if x.notice.notice_id == "N48" and x.layer == "신혼부부"]
    assert rows and "N48-NM-adult" in rows[0].result.review_reasons


def test_find_questions_ask_birth_date_when_missing():
    """흥신소 '이것만 알려 주시면' — 나머지를 다 넣고 생년월일만 비우면 질문에 age가 오른다(화면은 age → 생년월일 입력란).
    전에는 0세로 채워 age가 정보 부족에 오르지 않았다."""
    import find
    m = MasterProfile(home_self="무주택", home_household="무주택", income_self=4_000_000, income_household=4_000_000,
                      assets_self=50_000_000, assets_household=50_000_000, car_self=0, car_household=0,
                      common={"marital_status": "미혼", "household_size": 1, "residence_area": "서울특별시"})
    rows = match_all(m, ALL_NOTICES)
    assert "age" not in find._given(m)
    assert "age" in {q["field"] for q in find.questions(rows, m)}
