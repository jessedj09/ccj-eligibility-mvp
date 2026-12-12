# -*- coding: utf-8 -*-
"""test_d4_form.py — ④-4: 입력 양식 정의(src/form_spec.py)와 판정 API GET /form · birth_date.

공개 화면(Next.js)은 /form이 주는 양식대로만 그린다 — 양식이 계층이 읽는 항목을 빠뜨리면 그 조건은 늘 '정보 부족'이 된다.
"""
from datetime import date, timedelta

import form_spec as F
import pytest
from notices_data import ALL_NOTICES
from rule_engine import HouseholdProfile

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

import api.main as api  # noqa: E402

client = TestClient(api.app)
PROFILE_FIELDS = set(HouseholdProfile.__dataclass_fields__)


def test_every_layer_input_is_asked_or_derived():
    for nid, n in ALL_NOTICES.items():
        for layer, ls in n.layers.items():
            asked = {f["name"] for f in F.fields_for(ls.inputs)}
            for name in ls.inputs:
                assert name in asked or name in F.DERIVED, (nid, layer, name)


def test_fields_are_profile_fields_with_known_types():
    types = {"age", "select", "tri", "bool", "int", "amount", "car", "date", "children", "region"}
    every = set(F.REGION_LABELS) | set(F.CHOICE_FIELDS) | set(F.C4_CHOICES) | set(F.C4_BOOLS) | set(F.C4_AMOUNTS)
    for f in F.fields_for(every | {"house_head_status", "is_social_rookie", "student_status", "grad_or_dropout_date",
                                   "marriage_date", "parents_count"}):
        assert f["name"] in PROFILE_FIELDS and f["type"] in types, f
        if "show_if" in f:
            assert f["show_if"]["field"] in PROFILE_FIELDS


def test_only_layer_inputs_are_added():
    n = ALL_NOTICES["N12"]
    names = [f["name"] for f in F.fields_for(n.layers["청년"].inputs)]
    assert "school_area" not in names and "marriage_date" not in names
    assert names[:2] == ["age", "marital_status"]


def test_dual_income_and_subscription_only_when_the_layer_reads_them():
    """맞벌이·청약통장은 그 계층이 읽을 때만 묻는다(12-13 사용자 승인 — 검토 review/eval-r5). 예전엔 모든 계층에 늘 넣었다."""
    def names(nid, layer):
        return {f["name"] for f in F.fields_for(ALL_NOTICES[nid].layers[layer].inputs)}
    n1 = names("N1", "신혼부부")                   # 행복주택 신혼부부: 맞벌이는 읽고, 청약통장은 입주 전까지라 판정에 안 씀
    assert "dual_income" in n1 and "has_subscription_account" not in n1
    for nid in ("N3", "N12"):                      # 청년: 둘 다 안 읽음
        assert not {"dual_income", "has_subscription_account"} & names(nid, "청년"), nid
    n56 = names("N56", "신혼부부")
    assert {"dual_income", "has_subscription_account"} <= n56
    n46 = names("N46", "신혼부부")                 # 분양: 청약통장과 딸린 칸(기간·횟수)
    assert {"has_subscription_account", "subscription_months"} <= n46
    # 안전장치: 딸린 칸만 읽어도 가입 여부 칸을 함께(딸린 칸 show_if가 가리킬 곳)
    only = {f["name"]: f for f in F.fields_for({"subscription_months"})}
    assert "has_subscription_account" in only and only["subscription_months"]["show_if"]["field"] == "has_subscription_account"
    assert F.SUBSCRIPTION_HELP == "주택청약종합저축·청약저축 모두 해당돼요. 공고일 기준으로 봐요."
    for nid, n in ALL_NOTICES.items():             # 등록 공고 전부: 칸이 있음 ⇔ 계층이 읽음(청약통장은 딸린 칸 포함)
        for layer, ls in n.layers.items():
            got = {f["name"] for f in F.fields_for(ls.inputs)}
            assert ("dual_income" in got) == ("dual_income" in ls.inputs), (nid, layer)
            reads = "has_subscription_account" in ls.inputs or any(f in ls.inputs for f in F.SUBSCRIPTION_INTS)
            assert ("has_subscription_account" in got) == reads, (nid, layer)


