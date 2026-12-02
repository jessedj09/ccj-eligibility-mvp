# -*- coding: utf-8 -*-
"""extra_facts.py — 판정 전 '추가 확인 사실'(2026-12-02 사용자 결정, 피드백 세션 전달 B-1).

공고 전체 훑기 측정(실공고 4건)에서 판정 틀에 없는 '좁히는' 조건 가운데 실제 공고에서 되풀이되는 사실만 예/아니오로 묻는다.
- 그 사실이 걸린 공고(원문에 그 문장이 있음)·계층에서만 입력 화면에 보인다 — 계층이 쓰는 질문만 묻는 지금 방식의 확장.
- '모두 해당 없음' 한 번으로 끝낼 수 있고, 답하지 않으면 '모름'(None) — 미입력과 '아니오'를 구분한다(원칙 6).
- '아니오' → 영향 없음. '예'·'모름' → 엔진이 '지원 가능'이라도 '확인 필요'(이유·쪽) — 판정은 엔진 그대로, 결론만 낮춘다.

    find(pages, layers)                       → {사실 id: 쪽}   — 공고 원문(정규화 쪽 글)에서 그 문장이 처음 나오는 쪽
    for_layer(found, layer, inputs)           → [Fact]          — 그 계층에 묻는 사실
    apply(result, checks, found, layer, inputs, answers) → (result, checks)

사실 목록은 실제 공고에서 반복되는 것만 올리고, 문구는 사용자 확인을 받는다(피드백 세션 12-02).
"""
import dataclasses
import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

SUBSCRIPTION_INPUTS = frozenset({"has_subscription_account", "subscription_months", "subscription_payment_count",
                                 "subscription_deposit"})


@dataclass(frozen=True)
class Fact:
    id: str               # 요청의 facts 키
    question: str         # 입력 화면 질문(예/아니오/모름)
    help: str
    pattern: str          # 정규화 쪽 글(source_verify.normalize — 띄어쓰기 없음)에서 찾는 문장
    check: str            # '예'·'모름'일 때 보일 이유(쪽은 앞에 붙인다)
    layer_name: str = ""  # 이 글자가 든 계층에만(빈칸 = 모든 계층)
    needs_inputs: frozenset = frozenset()   # 이 항목 중 하나를 읽는 계층에만(빈칸 = 모든 계층)
    unless: str = ""      # 찾은 자리 바로 뒤(TAIL자)에 이 글이 있으면 그 자리는 세지 않음 — 같은 문장이 자격이 아닌 뜻으로 쓰일 때


FACTS: Tuple[Fact, ...] = (
    Fact("past_happy_housing",
         "과거에 행복주택에 입주해 산 적이 있다(지금 살고 있는 경우 포함)",
         "행복주택은 예전에 산 기간까지 합쳐 공급대상별 최대 거주기간을 넘을 수 없습니다.",
         r"행복주택거주기간을?합산",
         "예전 행복주택 거주기간과 합산해 최대 거주기간을 넘으면 신청할 수 없습니다 — 공고문의 거주기간 기준을 확인하세요"),
    Fact("account_converting",
         "예전 청약통장(청약예금·부금·저축)을 주택청약종합저축으로 전환하는 중이다",
         "전환 신청자는 입주자모집공고일 전날까지 전환 가입을 마쳐야 그 통장으로 신청할 수 있습니다.",
         r"공고일전일(?:\([^)]*\))?까지(?:주택청약종합저축|종합저축)(?:으로의?)?전환|전환신청자는입주자모집공고일전일까지",
         "청약통장 전환을 공고일 전날까지 마치지 않았으면 신청할 수 없습니다 — 전환 완료일을 확인하세요",
         unless=r"해당배점"),
    # 매입임대(N11~N15·N29)는 "전환가입이 완료되어야 해당배점으로 청약신청이 가능" — 청약통장이 가점 항목일 뿐 자격이 아니다
    # (피드백 세션 12-03 검토: 등록 75건 중 '배점' 꼴은 그 6건뿐, 나머지 19건은 '해당자격으로'·'신청가능' 자격 꼴)
    # 계층 필터 없음: 행복주택은 청약통장을 '입주 전까지'로 판정하지 않지만(결정 로그 3) 전환 신청자는 공고일 전날까지 전환을
    # 마쳐야 '청약 신청'이 된다는 문장이 공고 전체에 걸린다(LH 행복주택 p.2·공공분양 p.2 — 측정 12-02)
    Fact("used_marriage_birth_special",
         "혼인특례 또는 출산특례를 전에 사용한 적이 있다",
         "혼인 전 당첨 이력이 있어도 신청할 수 있게 해 주는 혼인특례·출산특례는 다시 쓸 수 없고, 두 특례를 함께 쓸 수도 없습니다.",
         r"혼인특례를?재사용|특례(?:의)?중복적용(?:은|이)?불가|혼인특례및출산특례중복",
         "혼인특례·출산특례를 이미 썼거나 이번에 함께 써야 하면 이 특별공급에 신청할 수 없습니다 — 특례 사용 이력을 확인하세요",
         layer_name="신혼부부"),
)
BY_ID = {f.id: f for f in FACTS}
TAIL = 60                 # unless를 볼 범위(정규화 글자 수) — "…전일까지 주택청약종합저축으로의 전환가입이 완료되어야 해당배점으로"
ALL_NONE = "모두 해당 없음"


