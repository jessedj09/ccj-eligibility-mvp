# -*- coding: utf-8 -*-
"""income_range.py — 소득 '대략 고르기' 판정(베타 UX v5 B2, 2026-12-12 사용자 승인).

흥신소 입력은 세대 전체 월소득을 범위로 고를 수 있다(master.income_household_min/max, 원 — min 포함·max 미포함, 끝이 열리면 None).
판정은 엔진·규칙을 바꾸지 않고 범위의 **두 끝으로 한 번씩** 돌려 합친다:
- 두 끝의 결과가 같으면 그 결과(범위 전체가 기준 안이면 충족, 밖이면 불충족).
- 다르면 결과가 갈린 조건을 '정보 부족'(정확한 소득을 넣으면 판정)으로 — 판정은 엔진 우선순위(불충족 > 수동 확인 > 정보 부족)대로 다시 정한다.
두 끝만 보면 되는 근거: 등록 규칙의 소득 조건은 모두 '이하'(lte) 비교다(2026-12-12 전수 확인, tests/test_income_range.py가 계속 확인).
정확한 금액(income_household)이 있으면 범위는 쓰지 않는다. 범위는 세대 소득 자리(1인 가구는 본인 소득도 — matcher.scoped_profile)에만 들어간다.
"""
import dataclasses
from typing import Optional, Tuple

from rule_engine import EvaluationResult

# 위가 열린 범위(예: 700만 원 이상)의 위 끝 — 어떤 소득 기준보다 큰 값(월 1조 원)
OPEN_TOP = 10 ** 12
LISTS = ("matched", "failed", "review", "unknown")


def has_range(m) -> bool:
    """범위만 있고 정확한 금액은 없는가."""
    return m.income_household is None and (m.income_household_min is not None or m.income_household_max is not None)


def ends(m) -> Optional[Tuple[object, object]]:
    """범위의 두 끝을 정확한 금액으로 넣은 MasterProfile 두 개(아래 끝, 위 끝) — 범위가 없으면 None."""
    if not has_range(m):
        return None
    lo = m.income_household_min if m.income_household_min is not None else 0
    hi = m.income_household_max - 1 if m.income_household_max is not None else OPEN_TOP
    clear = dict(income_household_min=None, income_household_max=None)
    return (dataclasses.replace(m, income_household=lo, **clear),
            dataclasses.replace(m, income_household=max(lo, hi), **clear))


def validate(lo: Optional[int], hi: Optional[int]) -> Optional[str]:
    """범위 값 검사 — 문제가 있으면 사람이 읽을 이유, 없으면 None."""
    for name, v in (("income_household_min", lo), ("income_household_max", hi)):
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v < 0):
            return f"{name}은 0 이상의 정수(원)여야 합니다 — {v!r}"
    if lo is not None and hi is not None and hi <= lo:
        return f"income_household_max({hi})는 income_household_min({lo})보다 커야 합니다(max 미포함)"
    return None


def _where(r: EvaluationResult, rid: str) -> Optional[str]:
    return next((k for k in LISTS if rid in getattr(r, k)), None)


def _verdict(lists) -> str:
    return ("INELIGIBLE" if lists["failed"] else "MANUAL_REVIEW" if lists["review"]
            else "NEEDS_INFO" if lists["unknown"] else "ELIGIBLE")


def combine(lo: EvaluationResult, hi: EvaluationResult) -> EvaluationResult:
    """두 끝의 엔진 결과 → 범위의 결과. 조건마다 두 끝이 같으면 그대로, 다르면(한쪽에만 있어도) 정보 부족으로 옮기고 판정을 다시 정한다.
    두 끝 판정이 같아도 목록은 늘 합친다 — 아래 끝 목록을 그대로 쓰면 위 끝에서만 걸리는 소득 조건이 빠져 '자산만 줄이면 지원 가능' 같은
    틀린 안내가 나온다(검토 지적 12-12). 판정은 바뀌지 않는다: 소득과 무관한 조건은 두 끝이 같고 소득 조건은 단조(lte)라,
    둘 다 불충족이면 공통 불충족이, 둘 다 수동 확인이면 공통 수동 확인이, 둘 다 정보 부족이면 공통 정보 부족이 남는다."""
    if "NOT_OFFERED" in (lo.verdict, hi.verdict):
        return lo
    ids = []
    for r in (lo, hi):
        for k in LISTS:
            ids += [x for x in getattr(r, k) if x not in ids]
    lists = {k: [] for k in LISTS}
    for rid in ids:
        a, b = _where(lo, rid), _where(hi, rid)
        lists[a if a == b else "unknown"].append(rid)
    reasons = {rid: (lo.review_reasons.get(rid) or hi.review_reasons.get(rid)) for rid in lists["review"]}
    tracks = {tid: combine(lo.tracks[tid], hi.tracks[tid]) if tid in hi.tracks else lo.tracks[tid] for tid in lo.tracks}
    total = len(ids)
    return dataclasses.replace(lo, verdict=_verdict(lists), score=round(len(lists["matched"]) / total * 100, 1) if total else None,
                               review_reasons={k: v for k, v in reasons.items() if v is not None}, tracks=tracks, **lists)
