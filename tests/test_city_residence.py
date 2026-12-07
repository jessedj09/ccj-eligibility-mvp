# -*- coding: utf-8 -*-
"""test_city_residence.py — 비수도권 시·군 거주 요건(A안, docs/15 — 사용자 결정 2026-12-06: A안·㉠·(가)).

- 기준표 rules/reference/cities.json + 도우미 src/cities.py(resolve·resolve_list·sido_of): 모르거나 모호하면 None(보류).
- regions.json ㉠: '광주광역시'·'전라남도' → '전남광주통합특별시' 하나. 예전 값은 사람·공고가 있는 곳을 읽을 때만 바꾼다
  (저장된 내 조건·프로필 파일·수집 공고 지역 칸). 공고문 요건 글자의 맨 이름 '광주광역시'는 통합특별시 전체가 아니라 풀지 않는다.
- 엔진·빌더: residence_city(정규 이름) — 시·도가 다르면 불충족, 시·도 안·시·군 모름이면 정보 부족, 다른 시·군이면 불충족.
"""
import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import cities as C  # noqa: E402
import form_spec as FS  # noqa: E402
import rule_data as RD  # noqa: E402
from profile_io import household_from_dict, master_from_dict, upgrade, upgrade_common  # noqa: E402
from rule_engine import HouseholdProfile, evaluate, validate_profile  # noqa: E402

import gen_c6_public as PUB  # noqa: E402
import templates as T  # noqa: E402

GUMI, POHANG, CHILGOK = "경상북도 구미시", "경상북도 포항시", "경상북도 칠곡군"


# ------------------------------------------------------------------ 기준표·도우미
def test_table_covers_every_metropolitan_unit_except_gyeonggi():
    groups = RD.region_groups()
    table = C.cities()
    sidos = set(groups["서울·인천"]) | set(groups["그 밖의 시도"])
    assert set(table) == sidos - {"세종특별자치시"}            # 세종은 아래 시·군·구가 없다, 경기는 regions.json이 시·군 단위
    assert len(table["서울특별시"]) == 25 and len(table["전남광주통합특별시"]) == 27 and len(table["인천광역시"]) == 11
    assert "군위군" in table["대구광역시"] and "군위군" not in table["경상북도"]
    assert {"제물포구", "영종구", "검단구"} <= set(table["인천광역시"]) and "중구" not in table["인천광역시"]
    assert all(" " in n and n.split(" ", 1)[0] in table for n in C.city_names())


@pytest.mark.parametrize("text,name", [
    ("경상북도구미시", GUMI), ("경북 구미시", GUMI), ("구미시", GUMI),
    ("전남광주통합특별시나주시", "전남광주통합특별시 나주시"), ("전라남도나주시", "전남광주통합특별시 나주시"),
    ("광주광역시 북구", "전남광주통합특별시 북구"), ("광산구", "전남광주통합특별시 광산구"),
    ("강원도고성군", "강원특별자치도 고성군"), ("경남고성군", "경상남도 고성군"), ("전라북도익산시", "전북특별자치도 익산시"),
    ("인천광역시동구", "인천광역시 제물포구"), ("인천 옹진군", "인천광역시 옹진군"), ("대구군위군", "대구광역시 군위군"),
    ("경기도양주시", "양주시"), ("경기 광주시", "광주시"), ("양주시", "양주시"), ("광주시", "광주시"),
    ("서울", "서울특별시"), ("강원도", "강원특별자치도"), ("세종시", "세종특별자치시"), ("경상북도", "경상북도"),
])
def test_resolve(text, name):
    assert C.resolve(text) == name


@pytest.mark.parametrize("text", [
    "고성군", "중구", "동구", "강서구",                   # 시·도 없이 겹치는 이름
    "인천중구", "인천광역시 중구",                         # 2026-07 둘로 나뉜 구
    "광주광역시", "전라남도", "광주", "전남",               # 통합으로 없어진 시·도의 맨 이름 — 통합특별시 전체가 아니다
    "경기도", "익산", "없는시", "",
])
def test_resolve_ambiguous_or_unknown_is_none(text):
    assert C.resolve(text) is None


def test_resolve_list_reads_all_or_nothing():
    assert C.resolve_list("구미시, 칠곡군") == [GUMI, CHILGOK]
    assert C.resolve_list("경상북도 및 대구광역시") == ["경상북도", "대구광역시"]
    assert C.resolve_list("양주시ㆍ동두천시·양주시") == ["양주시", "동두천시"]
    assert C.resolve_list("구미시,고성군") is None and C.resolve_list("") is None


