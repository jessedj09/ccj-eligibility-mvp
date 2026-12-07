"""test_city_residence_extract.py — 비수도권 시·군 거주 요건 추출(docs/15 4-3, 파싱 세션 몫).

틀린 '지원 불가'를 막는 것이 먼저다: 못 읽거나 모호하면 보류하고, 나열된 지역은 전부 읽거나 보류한다.
시·군 기준표 도우미(src/cities.py)는 뒷단 몫이라 여기서는 같은 모양의 가짜 도우미로 추출기 규칙만 시험한다.
정규 이름 글자를 직접 쓰지 않고 도우미 결과와 비교한다(이름 결정 — 예: 전남광주통합특별시 — 은 뒷단·사용자 몫).
진짜 도우미가 있으면 마지막 시험이 운영 공고 원문 문장(2026-12-06 대조)으로 같은 규칙을 확인한다.
"""
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

import sheet_extract as X  # noqa: E402
from source_verify import normalize  # noqa: E402

_ALIASES = {
    "구미시": "경상북도 구미시", "경상북도구미시": "경상북도 구미시", "칠곡군": "경상북도 칠곡군",
    "옹진군": "인천광역시 옹진군", "충주시": "충청북도 충주시", "속초시": "강원특별자치도 속초시",
    "익산시": "전북특별자치도 익산시", "나주시": "전남광주통합특별시 나주시", "전라남도나주시": "전남광주통합특별시 나주시",
    "전남광주통합특별시나주시": "전남광주통합특별시 나주시", "대구광역시달서구": "대구광역시 달서구",
    "경기도양주시": "양주시",      # 뒷단 약속: 경기 시·군은 regions.json 이름으로 돌려줌(cities.json에 없음)
    # 시·도 없이 겹치는 이름(고성군 강원·경남, 중구 광역시 여러 곳)은 None
}


def _fake_cities(**extra):
    aliases = {**_ALIASES, **extra}

    def sido_of(name):              # 정규 이름("시·도 시·군")에만 답한다 — 추출기가 regions.json 이름을 넘기면 안 됨
        if " " not in name:
            raise KeyError(name)
        return name.split(" ", 1)[0]
    m = types.ModuleType("cities")
    m.resolve = aliases.get
    m.sido_of = sido_of
    return m


@pytest.fixture
def C(monkeypatch):
    fake = _fake_cities()
    monkeypatch.setitem(sys.modules, "cities", fake)
    return fake


@pytest.fixture
def no_helper(monkeypatch):
    monkeypatch.setattr(X, "_cities", lambda: None)


def _city(text):
    return X._permanent_rental([normalize(text)])["city"]


def _residence(*pages):
    return X._public_rental([normalize(p) for p in pages])["residence"]


# ---------------------------------------------------------------- 영구임대 city — 경기·서울·인천(지금 값 그대로)
def test_single_gyeonggi_city_is_filled_as_before(no_helper):
    f = _city("입주자모집공고일(2026.08.20.) 현재 양주시에 거주(주민등록이 등재)하는 무주택세대구성원 중 영구임대주택 입주적격자에 한합니다")
    assert (f.status, f.value) == (X.FILLED, "양주시")


def test_listed_gyeonggi_cities_are_all_read_not_the_last_one(no_helper):
    # 예전 식은 마지막 '동두천시'만 잡아 채웠다 — 양주 주민에게 틀린 '지원 불가'. 이제 둘 다(어느 한 곳 거주)
    f = _city("입주자모집공고일(2026.08.20.) 현재 양주시, 동두천시에 거주하는 성년자인 무주택세대구성원으로서")
    assert (f.status, f.value) == (X.FILLED, ["양주시", "동두천시"])


@pytest.mark.parametrize("answer", ["양주시", "경기도 양주시"])   # 도우미가 선택지 이름·정규 이름 어느 쪽으로 줘도
def test_gyeonggi_city_with_province_prefix_keeps_the_choice_name(answer, monkeypatch):
    monkeypatch.setitem(sys.modules, "cities", _fake_cities(경기도양주시=answer))
    assert _city("현재 경기도 양주시에 거주하는 성년자인 무주택세대구성원").value == "양주시"


