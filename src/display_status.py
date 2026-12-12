# -*- coding: utf-8 -*-
"""display_status.py — 엔진 판정(5상태)을 화면의 3상태(지원 가능 / 보류 / 지원 불가)로 보여 주는 대응표(PRD v2.1 F18).

엔진의 5상태는 바꾸지 않는다. '보류'는 원인마다 사용자가 할 일이 달라 원인을 함께 보인다.
"""
import re
from dataclasses import dataclass
from typing import Optional

ELIGIBLE_GROUP, HOLD_GROUP, INELIGIBLE_GROUP, NOT_OFFERED_GROUP = "지원 가능", "보류", "지원 불가", "해당 없음"
GROUP_ICON = {ELIGIBLE_GROUP: "✅", HOLD_GROUP: "🟡", INELIGIBLE_GROUP: "❌", NOT_OFFERED_GROUP: "➖"}

CONTACT = "LH 1600-1004 / SH 1600-3456"   # 공고문에 적힌 임대 문의·ARS 번호


@dataclass(frozen=True)
class Display:
    group: str              # 지원 가능 / 보류 / 지원 불가 / 해당 없음
    icon: str               # 원인까지 구분한 아이콘
    cause: Optional[str]    # 보류 원인(보류일 때만)
    todo: str               # 사용자가 할 일
    kind: Optional[str] = None   # 보류 갈래(R-② 2026-11-14): input / source / ambiguous / self_report / input_check

    @property
    def title(self) -> str:
        return self.group + (f" — {self.cause}" if self.cause else "")


DISPLAY = {
    "ELIGIBLE": Display(ELIGIBLE_GROUP, "✅", None,
                        "확인한 필수조건을 모두 충족했습니다. 순위·추첨·서류심사는 판정하지 않으니 신청 전 공고 원문을 확인하세요."),
    "INELIGIBLE": Display(INELIGIBLE_GROUP, "❌", None,
                          "충족하지 못한 조건이 하나라도 있으면 신청할 수 없습니다. 아래 근거를 확인하세요."),
    "NEEDS_INFO": Display(HOLD_GROUP, "⚠️", "추가 정보 필요",
                          "판정에 필요한 정보가 비어 있습니다. '추가로 입력하면 판정할 수 있는 조건'을 입력하면 판정됩니다."),
    "MANUAL_REVIEW": Display(HOLD_GROUP, "🔍", "수동 확인 필요",
                             "원문 해석이 갈리거나 자기신고로만 확인되는 조건이 있어 자동으로 확정하지 않았습니다. "
                             f"공고문 해당 쪽을 확인하거나 공고 기관({CONTACT})에 문의하세요."),
    "NOT_OFFERED": Display(NOT_OFFERED_GROUP, "➖", None, "이 공고에는 해당 계층의 공급이 없습니다."),
}


def display(verdict: str) -> Display:
    return DISPLAY[verdict]


# 모든 판정 결과에 붙는 공통 문구(PRD v3 5절 — '참고용 판정' 표현은 쓰지 않는다)
COMMON_NOTE = "판정 근거는 조건별로 표시한 공고문 원문입니다. 최종 자격은 공고 기관의 서류 심사로 확정됩니다."


ONLY_SENTENCES = frozenset({"unclassified", "restriction"})
ONLY_SENTENCES_TODO = ("이 문장 말고는 확인한 조건을 모두 충족합니다. 아래 문장이 본인에게 해당하는 제한인지 공고문 해당 쪽에서 확인하세요 — "
                       "해당하지 않으면 지원 가능입니다.")
WIDEN_TODO = ("확인한 조건으로는 지원 불가입니다. 다만 아래 문장(신청 자격을 넓히는 규정)에 해당하면 신청할 수 있으니 공고문 해당 쪽을 "
              "확인하세요.")
COMPUTE_TODO = ("확인한 조건으로는 지원 불가입니다. 다만 아래 문장은 이 공고의 소득·자산·가구원수 산정 방법입니다 — 이 방법대로 다시 계산한 값이 "
                "기준 안이면 신청할 수 있으니 공고문 해당 쪽을 확인하세요.")
