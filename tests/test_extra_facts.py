# -*- coding: utf-8 -*-
"""test_extra_facts.py — 판정 전 '추가 확인 사실'과 입력 도움말 '자세히'(2026-12-02 사용자 승인 초안 B-1·B-2, 피드백 세션 전달).

- 그 사실이 걸린 공고(원문에 그 문장)·계층에서만 묻는다. 답하지 않으면 모름.
- '아니오' → 영향 없음 / '예'·'모름' → 엔진이 '지원 가능'이어도 '확인 필요(이유·쪽)' / 지원 불가·정보 부족은 그대로.
- '자세히'는 질문 수를 늘리지 않는 접힌 목록.
"""
from datetime import date

import draft
import extra_facts as XF
import form_spec as F
import pytest
from fastapi.testclient import TestClient
from notices_data import ALL_NOTICES
from rule_engine import HouseholdProfile, evaluate

from api.main import app

client = TestClient(app)
NO = {f.id: False for f in XF.FACTS}
N1_ELIGIBLE = dict(age=30, marital_status="혼인중", home_ownership="무주택", household_size=2, monthly_income=3_000_000,
                   total_assets=10_000_000, car_value=0, marriage_date="2023-01-01", children_birth_dates=[])


def test_facts_are_found_only_in_notices_that_have_the_sentence():
    n1, n49, n38 = XF.for_registered("N1"), XF.for_registered("N49"), XF.for_registered("N38")
    assert set(n1) == {"past_happy_housing", "account_converting"} and n1["past_happy_housing"] == 4
    assert set(n49) == {"account_converting", "used_marriage_birth_special"} and n49["used_marriage_birth_special"] == 3
    assert n38 == {}                                       # 공공임대(10년) — 묻지 않음
    # 매입임대는 '전환가입이 완료되어야 해당배점으로 청약신청' — 가점 항목이라 묻지 않음(피드백 세션 12-03 검토)
    for nid in ("N11", "N12", "N13", "N14", "N15", "N29"):
        assert "account_converting" not in XF.for_registered(nid), nid
    assert XF.for_layer(XF.for_registered("N13"), "신혼·신생아", ALL_NOTICES["N13"].layers[next(iter(ALL_NOTICES["N13"].layers))].inputs) == []
    for nid in ("N1", "N3", "N30", "N46", "N49", "N51", "N63"):                # 자격 꼴('청약 신청이 가능')은 그대로
        assert "account_converting" in XF.for_registered(nid), nid
    assert XF.find(["", "각각의 행복주택 거주기간을 합산한 기간은"]) == {"past_happy_housing": 2}


def test_layer_filter():
    found = XF.for_registered("N49")
    asked = {lay: [f.id for f in XF.for_layer(found, lay, ALL_NOTICES["N49"].layers[lay].inputs)] for lay in ALL_NOTICES["N49"].layers}
    assert [lay for lay, ids in asked.items() if "used_marriage_birth_special" in ids] == \
        [lay for lay in ALL_NOTICES["N49"].layers if "신혼부부" in lay]          # 특례는 신혼부부 특별공급에만
    # 청약통장 전환은 그 문장이 있는 공고의 모든 계층(문장이 '청약 신청'을 막음 — 행복주택은 통장을 판정하지 않아도)
    n3 = XF.for_registered("N3")
    assert all("account_converting" in [f.id for f in XF.for_layer(n3, lay, ALL_NOTICES["N3"].layers[lay].inputs)]
               for lay in ALL_NOTICES["N3"].layers)
    assert XF.for_layer({"account_converting": 2}, "청년", set()) == [XF.BY_ID["account_converting"]]
    assert XF.for_layer({"used_marriage_birth_special": 3}, "생애최초", set()) == []