def test_sido_of():
    assert C.sido_of(GUMI) == "경상북도" and C.sido_of("양주시") == "경기도" and C.sido_of("경상북도") == "경상북도"
    assert C.sido_of("구미시") is None


def test_bad_table_is_refused():
    with pytest.raises(C.CityDataError):
        C.check({"경기도": ("수원시",)})                       # 경기는 regions.json 몫
    with pytest.raises(C.CityDataError):
        C.check({"광주광역시": ("북구",)})                      # 지금 시·도 이름이 아님
    with pytest.raises(C.CityDataError):
        C.check({"경상북도": ("구미시", "구미시")})


# ------------------------------------------------------------------ regions.json ㉠·예전 값
def test_regions_use_merged_name_and_aliases():
    names = RD.region_names()
    assert "전남광주통합특별시" in names and not {"광주광역시", "전라남도"} & names
    assert RD.region_aliases() == {"광주광역시": "전남광주통합특별시", "전라남도": "전남광주통합특별시"}
    assert RD.region_alias("전라남도") == "전남광주통합특별시" and RD.region_alias("양주시") == "양주시"


def old_file(**common):
    return {"schema": "ccj-profile/1", "master": {"birth_date": "1980-01-01"},
            "common": {"marital_status": "미혼", "household_size": 1, **common}}


def test_saved_old_region_names_are_read_as_merged_name():
    m = master_from_dict(old_file(residence_area="광주광역시", spouse_residence_area="전라남도"))
    assert m.common["residence_area"] == "전남광주통합특별시" == m.common["spouse_residence_area"]
    p = household_from_dict({"residence_area": "전라남도", "age": 40, "marital_status": "미혼", "home_ownership": "무주택"})
    assert p.residence_area == "전남광주통합특별시" and validate_profile(p) == []
    assert upgrade(old_file(residence_area="광주광역시"))["common"]["residence_area"] == "전남광주통합특별시"


def test_city_left_from_another_province_is_unknown():
    assert upgrade_common({"residence_area": "경상북도", "residence_city": "전북특별자치도 익산시"})["residence_city"] is None
    assert upgrade_common({"residence_area": "수원시", "residence_city": GUMI})["residence_city"] is None
    assert upgrade_common({"residence_area": "광주광역시", "residence_city": "전남광주통합특별시 북구"}) == \
        {"residence_area": "전남광주통합특별시", "residence_city": "전남광주통합특별시 북구"}
    assert upgrade_common({"residence_city": GUMI}) == {"residence_city": GUMI}      # 거주지 모름이면 그대로


def test_city_value_must_be_standard_name():
    def hp(**kw):
        return HouseholdProfile(profile_id="t", age=40, marital_status="미혼", home_ownership="무주택", **kw)
    assert validate_profile(hp(residence_area="경상북도", residence_city=GUMI)) == []
    assert validate_profile(hp(residence_city="구미시"))


def test_rule_city_list_must_be_standard_names():
    c = RD._Compiler()
    c.compile({"in": [{"var": "residence_city"}, [GUMI]]}, "t")
    with pytest.raises(RD.RuleDataError):
        c.compile({"in": [{"var": "residence_city"}, ["구미시"]]}, "t")


# ------------------------------------------------------------------ 빌더·엔진
def test_residence_check_shapes():
    assert PUB.residence_check("양주시") == {"in": [{"var": "residence_area"}, ["양주시"]]}
    assert PUB.residence_check(["경상북도", "대구광역시"]) == {"in": [{"var": "residence_area"}, ["경상북도", "대구광역시"]]}
    assert PUB.residence_check(GUMI) == {"all": [{"in": [{"var": "residence_area"}, ["경상북도"]]},
                                                 {"in": [{"var": "residence_city"}, [GUMI]]}]}
    mixed = PUB.residence_check(["양주시", GUMI])
    assert list(mixed) == ["any"] and len(mixed["any"]) == 2
    with pytest.raises(ValueError):
        PUB.residence_check(["구미시"])
    with pytest.raises(ValueError):
        PUB.residence_check([])


