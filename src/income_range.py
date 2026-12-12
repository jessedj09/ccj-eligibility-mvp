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


# 맞벌이 여부(2026-12-12 사용자 승인): 모르면 엔진 기본값(외벌이)으로 판정하지 않고 외벌이·맞벌이 두 경우로 판정해 합친다 —
# 같으면 그대로, 갈리면 그 조건만 정보 부족이 되어 '맞벌이 여부'를 묻는다. 모르던 때는 맞벌이 부부가 외벌이 한도로 묻지도 않고
# '지원 어려움'을 받았다(2인 650만: 14건). 그 계층 조건이 맞벌이를 읽을 때만 나눈다.
# 맞벌이일 수 없는 사람(미혼·한부모·1인 가구)은 나누지 않고 외벌이로 본다 — 나누면 혼인 조건 없이 맞벌이 기준선이 있는 계층(장기전세 일반·
# 공공분양 일반공급)에서 확정이던 결론 540개가 '맞벌이 여부' 질문이 됐다(검토 지적 12-12). 혼인 상태·가구원수를 모르면 나눈다.
DUAL = "dual_income"
RANGE = "monthly_income"      # 소득 범위의 두 끝이 갈리면 물을 항목 — 정확한 소득(화면 이름은 find._label)
NOT_COUPLE = ("미혼", "한부모")


def dual_unknown(m) -> bool:
    return m.common.get(DUAL) is None


def _couple(marital, size) -> bool:
    return marital not in NOT_COUPLE and size != 1


def could_be_dual(m) -> bool:
    """맞벌이일 수 있는가 — 미혼·한부모·1인 가구가 아니면(모르면 포함)."""
    return _couple(m.common.get("marital_status"), m.common.get("household_size"))


def _dual(m, v):
    return dataclasses.replace(m, common={**m.common, DUAL: v})


def splits(m, inputs=None) -> bool:
    """그 계층(조건이 읽는 필드 inputs — LayerRuleSet.inputs, None이면 늘)을 split_eval로 판정해야 하는가 —
    소득 범위가 있거나, 맞벌이를 모르는데 그 계층이 맞벌이를 읽을 때(맞벌이일 수 없으면 split_eval이 외벌이로 채운다)."""
    return has_range(m) or (dual_unknown(m) and (inputs is None or DUAL in inputs))


def split_eval(m, inputs, fn, merge=None):
    """fn(프로필) → 결과를 경우마다 불러 합친다 — 맞벌이 모름(외벌이·맞벌이) 안에서 소득 범위(두 끝).
    merge(a, b, 갈린 항목) = 두 결과 합치기(기본 combine). 나눌 것이 없으면 fn(m) 그대로."""
    merge = merge or combine
    if dual_unknown(m) and (inputs is None or DUAL in inputs):
        if not could_be_dual(m):
            return split_eval(_dual(m, False), inputs, fn, merge)
        return merge(split_eval(_dual(m, False), inputs, fn, merge), split_eval(_dual(m, True), inputs, fn, merge), DUAL)
    pair = ends(m)
    if pair is not None:
        return merge(fn(pair[0]), fn(pair[1]), RANGE)
    return fn(m)


def household_split(p, inputs, fn):
    """재판소(/evaluate — 판정 입력 HouseholdProfile을 바로 받음)용 split_eval: 맞벌이(dual_income None)를 모르고 그 계층이 맞벌이를
    읽으면 외벌이·맞벌이로 fn(프로필)을 불러 합친다(맞벌이일 수 없으면 외벌이). 소득 범위는 흥신소 입력에만 있어 여기선 나누지 않는다."""
    if p.dual_income is None and (inputs is None or DUAL in inputs):
        if not _couple(p.marital_status, p.household_size):
            return fn(dataclasses.replace(p, dual_income=False))
        return combine(fn(dataclasses.replace(p, dual_income=False)), fn(dataclasses.replace(p, dual_income=True)), DUAL)
    return fn(p)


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


def combine(lo: EvaluationResult, hi: EvaluationResult, axis: Optional[str] = None) -> EvaluationResult:
    """두 경우의 엔진 결과 → 하나. 조건마다 두 경우가 같으면 그대로, 다르면(한쪽에만 있어도) 정보 부족으로 옮기고 판정을 다시 정한다.
    두 경우 판정이 같아도 목록은 늘 합친다 — 아래 끝 목록을 그대로 쓰면 위 끝에서만 걸리는 소득 조건이 빠져 '자산만 줄이면 지원 가능' 같은
    틀린 안내가 나온다(검토 지적 12-12). 판정은 바뀌지 않는다: 소득과 무관한 조건은 두 끝이 같고 소득 조건은 단조(lte)라,
    둘 다 불충족이면 공통 불충족이, 둘 다 수동 확인이면 공통 수동 확인이, 둘 다 정보 부족이면 공통 정보 부족이 남는다.
    axis = 두 경우를 가른 항목(DUAL·RANGE) — 그 때문에만 정보 부족이 된 조건은 split에 적어, 추가 질문이 그 조건의 입력 전부가 아니라
    그 항목만 묻게 한다(matcher.missing_fields — 이미 넣은 소득을 다시 묻지 않게). 한쪽이라도 그 자체로 정보 부족이면 적지 않는다."""
    if "NOT_OFFERED" in (lo.verdict, hi.verdict):
        return lo
    ids = []
    for r in (lo, hi):
        for k in LISTS:
            ids += [x for x in getattr(r, k) if x not in ids]
    lists = {k: [] for k in LISTS}
    split = {}
    for rid in ids:
        a, b = _where(lo, rid), _where(hi, rid)
        lists[a if a == b else "unknown"].append(rid)
        sides = [r for r, w in ((lo, a), (hi, b)) if w == "unknown"]
        if (a == b and a != "unknown") or (a != b and axis is None) or any(rid not in r.split for r in sides):
            continue
        fields = ([axis] if a != b else []) + [f for r in sides for f in r.split[rid]]
        split[rid] = list(dict.fromkeys(fields))
    reasons = {rid: (lo.review_reasons.get(rid) or hi.review_reasons.get(rid)) for rid in lists["review"]}
    tracks = {tid: combine(lo.tracks[tid], hi.tracks[tid], axis) if tid in hi.tracks else lo.tracks[tid] for tid in lo.tracks}
    total = len(ids)
    return dataclasses.replace(lo, verdict=_verdict(lists), score=round(len(lists["matched"]) / total * 100, 1) if total else None,
                               review_reasons={k: v for k, v in reasons.items() if v is not None}, tracks=tracks, split=split, **lists)