def test_apply_lowers_only_eligible_and_only_for_yes_or_unknown():
    p = HouseholdProfile(profile_id="t", **dict(N1_ELIGIBLE, marriage_date=date(2023, 1, 1), children_birth_dates=[]))
    r = evaluate(p, ALL_NOTICES["N1"], "신혼부부")
    assert r.verdict == "ELIGIBLE"
    found, inputs = XF.for_registered("N1"), ALL_NOTICES["N1"].layers["신혼부부"].inputs
    r2, checks = XF.apply(r, [], found, "신혼부부", inputs, NO)
    assert r2 is r and checks == []
    r3, checks = XF.apply(r, [], found, "신혼부부", inputs, {})                # 모름
    assert r3.verdict == "MANUAL_REVIEW" and {c.kind for c in checks} == {"fact"}
    assert [c.page for c in checks] == [found[f.id] for f in XF.for_layer(found, "신혼부부", inputs)]
    assert checks[0].text.startswith("p.4 ") and "행복주택" in checks[0].text
    r4, checks = XF.apply(r, [], found, "신혼부부", inputs, dict(NO, past_happy_housing=True))
    assert r4.verdict == "MANUAL_REVIEW" and len(checks) == 1
    bad = evaluate(HouseholdProfile(profile_id="t", **dict(N1_ELIGIBLE, monthly_income=99_000_000, marriage_date=date(2023, 1, 1),
                                                            children_birth_dates=[])), ALL_NOTICES["N1"], "신혼부부")
    assert XF.apply(bad, [], found, "신혼부부", inputs, {}) == (bad, [])    # 지원 불가는 그대로
    with pytest.raises(ValueError):
        XF.parse_answers({"없는사실": True})
    with pytest.raises(ValueError):
        XF.parse_answers({"past_happy_housing": "예"})


def test_form_asks_facts_only_where_they_apply_and_details_are_folded():
    f = client.get("/form", params={"notice_id": "N1", "layer": "신혼부부"}).json()
    facts = [x for x in f["fields"] if x["section"] == F.FACTS]
    assert [x["name"] for x in facts] == ["fact.past_happy_housing", "fact.account_converting"]
    assert all(x["type"] == "tri" for x in facts) and f["all_none"] == {F.FACTS: F.ALL_NONE} and f["fact_prefix"] == "fact."
    by = {x["name"]: x for x in f["fields"]}
    assert by["home_ownership"]["detail"] == list(F.HOME_DETAIL) and by["total_assets"]["detail"] == list(F.ASSET_DETAIL)
    assert by["car_value"]["detail"] == list(F.CAR_DETAIL) and by["household_size"]["detail"] == list(F.HOUSEHOLD_DETAIL)
    g = client.get("/form", params={"notice_id": "N38", "layer": "일반"}).json()
    assert not [x for x in g["fields"] if x["section"] == F.FACTS]
    # 질문 수 불변 — '자세히'는 기존 입력란에 붙을 뿐
    assert len([x for x in f["fields"] if x["section"] != F.FACTS]) == len(F.fields_for(ALL_NOTICES["N1"].layers["신혼부부"].inputs))


def test_evaluate_unknown_facts_hold_and_all_no_keeps_engine_verdict():
    body = {"notice_id": "N1", "layer": "신혼부부", "profile": N1_ELIGIBLE}
    r = client.post("/evaluate", json=body).json()
    assert r["verdict"] == "MANUAL_REVIEW" and r["display"]["group"] == "보류" and r["display"]["kind"] == "input"
    assert "확인 필요" in r["display"]["title"] and {c["kind"] for c in r["checks"]} == {"fact"}
    ok = client.post("/evaluate", json=dict(body, facts=NO)).json()
    assert ok["verdict"] == "ELIGIBLE" and ok["checks"] == []
    one = client.post("/evaluate", json=dict(body, facts=dict(NO, account_converting=None))).json()
    assert [c["page"] for c in one["checks"]] == [XF.for_registered("N1")["account_converting"]]
    assert client.post("/evaluate", json=dict(body, facts={"x": True})).status_code == 422


def test_draft_snapshot_keeps_facts():
    import source_verify as sv
    d = draft.make_draft(sv.pdf_path("N1").read_bytes(), pages=sv.pdf_pages("N1"), exclude="N1")
    assert d.facts == XF.for_registered("N1")
    assert draft.from_snapshot(draft.to_snapshot(d, "x" * 64)).facts == d.facts
    old = draft.to_snapshot(d, "x" * 64)
    old.pop("facts")
    assert draft.from_snapshot(old).facts == {}            # 예전 스냅샷 — 묻지 않음(다시 분석하면 생김)


