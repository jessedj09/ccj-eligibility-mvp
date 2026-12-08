"""test_elderly_notation.py — LH 고령자복지주택 추출의 표기 차이(2026-12-08, 운영 DB 막힌 2건 원문).

뜻이 같은 표기만 받는다: 제목 '(영구)' 줄임(자산·자동차 한도가 영구임대형 금액일 때만), 출생일 'YYYY년M월D일(포함)',
금액 괄호 표기 '(24,500)만원'. 영구임대형인지 확실하지 않으면 지금처럼 보류한다.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

import sheet_extract as X  # noqa: E402
from source_verify import normalize  # noqa: E402

TITLE_FULL = "○○ 고령자복지주택(영구임대) 예비입주자 모집"
TITLE_SHORT = "남해창선 고령자복지주택(영구) 예비입주자 모집(입주자모집공고일:2026.12.02.)"
ELIG_DOT = "입주자모집공고일(2026.12.02.) 현재 만65세 이상(1961.12.02. 이전출생)으로서 무주택세대구성원 요건을 만족하고, 공급신청자격"
ELIG_KOREAN = ("입주자모집공고일(2026.11.27.) 현재 만65세 이상(1961년 11월 27일(포함) 이전 출생자)으로서 무주택세대구성원 요건을 "
               "만족하고, 공급신청자격 순위 중")
LIMITS_PAREN = ("총자산기준 세대구성원 전원이 보유하고 있는 총자산 가액합산기준 (24,500)만원 이하 "
                "자동차기준 세대구성원 전원이 보유하고 있는 개별자동차가액 (4,542)만원 이하")
LIMITS_PLAIN = "가액합산기준 24,500만원 이하 개별자동차가액 4,542만원 이하"
LIMITS_OTHER = "가액합산기준 (34,500)만원 이하 개별자동차가액 (4,542)만원 이하"   # 다른 판정 틀의 금액


def _ew(*pages):
    return X._elderly_welfare([normalize(p) for p in pages])


def test_full_title_and_plain_limits_are_read_as_before():
    f = _ew(TITLE_FULL, ELIG_DOT, LIMITS_PLAIN)
    assert (f["kind"].status, f["kind"].value) == (X.FILLED, "영구임대")
    assert f["asset_quote"].value == "가액합산기준24,500만원이하" and f["car_quote"].value == "개별자동차가액4,542만원이하"
    assert f["eligibility_quote"].status == X.FILLED


def test_parenthesized_limits_are_quoted_as_written():
    f = _ew(TITLE_FULL, ELIG_DOT, LIMITS_PAREN)
    assert (f["asset_quote"].status, f["asset_quote"].value, f["asset_quote"].page) == (X.FILLED, "가액합산기준(24,500)만원이하", 3)
    assert (f["car_quote"].status, f["car_quote"].value) == (X.FILLED, "개별자동차가액(4,542)만원이하")


def test_short_title_is_permanent_only_with_permanent_limits():
    f = _ew(TITLE_SHORT, ELIG_DOT, LIMITS_PAREN)
    assert (f["kind"].status, f["kind"].value, f["kind"].page) == (X.FILLED, "영구임대", 1)


def test_short_title_without_permanent_limits_is_held():
    for limits in (LIMITS_OTHER, ""):
        f = _ew(TITLE_SHORT, ELIG_DOT, limits)
        assert f["kind"].status == X.HELD and f["kind"].value is None and "(영구)" in f["kind"].how


def test_no_type_in_title_is_held_as_before():
    f = _ew("○○ 고령자복지주택 예비입주자 모집", ELIG_DOT, LIMITS_PLAIN)
    assert f["kind"].status == X.HELD and f["kind"].value is None


def test_korean_birth_date_form_is_the_same_eligibility_sentence():
    f = _ew(TITLE_FULL, ELIG_KOREAN, LIMITS_PAREN)
    assert f["eligibility_quote"].status == X.FILLED
    assert f["eligibility_quote"].quote.startswith("현재만65세이상(1961년11월27일(포함)이전출생자)으로서무주택세대구성원")


def test_other_age_wording_is_still_held():
    f = _ew(TITLE_FULL, "현재 만60세 이상으로서 무주택세대구성원 요건을 만족하고", LIMITS_PLAIN)
    assert f["eligibility_quote"].status == X.HELD


def test_field_order_is_unchanged():
    assert list(_ew(TITLE_FULL, ELIG_DOT, LIMITS_PLAIN)) == \
        ["kind", "eligibility_quote", "merit_quote", "general_quote", "asset_quote", "car_quote"]