def find(pages: Sequence[str]) -> Dict[str, int]:
    """공고 원문 쪽 글(정규화 전이어도 됨) → {사실 id: 처음 나오는 쪽}."""
    import source_verify as sv
    norm = [sv.normalize(p or "") for p in pages]
    out = {}
    for f in FACTS:
        rx, no = re.compile(f.pattern), re.compile(f.unless) if f.unless else None
        page = next((i + 1 for i, t in enumerate(norm)
                     if any(not (no and no.search(t[m.end():m.end() + TAIL])) for m in rx.finditer(t))), None)
        if page:
            out[f.id] = page
    return out


def for_layer(found: Dict[str, int], layer: str, inputs: Iterable[str]) -> List[Fact]:
    inputs = set(inputs)
    return [f for f in FACTS if f.id in found and (not f.layer_name or f.layer_name in layer)
            and (not f.needs_inputs or f.needs_inputs & inputs)]


def check_text(f: Fact, page: Optional[int]) -> str:
    return f"{'p.' + str(page) + ' ' if page else ''}{f.check}"


def apply(result, checks: List, found: Dict[str, int], layer: str, inputs: Iterable[str], answers: Optional[Dict]):
    """'예'(True)·'모름'(None·답 없음)인 사실이 있으면 엔진의 '지원 가능'(또는 이미 확인할 곳이 있는 보류)을 '확인 필요'로 — 사실마다
    쪽·이유를 확인할 곳에 더한다. '아니오'(False)는 영향 없음. 지원 불가·정보 부족은 그대로(좁히는 사실이라 결론이 바뀌지 않음)."""
    from grading import Check
    answers = answers or {}
    pending = [f for f in for_layer(found, layer, inputs) if answers.get(f.id) is not False]
    if not pending or not (result.verdict == "ELIGIBLE" or (result.verdict == "MANUAL_REVIEW" and checks)):
        return result, list(checks)
    extra = [Check("fact", found[f.id], check_text(f, found[f.id])) for f in pending]
    return dataclasses.replace(result, verdict="MANUAL_REVIEW"), list(checks) + extra


def apply_match(match, found: Dict[str, int], answers: Optional[Dict]):
    """매처 결과(matcher.Match) 하나에 apply — (Match, 확인할 곳). 흥신소(/match·/find)가 처음 입력에서 받아 둔 답(MasterProfile.facts)으로."""
    r, checks = apply(match.result, [], found, match.layer, match.notice.layers[match.layer].inputs, answers)
    return (match if r is match.result else dataclasses.replace(match, result=r)), checks


def parse_answers(raw: Optional[Dict]) -> Dict[str, Optional[bool]]:
    """요청의 facts → {id: True/False/None}. 모르는 id·True/False/None 밖의 값은 거부(ValueError)."""
    out = {}
    for k, v in (raw or {}).items():
        if k not in BY_ID:
            raise ValueError(f"알 수 없는 확인 사실: {k}")
        if v is not None and not isinstance(v, bool):
            raise ValueError(f"확인 사실 {k}의 값은 true/false/null이어야 합니다")
        out[k] = v
    return out


_REGISTERED: Dict[str, Dict[str, int]] = {}


def for_registered(nid: str) -> Dict[str, int]:
    """등록 공고 — 원문 PDF(sample_lh·sample_sh, 이미지에 포함)에서 찾는다. 원문을 읽지 못하면 빈 dict(묻지 않음)."""
    if nid not in _REGISTERED:
        import source_verify as sv
        try:
            _REGISTERED[nid] = find(sv.pdf_pages(nid))
        except (FileNotFoundError, ValueError, KeyError):
            _REGISTERED[nid] = {}
    return _REGISTERED[nid]