def test_draft_form_follows_the_same_rule():
    """자동 분석 초안(form_for에 초안 NoticeRuleSet)도 같은 규칙 — 등록 공고와 같은 fields_for를 쓴다."""
    import draft
    import source_verify as sv
    d = draft.make_draft(sv.pdf_path("N1").read_bytes(), pages=sv.pdf_pages("N1"), exclude="N1")
    assert d.notice is not None
    for layer, ls in d.notice.layers.items():
        got = {f["name"] for f in F.form_for(d.notice, layer)["fields"]}
        assert ("dual_income" in got) == ("dual_income" in ls.inputs), layer
        reads = "has_subscription_account" in ls.inputs or any(f in ls.inputs for f in F.SUBSCRIPTION_INTS)
        assert ("has_subscription_account" in got) == reads, layer
    assert any("dual_income" in ls.inputs for ls in d.notice.layers.values())    # 신혼부부 초안 계층은 맞벌이를 묻는다


def test_streamlit_screen_uses_the_same_definitions():
    src = (api.Path(api.__file__).resolve().parent.parent / "ops" / "preview.py").read_text(encoding="utf-8")
    assert "from form_spec import" in src
    for const in ("REGION_LABELS = {", "CHOICE_FIELDS = {", "C4_BOOLS = {", "C4_AMOUNTS = {", "C4_CHOICES = {"):
        assert const not in src, f"ops/preview.py가 {const}를 따로 정의함 — src/form_spec.py 한 곳에"


def test_form_endpoint_has_scope_notes_and_region_options():
    nid = next(nid for nid, n in ALL_NOTICES.items() for ls in n.layers.values() if "residence_area" in ls.inputs)
    layer = next(lay for lay, ls in ALL_NOTICES[nid].layers.items() if "residence_area" in ls.inputs)
    j = client.get("/form", params={"notice_id": nid, "layer": layer}).json()
    assert j["announcement_date"] == ALL_NOTICES[nid].announcement_date.isoformat()
    region = next(f for f in j["fields"] if f["name"] == "residence_area")
    assert region["type"] == "region" and "서울특별시" in j["region_options"] and j["region_options"][0] == "해당없음"
    assert any(f.get("scope") for f in j["fields"])
    assert client.get("/form", params={"notice_id": "N12", "layer": "없음"}).status_code == 404
    assert client.get("/form", params={"layer": "청년"}).status_code == 422


def test_birth_date_becomes_age_on_announcement_day():
    ann = ALL_NOTICES["N12"].announcement_date
    turns_40 = date(ann.year - 40, ann.month, ann.day)

    def age_of(birth):
        body = {"birth_date": birth.isoformat(), "marital_status": "미혼", "home_ownership": "무주택", "household_size": 1}
        r = client.post("/evaluate", json={"notice_id": "N12", "layer": "청년", "profile": body})
        assert r.status_code == 200, r.text
        return r.json()

    on_day, day_after = age_of(turns_40), age_of(turns_40 + timedelta(days=1))
    assert on_day["verdict"] != day_after["verdict"] or on_day["failed"] != day_after["failed"]
    both = {"birth_date": "2000-01-01", "age": 25, "marital_status": "미혼", "home_ownership": "무주택", "household_size": 1}
    assert client.post("/evaluate", json={"notice_id": "N12", "layer": "청년", "profile": both}).status_code == 422
    bad = dict(both, birth_date="2000-13-01")
    bad.pop("age")
    assert client.post("/evaluate", json={"notice_id": "N12", "layer": "청년", "profile": bad}).status_code == 422