# ---------------------------------------------------------------- 영구임대 city — 비수도권(도우미)
def test_non_capital_city_is_held_without_helper(no_helper):
    f = _city("입주자모집공고일(2026.12.03.) 현재 구미시에 거주하는 성년자인 무주택세대구성원")
    assert f.status == X.HELD and f.value is None


def test_non_capital_city_is_read_with_helper(C):
    f = _city("입주자모집공고일(2026.12.03.) 현재 구미시에 거주하는 성년자인 무주택세대구성원")
    assert (f.status, f.value) == (X.FILLED, C.resolve("구미시"))
    assert f.page == 1 and "구미시에거주" in f.quote


def test_city_with_province_prefix_is_read(C):
    f = _city("현재 전남광주통합특별시 나주시에 거주하는 성년자인 무주택세대구성원으로서 아래의 소득")
    assert (f.status, f.value) == (X.FILLED, C.resolve("전남광주통합특별시나주시"))


def test_metropolitan_district_is_read_only_with_its_city(C):
    assert _city("현재 대구광역시 달서구에 거주하는 무주택세대구성원").value == C.resolve("대구광역시달서구")
    f = _city("현재 중구에 거주하는 무주택세대구성원")          # 광역시 여러 곳 — 모호
    assert f.status == X.HELD and f.value is None


def test_ambiguous_county_without_province_is_held(C):
    f = _city("현재 고성군에 거주하는 성년자인 무주택세대구성원")   # 강원·경남
    assert f.status == X.HELD and f.value is None


def test_listed_non_capital_cities_are_all_read(C):
    f = _city("현재 구미시·칠곡군에 거주하는 성년자인 무주택세대구성원")
    assert (f.status, f.value) == (X.FILLED, [C.resolve("구미시"), C.resolve("칠곡군")])


@pytest.mark.parametrize("text", ["현재 구미시, 고성군에 거주하는 성년자인 무주택세대구성원",   # 하나가 모호
                                  "현재 양주시 및 구미시에 거주하는 성년자인 무주택세대구성원"])  # 하나를 도우미 없이 못 읽음
def test_list_is_held_when_any_item_is_unread(text, monkeypatch):
    if "고성군" in text:
        monkeypatch.setitem(sys.modules, "cities", _fake_cities())
    else:
        monkeypatch.setattr(X, "_cities", lambda: None)
    f = _city(text)
    assert f.status == X.HELD and f.value is None


def test_sentence_fragments_are_not_passed_as_place_names(C):
    f = _city("현재 주민등록상 구미시에 거주하는 성년자인 무주택세대구성원")
    assert f.status == X.HELD and f.value is None


def test_priority_wording_in_the_residence_sentence_is_held(C):
    f = _city("현재 구미시에 거주하는 무주택세대구성원에게 우선공급")
    assert f.status == X.HELD and "순위" in f.how


# ---------------------------------------------------------------- 공공임대 residence — 주택건설지역 = 시·도 목록
ELIG = "입주자모집공고일 현재 당해 주택건설지역에 거주하는 무주택세대구성원으로서 아래의 기준을 충족하는 사람"
ELIG_RULE = ("입주자모집공고일 현재 주택건설지역(주택공급에 관한 규칙 제4조 제3항 각 호 해당지역 기재)에 거주하는 "
             "무주택세대구성원으로서 아래의 기준을 충족하는 사람")


def _compete(x, other):
    return (f"동일순위 내 경쟁 시 해당 주택건설지역({x})의 거주자에게 우선공급하고, 남은 주택이 있을 경우 "
            f"다른 지역({x} 외 {other}) 거주자에게 공급")