WIDEN_COMPUTE_TODO = ("확인한 조건으로는 지원 불가입니다. 다만 아래 문장(신청 자격을 넓히는 규정·이 공고의 산정 방법)에 따라 신청할 수 있을 수 "
                      "있으니 공고문 해당 쪽을 확인하세요.")
NOT_BLOCKING = frozenset({"widen", "compute"})   # '지원 가능'을 막지 않는 확인할 곳 — 넓힘(12-03)·산정 기준(12-13 A안)
FACT_TODO = ("확인한 조건은 모두 충족합니다. 아래 사실에 해당하지 않으면 입력란의 '추가 확인'에서 '아니오'(또는 '모두 해당 없음')로 답하고 "
             "다시 판정하세요. 해당하면 표시한 공고문 쪽에서 신청할 수 있는지 확인하세요.")


def display_checks(n: int, kinds=()) -> Display:
    """자동 분석 공고에서 그 사용자의 결론이 확실하지 않은 곳에 따라 갈릴 때(v3 사용자 단위 확정, src/grading.py).
    확인할 곳이 규칙에 없는 문장뿐이면(엔진은 '지원 가능') 그 문장 말고는 모두 충족했다고 알린다(R-③ 보완 B, 2026-11-15)."""
    if kinds and set(kinds) <= NOT_BLOCKING:  # 넓힘·산정 기준만 — 확인한 조건으로는 지원 불가, 그 문장에 따라 신청 가능할 수 있음
        todo = WIDEN_TODO if set(kinds) == {"widen"} else COMPUTE_TODO if set(kinds) == {"compute"} else WIDEN_COMPUTE_TODO
        return Display(HOLD_GROUP, "🔍", f"확인 필요 {n}건", todo, kind=SOURCE)
    if kinds and set(kinds) <= {"fact"}:     # 추가 확인 사실만 남음(src/extra_facts, 2026-12-02) — 답하면 풀린다
        return Display(HOLD_GROUP, "🔍", f"확인 필요 {n}건", FACT_TODO, kind=INPUT)
    if kinds and set(kinds) <= ONLY_SENTENCES:
        return Display(HOLD_GROUP, "🔍", f"원문 확인 {n}건", ONLY_SENTENCES_TODO, kind=SOURCE)
    return Display(HOLD_GROUP, "🔍", f"원문 확인 {n}건",
                   "다른 조건으로는 결론이 정해지지 않았습니다. 아래 표시한 곳만 공고문 원문에서 확인하면 결과가 확정됩니다.",
                   kind=SOURCE)


# ------------------------------------------------------------------ 보류 나누기(R-② 2026-11-14 사용자 결정, 점검 세션 docs/13 2-4)
# 보류 한 칸을 원인별 갈래로 — 갈래마다 사용자가 할 일이 다르다. 엔진 5상태·사유 코드는 그대로, 표시만 나눈다(4분류 집계에서는 모두 '확정 아님').
INPUT, SOURCE, AMBIGUOUS, SELF_REPORT, INPUT_CHECK = "input", "source", "ambiguous", "self_report", "input_check"
HOLD_KINDS = (INPUT, SOURCE, AMBIGUOUS, SELF_REPORT, INPUT_CHECK)
_INTERP = re.compile(r"\[([^\[\]]*=(?:충족|불충족)[^\[\]]*)\]\s*$")


def _ambiguous_todo(details) -> str:
    """해석이 갈리는 조건 — 해석별 결과를 알면 'A로 보면 …, B로 보면 …'으로 보이고 문의처를 붙인다."""
    shown = []
    for d in details:
        m = _INTERP.search(d)
        if m:
            parts = [x.strip() for x in m.group(1).split(",")]
            shown.append(" / ".join("'{}' 해석이면 {}".format(*p.rsplit("=", 1)) for p in parts if "=" in p))
    head = "공고문 원문의 해석이 갈려 결과가 해석에 따라 달라집니다"
    return (head + (f"({'; '.join(shown)})" if shown else "") +
            f". 어느 해석이 맞는지는 공고 기관({CONTACT})에 문의하세요 — 문의할 때 아래 조건과 원문 쪽을 알려 주세요.")