@pytest.fixture(scope="module")
def permanent():
    """N33(양주회천 영구임대) 정답 시트의 거주 시·군만 바꿔 빌더로 만든 공고 — 엔진으로 판정."""
    def make(city):
        sheet = copy.deepcopy(T.gold_sheet("N33"))
        sheet["params"]["city"] = city
        doc, _missing = T.build(sheet, T.pdf_of("N33"))
        return RD.build_notice(doc)
    return {"gumi": make(GUMI), "list": make([GUMI, CHILGOK])}


def pv(notice, **kw):
    base = dict(profile_id="T", age=40, marital_status="혼인중", home_ownership="무주택", household_size=3,
                monthly_income=1_000_000, total_assets=10_000_000, car_value=0, children_birth_dates=[],
                welfare_status="해당없음", is_supported_single_parent=False, housing_weak_type="해당없음",
                disabled_spouse_qualifies=False, livelihood_medical_recipient=True, merit_person=False,
                north_korean_defector=False, child_facility_leaver=False, supports_elderly_parent=False,
                comfort_women_victim=False)
    base.update(kw)
    return evaluate(HouseholdProfile(**base), notice, "일반").verdict


def test_city_requirement_verdicts(permanent):
    n = permanent["gumi"]
    assert pv(n, residence_area="경상북도", residence_city=GUMI) == "ELIGIBLE"
    assert pv(n, residence_area="경상북도") == "NEEDS_INFO"                                 # 시·도 안, 시·군 모름
    assert pv(n, residence_area="경상북도", residence_city=POHANG) == "INELIGIBLE"          # 다른 시·군
    assert pv(n, residence_area="전북특별자치도") == "INELIGIBLE"                             # 시·도 밖이면 시·군 몰라도 불충족
    assert pv(n, residence_area="양주시") == "INELIGIBLE"
    assert pv(n) == "NEEDS_INFO"
    assert "residence_city" in n.layers["일반"].inputs


def test_city_list_means_any_of_them(permanent):
    n = permanent["list"]
    assert pv(n, residence_area="경상북도", residence_city=CHILGOK) == "ELIGIBLE"
    assert pv(n, residence_area="경상북도", residence_city=POHANG) == "INELIGIBLE"


def test_layer_form_asks_city_right_after_residence(permanent):
    names = [f["name"] for f in FS.fields_for(permanent["gumi"].layers["일반"].inputs)]
    i = names.index("residence_area")
    assert names[i + 1] == "residence_city"
    city = FS.fields_for(permanent["gumi"].layers["일반"].inputs)[i + 1]
    assert city["ask_only"] is False and GUMI in city["options_by"]["groups"]["경상북도"]


def test_master_form_city_is_asked_only_by_follow_up_questions():
    full = FS.master_form()
    names = [f["name"] for f in full["fields"]]
    city = full["fields"][names.index("residence_city")]
    assert names.index("residence_city") == names.index("residence_area") + 1
    assert city["ask_only"] is True and city["options_by"]["field"] == "residence_area"
    assert set(city["show_if"]["in"]) == set(C.cities()) and "경기도" not in city["show_if"]["in"]
    assert sorted(city["options"]) == sorted(C.city_names())
    basic = FS.basic_form()
    assert "residence_city" not in [f["name"] for f in basic["fields"]]
    for form in (full, basic):
        assert form["region_aliases"]["광주광역시"] == "전남광주통합특별시"
        assert "전남광주통합특별시" in form["region_options"] and "광주광역시" not in form["region_options"]


def test_find_question_asks_city_only():
    """흥신소: 시·도는 넣었고 시·군이 필요한 공고만 남으면 추가 질문은 '거주 시·군' 하나."""
    import find as F
    import matcher as M
    known = dict(welfare_status="해당없음", is_supported_single_parent=False, housing_weak_type="해당없음",
                 disabled_spouse_qualifies=False, livelihood_medical_recipient=True, merit_person=False,
                 north_korean_defector=False, child_facility_leaver=False, supports_elderly_parent=False,
                 comfort_women_victim=False, children_birth_dates=[])
    f = old_file(residence_area="경상북도", **known)
    f["master"].update(home_self="무주택", home_household="무주택", income_household=1_000_000, income_self=1_000_000,
                       assets_household=10_000_000, assets_self=10_000_000, car_household=0, car_self=0)
    m = master_from_dict(f)
    sheet = copy.deepcopy(T.gold_sheet("N33"))
    sheet["params"]["city"] = GUMI
    doc, _ = T.build(sheet, T.pdf_of("N33"))
    n = RD.build_notice(doc)
    matches = [M.Match(n, "일반", M.evaluate_layer(m, n, "일반"))]
    asked = [q["field"] for q in F.questions(matches, m)]
    assert "residence_city" in asked and "residence_area" not in asked