def test_construction_area_is_the_union_at_province_level(C):
    f = _residence(ELIG_RULE, _compete("익산시", "전북특별자치도"))
    assert (f.status, f.value, f.page) == (X.FILLED, ["전북특별자치도"], 2)
    f = _residence(ELIG, _compete("구미시", "경상북도 및 대구광역시"))
    assert f.value == ["경상북도", "대구광역시"]


def test_construction_area_is_held_without_helper(no_helper):
    f = _residence(ELIG_RULE, _compete("익산시", "전북특별자치도"))
    assert f.status == X.HELD and f.value is None


def test_construction_area_is_held_without_the_competition_sentence(C):
    f = _residence(ELIG)
    assert f.status == X.HELD and f.value is None


def test_construction_area_is_held_when_the_city_is_outside_the_list(C):
    f = _residence(ELIG, _compete("구미시", "충청북도"))
    assert f.status == X.HELD and "목록에 없음" in f.how


def test_construction_area_is_held_when_a_province_is_unread(C):
    f = _residence(ELIG, _compete("나주시", "전라남도"))      # 통합으로 거주지 선택지에서 빠진 옛 이름 — 풀지 않고 보류
    assert f.status == X.HELD and f.value is None
    f = _residence(ELIG, _compete("나주시", "전남광주통합특별시"))
    assert f.value == ["전남광주통합특별시"]


def test_construction_area_is_held_when_sentences_disagree(C):
    f = _residence(ELIG, _compete("구미시", "경상북도"), _compete("구미시", "경상북도 및 대구광역시"))
    assert f.status == X.HELD and "서로 다름" in f.how


def test_construction_area_with_a_gyeonggi_city_is_held(C):
    f = _residence(ELIG, _compete("경기도양주시", "서울특별시"))     # 수도권 꼴은 이 경로가 아님 — 보류(오류 없이)
    assert f.status == X.HELD and f.value is None


def test_capital_construction_area_is_unchanged(C):
    f = _residence("현재 주택건설지역(경기도, 서울특별시, 인천광역시)에 거주하는 무주택세대구성원")
    assert (f.status, f.value) == (X.FILLED, "수도권")


# ---------------------------------------------------------------- 진짜 도우미 + 운영 공고 원문 문장(2026-12-06 대조)
PERMANENT = {   # 원문 문장 → 도우미에 물을 지역 글자
    "현재충주시에거주하는성년자인무주택세대구성원으로서아래의소득,자산보유기준": "충주시",
    "현재옹진군에거주하는성년자인무주택세대구성원으로서아래의소득,자산보유기준": "옹진군",
    "현재속초시에거주하는성년자인무주택세대구성원으로서아래의소득,자산보유기준": "속초시",
    "현재구미시에거주하는성년자인무주택세대구성원으로서아래의소득,자산보유기준": "구미시",
    "현재전남광주통합특별시나주시에거주하는성년자인무주택세대구성원으로서아래의소득,자산보유기준": "전남광주통합특별시나주시",
}


def test_live_sentences_with_the_real_helper():
    real = pytest.importorskip("cities")
    for sentence, place in PERMANENT.items():
        f = X._permanent_rental([sentence])["city"]
        want = real.resolve(place)
        assert want is not None, place
        assert (f.status, f.value) == (X.FILLED, want), sentence
    f = X._public_rental(["현재주택건설지역(주택공급에관한규칙제4조제3항각호해당지역기재)에거주하는무주택세대구성원으로서",
                          "동일순위내경쟁시해당주택건설지역(익산시)의거주자에게우선공급하고,남은주택이있을경우"
                          "다른지역(익산시외전북특별자치도)거주자에게공급"])["residence"]
    assert f.value == ["전북특별자치도"]
    f = X._public_rental(["현재당해주택건설지역에거주하는무주택세대구성원으로서아래의기준을충족하는사람",
                          "동일순위내경쟁시해당주택건설지역(구미시)의거주자에게우선공급하고,남은주택이있을경우"
                          "다른지역(구미시외경상북도및대구광역시)거주자에게공급"])["residence"]
    assert f.value == ["경상북도", "대구광역시"]