# ------------------------------------------------------------------ 처음 입력에서 한 번 받아 두기(사용자 12-02 — 자주 걸리는 질문은 한 번만)
def test_first_input_forms_ask_all_facts_once_with_all_none():
    for form in (F.master_form(), F.basic_form(), client.get("/find/form").json(), client.get("/match/form").json()):
        facts = [x["name"] for x in form["fields"] if x["section"] == F.FACTS]
        assert facts == [F.FACT_PREFIX + f.id for f in XF.FACTS] and form["all_none"] == {F.FACTS: F.ALL_NONE}
        assert F.FACTS in form["sections"] and F.FACTS not in form.get("collapsed", [])


def test_profile_file_keeps_facts_and_old_files_mean_unknown():
    import dataclasses

    from matcher import MasterProfile
    from profile_io import ProfileFormatError, master_from_dict, master_to_dict
    m = MasterProfile(home_self="무주택", common={"marital_status": "미혼"}, facts={"past_happy_housing": False,
                                                                                  "account_converting": None})
    d = master_to_dict(m)
    assert d["facts"] == {"past_happy_housing": False, "account_converting": None}
    assert master_from_dict(d) == m
    assert "facts" not in master_to_dict(dataclasses.replace(m, facts={}))      # 예전 파일과 같은 모양
    assert master_from_dict({k: v for k, v in d.items() if k != "facts"}).facts == {}
    with pytest.raises(ProfileFormatError):
        master_from_dict(dict(d, facts={"없는사실": True}))


def test_match_applies_first_input_answers():
    import dataclasses

    from matcher import MasterProfile, match_all
    from profile_io import master_to_dict
    m = MasterProfile(home_self="무주택", home_household="무주택", income_self=2_000_000, income_household=2_000_000,
                      assets_self=10_000_000, assets_household=10_000_000, car_self=0, car_household=0,
                      birth_date=date(1999, 5, 1), common={"marital_status": "미혼", "household_size": 1})
    plain = {(x.notice.notice_id, x.layer): x.verdict for x in match_all(m, ALL_NOTICES)}
    j = client.post("/match", json={"profile": master_to_dict(m)}).json()            # 답 없음 = 모름
    got = {(x["notice_id"], x["layer"]): x for x in j["matches"]}
    lowered = [k for k, v in plain.items() if v == "ELIGIBLE" and got[k]["verdict"] == "MANUAL_REVIEW"]
    assert lowered and all(XF.for_registered(nid) for nid, _ in lowered)
    assert all(got[k]["display"]["kind"] == "input" and "확인 필요" in got[k]["display"]["title"] for k in lowered)
    assert all(got[k]["verdict"] == v for k, v in plain.items() if k not in lowered)
    no = client.post("/match", json={"profile": master_to_dict(dataclasses.replace(m, facts=NO))}).json()
    assert {(x["notice_id"], x["layer"]): x["verdict"] for x in no["matches"]} == plain


def test_find_confirmed_cards_apply_answers():
    import find
    from matcher import MasterProfile
    m = MasterProfile(home_self="무주택", home_household="무주택", income_self=3_000_000, income_household=3_000_000,
                      assets_self=10_000_000, assets_household=10_000_000, car_self=0, car_household=0,
                      birth_date=date(1996, 5, 1), common={"marital_status": "혼인중", "household_size": 2,
                                                           "marriage_date": date(2023, 1, 1), "children_birth_dates": []})
    unknown, _ = find._confirmed_layers(m, ALL_NOTICES["N1"], facts=XF.for_registered("N1"))
    answered, _ = find._confirmed_layers(dataclasses_replace(m, facts=NO), ALL_NOTICES["N1"], facts=XF.for_registered("N1"))
    assert [x["verdict"] for x in answered if x["layer"] == "신혼부부"] == ["ELIGIBLE"]
    assert [x["verdict"] for x in unknown if x["layer"] == "신혼부부"] == ["MANUAL_REVIEW"]


def dataclasses_replace(m, **kw):
    import dataclasses
    return dataclasses.replace(m, **kw)


def test_account_completeness_counts_answered_facts():
    import accounts
    base = {"schema": "ccj-profile/1", "master": {}, "common": {}}
    a = accounts.completeness(base)
    b = accounts.completeness(dict(base, facts={"past_happy_housing": False}))
    assert b["total"] == a["total"] and b["filled"] == a["filled"] + 1