# ------------------------------------------------------------------ 교차 확인(docs/15 4-5)
def _gumi_doc():
    sheet = copy.deepcopy(T.gold_sheet("N33"))
    sheet["params"]["city"] = GUMI
    return T.build(sheet, T.pdf_of("N33"))[0]


def _Analysis(doc):
    import draft
    return draft.Draft(status=draft.OK, template="lh.permanent_rental", program="영구임대", notice=RD.build_notice(doc), doc=doc,
                       announcement_date=doc["announcement_date"])


def test_region_clash_compares_read_residence_with_notice_province():
    import find as F
    a = _Analysis(_gumi_doc())
    assert F.residence_sidos(a.doc) == {"경상북도"}
    assert F.region_clash(a, {"region": "경상북도"}) is None
    assert "전북특별자치도" in F.region_clash(a, {"region": "전북특별자치도"})
    assert F.region_clash(a, {"region": "광주광역시"}) is not None                    # 예전 이름 칸도 통합 시·도로 비교
    for skip in ("전국", "", None, "경상북도 외"):                                     # 전국·빈칸·시·도 이름이 아님 — 확인 안 함
        assert F.region_clash(a, {"region": skip}) is None
    # 원문에서 인용을 찾지 못해 보류한 거주 조건(판정 틀 기본값 — 예: 비수도권 든든전세의 '수도권')은 읽은 지역으로 세지 않는다
    a.held_conditions = {layer: {c["id"] for c in ldoc["conditions"] if c["id"].endswith("-region")}
                         for layer, ldoc in a.doc["layers"].items()}
    assert F.residence_sidos(a.doc, a.held_conditions) == set()
    assert F.region_clash(a, {"region": "전북특별자치도"}) is None
    import json
    capital = json.loads((ROOT / "rules" / "notices" / "N37.json").read_text(encoding="utf-8"))   # 공공임대 수도권 거주
    assert F.residence_sidos(capital) == {"서울특별시", "인천광역시", "경기도"}
    assert F.residence_sidos({"layers": {}}) == set() and F.residence_sidos(None) == set()


def test_card_with_clashing_analysis_is_blocked_not_confirmed():
    import find as F
    import live_notices as L
    from datetime import date
    n = L.link(L.LiveNotice(source=L.LH_SOURCE, external_id="Y", title="익산 영구임대주택 입주자 모집", issuer="LH", kind="영구임대",
                            region="전북특별자치도", announced="2026-12-01", window_start="2026-12-09", window_end="2026-12-10",
                            status="공고중", url="u"))
    row = dict(n.as_dict(), template="lh.permanent_rental", detail_key={}, related=[], request_count=0)
    m = master_from_dict(old_file(residence_area="전북특별자치도"))
    card, _ = F.judge_row(m, row, date(2026, 12, 6), analyzed=lambda r: _Analysis(_gumi_doc()))
    assert card["basis"] != F.CONFIRMED
    assert card["analysis"]["state"] == F.BLOCKED and card["analysis"]["upload"] is False
    assert "경상북도" in card["analysis"]["reason"]
    ok, _ = F.judge_row(m, dict(row, region="경상북도"), date(2026, 12, 6), analyzed=lambda r: _Analysis(_gumi_doc()))
    assert ok["basis"] == F.CONFIRMED


# ------------------------------------------------------------------ 수집 공고 지역 칸·예비 판정
def test_old_region_column_still_matches_merged_province():
    import find as F
    assert F._region_ok({"region": "광주광역시"}, ["전남광주통합특별시"])
    assert F._region_ok({"region": "전남광주통합특별시"}, ["전남광주통합특별시"])
    assert not F._region_ok({"region": "경상북도"}, ["전남광주통합특별시"])


def test_preview_never_lends_city_requirement_to_whole_province():
    import live_judge as J

    class Index:
        def conditions(self, nid, layer):
            check = PUB.residence_check(GUMI)
            import json
            return {"X-region": ("residence_area", json.dumps(check, ensure_ascii=False, sort_keys=True), False)}
    assert J.foreign_regions("X", "일반", "경상북도", Index()) == {"X-region": "residence_area"}
    assert J.notice_sido("광주광역시") == "전남광주통합특별시"