def display_result(verdict: str, review_reasons=None, checks: int = 0, check_kinds=(), unknown=()) -> Display:
    """엔진 결과 → 화면 표시. 보류는 갈래를 정해 할 일을 붙인다(갈래 없는 보류 없음 — tests/test_hold_kinds.py).
    갈래 순서: 원문 확인(자동 분석 공고 — 엔진이 '지원 가능'일 때만 생겨 입력 확인과 함께 나오지 않음) > 입력 확인 > 해석이 갈림 >
    자기신고 > 입력하면 판정. unknown(정보 부족 조건)이 함께 있으면 해석·자기신고 문구에 '입력도 하라'를 덧붙인다
    (수동 확인이 정보 부족보다 우선이라 '입력하면 판정'이 가려지므로 — 점검 세션 권고 2026-11-15)."""
    if "first_come" in check_kinds:          # 선착순 모집(2026-11-15 사용자 결정) — 결론을 확정하지 않고 공고문·현황 확인
        from live_notices import FIRST_COME_NOTE
        return Display(HOLD_GROUP, "🔍", "확인 필요 — 선착순 모집", FIRST_COME_NOTE, kind=SOURCE)
    if "relaxed" in check_kinds:             # 입주자격 완화 공고(같은 날 사용자 결정) — 같은 방식
        from live_notices import RELAXED_NOTE
        return Display(HOLD_GROUP, "🔍", "확인 필요 — 입주자격 완화 공고", RELAXED_NOTE, kind=SOURCE)
    if checks and not (verdict == "NEEDS_INFO" and set(check_kinds) <= NOT_BLOCKING):
        return display_checks(checks, check_kinds)
    if verdict == "NEEDS_INFO":
        return Display(HOLD_GROUP, "⚠️", "입력하면 판정",
                       "판정에 필요한 정보가 비어 있습니다. 아래 '추가로 입력하면 판정할 수 있는 조건'을 입력하면 판정됩니다.", kind=INPUT)
    if verdict != "MANUAL_REVIEW":
        return display(verdict)
    reasons = list((review_reasons or {}).values())
    codes = {getattr(r, "code", None) for r in reasons}
    if "INPUT_INCONSISTENT" in codes:
        return Display(HOLD_GROUP, "✏️", "입력 확인",
                       "입력하신 가구원수와 혼인·자녀 정보가 서로 맞지 않습니다. 가구원수(본인·배우자·자녀 포함)를 다시 확인해 주세요.",
                       kind=INPUT_CHECK)
    if "AMBIGUOUS_SOURCE" in codes or "SELF_REPORT_UNVERIFIED" not in codes:   # 사유를 모르는 수동 확인도 해석 갈림 쪽(문의처 안내)
        return Display(HOLD_GROUP, "⚖️", "해석이 갈림",
                       _ambiguous_todo(r.detail for r in reasons if getattr(r, "code", None) == "AMBIGUOUS_SOURCE") + _also_input(unknown),
                       kind=AMBIGUOUS)
    if unknown:
        return Display(HOLD_GROUP, "🙋", "자기신고",
                       "서류로만 확인되는 요건이 있어 자동으로 확정하지 않았습니다. 아래 조건의 원문을 확인하세요." + _also_input(unknown),
                       kind=SELF_REPORT)
    return Display(HOLD_GROUP, "🙋", "자기신고",
                   "서류로만 확인되는 요건이 있어 자동으로 확정하지 않았습니다. 본인이 그 요건에 해당하면 지원 가능, 아니면 지원 불가입니다 — "
                   "아래 조건의 원문을 확인하세요.", kind=SELF_REPORT)


def _also_input(unknown) -> str:
    return (" 그리고 비어 있는 정보가 있어 판정이 끝나지 않았습니다 — 아래 '추가로 입력하면 판정할 수 있는 조건'도 입력하세요."
            if unknown else "")
