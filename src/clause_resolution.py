# -*- coding: utf-8 -*-
"""clause_resolution.py — R-③ 공고 단위 해소(2026-11-15 사용자 승인: 최종안 + 보완 A·B·C, docs/13 2-4).

조항 장부의 미분류 문장(규칙에 없는 조건일 수 있는 문장) 하나가 걸리면 그 계층의 '지원 가능'이 모두 보류가 된다(grading).
그 문장을 한 번 판정해 두면 **그 공고를 보는 모든 사용자**의 보류가 풀린다 — 사용자 수만큼이 아니라 문장 수만큼만 일한다.

    rows = store.resolutions_for(sha256, template)
    d2 = apply(d, sha256, rows)            # 판정에 쓸 초안 — '조건 아님'으로 해소된 문장을 미분류에서 빼고 d2.resolved에 남김

원칙(먼저 반영하고 뒤에서 확인한다 — 기다리지 않으면서 위험을 관리)
- 판정 하나로 바로 반영한다. '참고' 문장(자격 영역 밖·제한 표현 없음)은 확정(active), '필수' 문장(자격 영역 안이거나 제한 표현)은
  잠정(provisional) — 화면에 '운영 검토로 조건 아님 판단(교차 확인 중)'. 다른 판정자가 뒤에서 교차 확인해 '새 조건'이면 자동 취소.
- 같은 사업(판정 틀)에서 해소된 같은 문장(정규화 기준)은 새 공고에도 바로 적용한다(문장 사전). 기록을 읽을 때 계산하므로 원래 기록을
  취소하면 사전 적용도 함께 풀린다.
- '새 조건' 판정이 하나라도 있는 문장은 빼지 않는다(애매하면 보류 유지). 판정자 단위로 되돌릴 수 있다(revoke_judge).
- 문장 단위 LLM 판정(sentence_check)·위치 자동 해소(auto_position)는 묶음 C 시험을 통과하기 전까지 '초안'(proposed)으로만 받고
  판정에 쓰지 않는다. 정식 등록(registered)·운영자(operator — 사람)·두 판정 일치(r2_agree)는 바로 쓴다.
- Claude 세션 판정(session — 피드백 세션 권고 11-15)은 판정 지침·세션을 묶음 E로 시험하기 전(SESSION_TESTED False)에는: 참고 문장은
  바로 확정, 필수 문장은 초안 — 다른 판정자가 같은 판단을 내리면 그때 둘 다 확정('새 조건'이면 취소). 시험 통과 뒤에는 운영자와 같다.
- 잠정 기록은 PROVISIONAL_DUE_DAYS(7일) 안에 교차 확인이 없으면 대기열 맨 앞, PROVISIONAL_TTL_DAYS(14일)가 지나면 반영하지 않는다(보류로
  돌아감) — 교차 확인이 밀려 '먼저 반영'이 사실상 확정이 되지 않게.
- 문장 사전은 확정 기록만 옮기고, 지시어('위'·'아래'·'다음'·'해당'·'상기'·'이/본 공고')가 든 문장은 옮기지 않는다(가리키는 내용이 공고마다 다름).
  세션 판정(session)은 **서로 다른 판정자 둘 이상이 '조건 아님'으로 본(두 판정자 규칙) 공고가 SESSION_DICT_MIN_NOTICES건 이상**일 때만 옮긴다(12-04 빈틈 ① —
  참고 문장은 판정자 하나로도 그 공고에서 확정되지만, 그것이 같은 사업 다른 공고로 퍼지지 않게). 대상 공고에서 필수인 문장은 원래 공고에서도
  필수로 판정된 기록만 옮긴다(참고로 본 판정을 필수 자리에 쓰지 않음).
- 판정자 단위 되돌리기(revoke_judge, 12-04 빈틈 ② — 운영 중 판정 모델 교체 절차): 그 판정자의 동의로 확정된 다른 세션 판정자의 필수 문장
  기록을 처음 상태로 되돌리고 → 그 판정자 기록 취소 → 판정 완료 표시를 지운다(한 트랜잭션 — 실패하면 아무것도 바뀌지 않음).
- 해소 기록은 그 사업의 '독립 검증 완료' 근거가 아니다(src/verification.py와 무관). 멈춘 사업은 해소와 관계없이 판정하지 않는다(api _paused).
- 개인정보 없음 — 공고 원문 문장과 판정자 이름만.
"""
import hashlib
import re
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

_TOOLS = str(Path(__file__).resolve().parent.parent / "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import source_verify as sv  # noqa: E402

NOT_CONDITION, NEW_CONDITION = "not_condition", "new_condition"
REQUIRED, REFERENCE = "required", "reference"
PROPOSED, PROVISIONAL, ACTIVE, REVOKED = "proposed", "provisional", "active", "revoked"
DISPUTED = "disputed"            # 읽을 때만 생기는 표시(Resolved.status) — 두 판정자가 갈림·한쪽만 찾음. 저장하지 않는다
APPLIED = (PROVISIONAL, ACTIVE)
SOURCES = ("registered", "operator", "session", "r2_agree", "sentence_check", "auto_position")
from ledger_units import UNITS_VERSION  # noqa: E402 — 장부 문장 자르기 판: 지금 판의 기록만 읽는다(store.resolutions_for)
NORMALIZE_VERSION = 1            # sv.normalize를 바꾸면 올린다 — 문장 id가 달라져 기록을 다시 계산해야 함

# 묶음 C 시험(숨긴 새 조건을 '조건 아님'으로 보낸 경우 0)을 통과한 출처만 켠다 — 통과 전에는 초안으로만 받는다
GATED = {"sentence_check": False, "auto_position": False}
SESSION_TESTED = False           # Claude 세션 판정이 묶음 E(판정 지침·세션 독립 시험)를 통과했는가 — 통과 전에는 필수 문장에 교차 확인이 먼저
PROVISIONAL_DUE_DAYS, PROVISIONAL_TTL_DAYS = 7, 14
# 문장 판정 운영 1단계(2026-11-30 사용자 결정 (4)): 두 세션 판정자(A = ProjectCCJ_work, B = 파싱 세션)가 같은 공고를 따로 판정하고
# '판정 완료'(store.mark_judged)를 남긴다. 둘 다 완료한 공고에서만 읽을 때 계산한다 — 둘 다 '조건 아님' → 반영, 둘 다 '새 조건' → 보류,
# 갈림 → 보류하지 않고 '직접 확인 필요' 주석, 완료한 판정자의 판정이 빠진 문장 → 보류. 사람(operator)·정식 등록 기록이 늘 먼저.
DUAL_JUDGES = 2
# 세션 판정자의 '조건 아님'을 같은 사업 다른 공고로 옮기는(문장 사전) 조건 — 판정자 둘 이상이 확정한 공고 수(12-04 빈틈 ①, 피드백 세션 제안 '공고 2건 이상').
# 한 공고에서 두 판정자가 함께 틀린 것이 사업 전체로 퍼지지 않게. 사람·정식 등록 기록은 1건으로 옮긴다(지금과 같음).
SESSION_DICT_MIN_NOTICES = 2
# 공고 전체 훑기의 추가 발견(장부가 미분류로 고르지 않은 줄의 세션 '새 조건' 기록) — 둘 다 찾음 → 그 줄을 미분류에 더해 보류,
# 한쪽만 → 주석. 켜기 전 실제 공고 측정·사용자 결정 대기(피드백 세션 11-30) — 꺼져 있으면 기록만 받고 판정에 쓰지 않는다.
FULL_SCAN = False
# 지시어 — 앞이 한글 글자가 아니고(낱말 시작) 뒤가 조사·띄어쓰기·요건류인 것만('위반'·'단위'·'위치'·'해당없음' 같은 낱말은 아님)
DEICTIC = re.compile(r"(?<![가-힣])(?:위|아래|다음|상기|해당|이\s*공고|본\s*공고)(?=\s|의|에|와|과|를|을|은|는|요건|조건|사항|표|기준|하는|하지|되는|자|각|공고|문|$)")

# 두 판정자 모두 '새 조건·계산 바꿈'으로 본 문장(산정 방법 — 2026-12-13 사용자 승인 A안): 보류하지 않고 '산정 기준 확인'으로 보인다.
# '지원 가능'은 막지 않고, 산정에 걸리는 조건(소득·자산·자동차·가구원수)으로 지원 불가이면 확인 필요(grading.compute_checks).
# 측정(api-judge 12-07~11, 공고 16건): 보류 계층 9/31 중 8이 이것뿐 — 모두 같은 사업 등록 공고에도 있는 표준 산정 문장이었다.
COMPUTE = "compute"
LABEL = {ACTIVE: "운영 검토로 조건 아님 확인", PROVISIONAL: "운영 검토로 조건 아님 판단(교차 확인 중)",
         COMPUTE: "산정 기준 확인 — 이 공고의 소득·자산·가구원수 산정 방법을 정한 문장입니다. 이 방법대로 계산한 값을 넣었는지 공고문 이 쪽에서 확인하세요",
         DISPUTED: "직접 확인 필요 — 운영 검토에서 판단이 갈린 문장입니다. 공고문 이 쪽에서 직접 확인하세요"}
VIA_NOTE = {"dictionary": " — 같은 사업의 다른 공고에서 판정한 같은 문장",
            "finding": " (규칙이 고르지 않았지만 검토자 한 명이 조건으로 본 문장)",
            "common": " — 전국 공통 산정 규정(입력 안내 '자세히'에 반영)",
            "fact": " — 판정 전 추가 확인 질문으로 묻는 문장",
            "program": " — 이 사업 공고에 되풀이되는 표준 문구(판정 틀·입력 안내가 다룸)"}
DIRECTIONS = ("narrow", "widen", "compute")
DIRECTION_WORDS = {"좁힘": "narrow", "넓힘": "widen", "계산 바꿈": "compute", "계산바꿈": "compute",
                   "narrow": "narrow", "widen": "widen", "compute": "compute"}


def joint(new_rows) -> Tuple[str, str]:
    """두(이상) 판정자가 모두 '새 조건'으로 본 문장의 (방향, 연결 사실) — 방향은 모두 '넓힘'이면 넓힘, 모두 '계산 바꿈'이면 계산 바꿈
    (12-13 A안), 섞이거나 좁힘·모름이 하나라도 있으면 좁힘(보수적). 연결 사실은 모두 같은 사실을 연결했을 때만(갈리거나 한쪽만 연결하면 없음). 사용자 결정 12-03."""
    rows = list(new_rows)
    same = {r.direction for r in rows}
    direction = "widen" if rows and same == {"widen"} else "compute" if rows and same == {"compute"} else "narrow"
    facts = {r.fact for r in rows}
    return direction, (facts.pop() if len(facts) == 1 and "" not in facts else "")


def sentence_key(text: str) -> str:
    """정규화 문장의 지문(문장 사전 — 같은 사업의 다른 공고에서 같은 문장을 찾는다)."""
    return hashlib.sha1(sv.normalize(text).encode("utf-8")).hexdigest()[:12]


def sentence_id(sha256: str, page: int, text: str) -> str:
    """미분류 문장 id(파싱 세션 tools/sentence_check.sentence_id와 같은 정의 — 시험이 확인)."""
    return f"{sha256[:16]}:{page}:{sentence_key(text)}"


@dataclass(frozen=True)
class Resolution:
    sha256: str
    sentence_id: str
    page: int
    sentence: str
    verdict: str                 # not_condition / new_condition
    tier: str                    # required / reference
    source: str                  # SOURCES
    judge: str                   # 판정자(세션·운영자·모델 이름)
    reason: str = ""
    status: str = ACTIVE         # proposed / provisional / active / revoked
    template: str = ""
    normalize_version: int = NORMALIZE_VERSION
    units_version: int = UNITS_VERSION
    # 사용자 결정 12-03(방향 반영): '새 조건'의 방향(narrow 좁힘 / widen 넓힘 / compute 계산 바꿈, 빈칸 = 모름 → 좁힘으로 침)과
    # 연결 확인 사실(src/extra_facts id — 그 질문이 이 문장을 대신함, 빈칸 = 없음)
    direction: str = ""
    fact: str = ""
    id: Optional[int] = None
    created_at: Optional[str] = None


def eligibility_area(doc: Dict) -> List[Tuple[int, int]]:
    """자격 영역 — 계층마다 조건 근거가 있는 쪽 범위(grading.layer_pages와 같은 계산, 파싱 세션 clause_ledger.eligibility_area와 같은 뜻)."""
    import grading
    return list(grading.layer_pages(doc).values()) if doc else []


def tier(doc: Optional[Dict], page: int, text: str) -> str:
    """필수: 자격 영역 안이거나 제한·기준값 표현(sentence_check.guard 'c')이 있음 / 참고: 그 밖(안내·절차 문장)."""
    if any(a <= page <= b for a, b in eligibility_area(doc or {})):
        return REQUIRED
    import sentence_check as SC
    return REQUIRED if SC.guard(text, "c") else REFERENCE


def initial_status(source: str, verdict: str, tier_: str) -> str:
    """새 판정의 상태 — 시험 전 출처는 초안, '새 조건'은 확정(보류를 유지할 뿐이라 위험 없음), 참고는 확정, 필수는 잠정."""
    if source not in SOURCES:
        raise ValueError(f"모르는 출처: {source}")
    if GATED.get(source) is False:
        return PROPOSED
    if verdict == NEW_CONDITION or tier_ == REFERENCE:
        return ACTIVE
    if source == "session" and not SESSION_TESTED:
        return PROPOSED              # 시험 전 세션의 필수 문장 판정 — 다른 판정자가 같은 판단을 내려야 반영(record)
    return PROVISIONAL


def _age(r: "Resolution", now: datetime) -> Optional[timedelta]:
    if not r.created_at:
        return None
    t = datetime.fromisoformat(r.created_at)
    return now - (t if t.tzinfo else t.replace(tzinfo=timezone.utc))


def expired(r: "Resolution", now: Optional[datetime] = None) -> bool:
    """잠정 기록이 교차 확인 없이 PROVISIONAL_TTL_DAYS를 넘겼는가 — 그러면 반영하지 않는다."""
    if r.status != PROVISIONAL:
        return False
    age = _age(r, now or datetime.now(timezone.utc))
    return age is not None and age > timedelta(days=PROVISIONAL_TTL_DAYS)


def due(rows: Iterable["Resolution"], now: Optional[datetime] = None) -> List["Resolution"]:
    """교차 확인이 급한 잠정 기록 — PROVISIONAL_DUE_DAYS를 넘긴 것(만료된 것 포함), 오래된 것부터."""
    now = now or datetime.now(timezone.utc)
    out = [r for r in rows if r.status == PROVISIONAL and (_age(r, now) or timedelta(0)) >= timedelta(days=PROVISIONAL_DUE_DAYS)]
    return sorted(out, key=lambda r: r.created_at or "")


def make(d, sha256: str, page: int, sentence: str, verdict: str, source: str, judge: str, reason: str = "",
         direction: str = "", fact: str = "") -> Resolution:
    """초안의 미분류 문장 하나에 대한 새 판정 기록(상태는 initial_status). direction·fact는 '새 조건'일 때만 남긴다."""
    if verdict not in (NOT_CONDITION, NEW_CONDITION):
        raise ValueError(f"판정은 not_condition / new_condition: {verdict}")
    if direction and direction not in DIRECTIONS:
        raise ValueError(f"방향은 {DIRECTIONS} 중 하나: {direction}")
    if fact:
        import extra_facts
        if fact not in extra_facts.BY_ID:
            raise ValueError(f"알 수 없는 확인 사실: {fact}")
    if verdict != NEW_CONDITION:
        direction, fact = "", ""
    t = tier(getattr(d, "doc", None), page, sentence)
    return Resolution(sha256, sentence_id(sha256, page, sentence), page, sentence, verdict, t, source, judge, reason,
                      initial_status(source, verdict, t), getattr(d, "template", "") or "", direction=direction, fact=fact)


@dataclass(frozen=True)
class Resolved:
    page: int
    sentence: str
    status: str                  # active / provisional / disputed(직접 확인 필요 — 보류하지 않고 주석)
    via: str                     # direct(이 공고의 기록) / dictionary(같은 사업 다른 공고의 같은 문장) / dual(두 판정자) / finding(추가 발견)

    @property
    def label(self) -> str:
        return LABEL[self.status] + VIA_NOTE.get(self.via, "")


def _votes(rows: Iterable[Resolution], sha256: str, done: frozenset) -> Dict[str, Dict[str, Resolution]]:
    """판정 완료한 세션 판정자들의 이 공고 기록 — {문장 id: {판정자: 마지막 기록}}."""
    out: Dict[str, Dict[str, Resolution]] = {}
    for r in sorted(rows, key=lambda r: r.id or 0):
        if r.sha256 == sha256 and r.source == "session" and r.judge in done and r.status != REVOKED:
            out.setdefault(r.sentence_id, {})[r.judge] = r
    return out


def _dictionary(rows: Iterable[Resolution], sha256: str, template: str, tiers=(REQUIRED, REFERENCE),
                rounds: Optional[Dict[str, Iterable[str]]] = None) -> Dict[str, Resolution]:
    """문장 사전 — 같은 판정 틀 다른 공고의 '조건 아님'(지시어 문장 제외) {문장 지문: 기록}. 사람·정식 등록 등 세션 밖 출처는 확정 기록 하나로,
    세션 판정은 서로 다른 판정자 DUAL_JUDGES명 이상이 '조건 아님'으로 본(두 판정자 규칙 — 상태 무관, 취소 제외) 공고가
    SESSION_DICT_MIN_NOTICES건 이상일 때만(12-04 빈틈 ①). 그 문장에 '새 조건'이 하나라도 있으면 apply가 먼저 막는다(blocked_keys).
    tiers = 원래 공고에서 그 문장의 등급 — 대상 공고에서 필수인 문장은 (REQUIRED,)로 만든 사전만 쓴다.
    rounds = {공고: 판정 완료한 판정자} — 세션 판정은 그 공고를 '판정 완료'한 판정자의 기록만 센다(중간에 끊긴 실행의 일부 기록 제외,
    피드백 세션 12-05 검토). 없으면(None) 세션 판정은 옮기지 않는다."""
    if not template:
        return {}
    out: Dict[str, Resolution] = {}
    agreed: Dict[str, Dict[str, Dict[str, Resolution]]] = {}     # {지문: {공고: {판정자: 기록}}}
    for r in rows:
        if not (r.verdict == NOT_CONDITION and r.status != REVOKED and r.sha256 != sha256 and r.template == template
                and r.tier in tiers and not DEICTIC.search(r.sentence)):
            continue
        key = sentence_key(r.sentence)
        if r.source == "session":
            if r.judge in ((rounds or {}).get(r.sha256) or ()):
                agreed.setdefault(key, {}).setdefault(r.sha256, {}).setdefault(r.judge, r)
        elif r.status == ACTIVE:
            out[key] = r
    for key, notices in agreed.items():
        both = [judges for judges in notices.values() if len(judges) >= DUAL_JUDGES]
        if key not in out and len(both) >= SESSION_DICT_MIN_NOTICES:
            out[key] = replace(next(iter(both[0].values())), status=ACTIVE)   # 두 판정자 일치 = 확정으로 표시
    return out


def apply(d, sha256: str, rows: Iterable[Resolution], now: Optional[datetime] = None, done: Iterable[str] = (),
          rounds: Optional[Dict[str, Iterable[str]]] = None):
    """해소 기록을 초안에 반영한 복사본 — '조건 아님'(확정·잠정) 문장을 미분류에서 빼고 d.resolved에 남긴다. 기록이 없으면 그대로.
    만료된 잠정 기록은 반영하지 않는다. done = 이 공고를 '판정 완료'한 판정자(store.judged_by) — 세션 판정자 둘 이상이 완료했으면
    두 판정자 규칙(DUAL_JUDGES)으로 계산하고, 갈린 문장은 미분류에서 빼되 d.resolved에 '직접 확인 필요'(DISPUTED)로 남긴다."""
    import common_phrases as CP
    import program_phrases as PP
    rows = list(rows)
    if not rows and not CP.ENABLED and not PP.ENABLED:
        return d
    done = frozenset(done)
    votes = _votes(rows, sha256, done) if len(done) >= DUAL_JUDGES else {}
    live = [r for r in rows if r.status in APPLIED and not expired(r, now)]
    template = getattr(d, "template", "") or ""
    human = [r for r in live if r.source != "session"]
    human_new = {r.sentence_id for r in human if r.verdict == NEW_CONDITION}
    # 사람·정식 등록의 '새 조건'은 같은 사업의 다른 공고에서도 같은 문장(sentence_key)이면 두 판정자 규칙보다 먼저 보류(피드백 세션 12-02 검토 1)
    human_new_keys = {sentence_key(r.sentence) for r in human if r.verdict == NEW_CONDITION and r.template == template}
    human_not = {r.sentence_id: r for r in human if r.verdict == NOT_CONDITION and r.sha256 == sha256}
    blocked_ids = {r.sentence_id for r in live if r.verdict == NEW_CONDITION}
    blocked_keys = {sentence_key(r.sentence) for r in live if r.verdict == NEW_CONDITION and r.template == template}
    direct = {r.sentence_id: r for r in live if r.verdict == NOT_CONDITION and r.sha256 == sha256}
    usable = [r for r in rows if r.status != REVOKED and not expired(r, now)]
    by_key = _dictionary(usable, sha256, template, rounds=rounds)
    by_key_required = _dictionary(usable, sha256, template, tiers=(REQUIRED,), rounds=rounds)
    keep, resolved, widening, linked, fact_lines = [], [], [], {}, []
    pending = list(getattr(d, "unclassified", None) or [])
    pending_ids = {sentence_id(sha256, p, t) for p, t in pending}
    for page, text in pending:
        sid, key = sentence_id(sha256, page, text), sentence_key(text)
        v = votes.get(sid)
        if sid in human_new or key in human_new_keys:
            keep.append((page, text))                                   # 사람·정식 등록의 '새 조건'은 늘 보류
        elif sid in human_not:
            resolved.append(Resolved(page, text, human_not[sid].status, "direct"))
        elif CP.ENABLED and CP.match(text):                             # 전국 공통 문구 사전(B-4) — 판정자 목록에서 자동 제외
            resolved.append(Resolved(page, text, ACTIVE, "common"))
        elif PP.ENABLED and PP.match(template, text):                   # 사업별 표준 문구 사전(12-03 ②) — 처리 표시대로
            if PP.match(template, text)["handling"] == "widen":
                widening.append((page, text))
            else:
                resolved.append(Resolved(page, text, ACTIVE, "program"))
        elif v:                                                         # 두 판정자 규칙(완료한 판정자의 판정이 하나라도 있음)
            verdicts = {r.verdict for r in v.values()}
            if len(v) < len(done):
                keep.append((page, text))                               # 완료한 판정자의 판정이 빠짐 — 판정 안 한 것으로(보류)
            elif verdicts == {NOT_CONDITION}:
                resolved.append(Resolved(page, text, ACTIVE, "dual"))
            elif verdicts == {NEW_CONDITION}:
                _place(page, text, v.values(), keep, widening, linked, fact_lines, resolved)
            else:
                resolved.append(Resolved(page, text, DISPUTED, "dual"))
        elif sid in blocked_ids or key in blocked_keys:
            keep.append((page, text))
        elif sid in direct:
            resolved.append(Resolved(page, text, direct[sid].status, "direct"))
        elif key in by_key and not DEICTIC.search(text) and (key in by_key_required or tier(d.doc, page, text) != REQUIRED):
            # 이 공고에서 필수 문장이면 다른 공고에서도 필수로 판정된 기록만 옮긴다(12-04 빈틈 ① — 참고로 본 판정을 필수 자리에 쓰지 않음)
            resolved.append(Resolved(page, text, by_key[key].status, "dictionary"))
        else:
            keep.append((page, text))
    if FULL_SCAN and votes:                                             # 공고 전체 훑기의 추가 발견
        for sid, v in votes.items():
            new = [r for r in v.values() if r.verdict == NEW_CONDITION]
            if sid in pending_ids or sid in human_not or not new:
                continue                                                # 미분류 문장(위에서 처리)·사람 확인·아무도 조건으로 안 봄
            r = new[0]
            if CP.ENABLED and _common_finding(r.sentence, new) and not (sid in human_new or sentence_key(r.sentence) in human_new_keys):
                continue                                                # 전국 공통 문구 사전과 거의 같은 줄 — 세지 않음(B-4)
            program = PP.ENABLED and _program_finding(template, r.sentence, new)
            if program and not (sid in human_new or sentence_key(r.sentence) in human_new_keys):
                if program == "widen":
                    widening.append((r.page, r.sentence))               # 사업별 표준 문구 — 넓힘 전용
                continue                                                # 사업별 표준 문구 — 판정 틀·입력 안내가 다룸(세지 않음)
            if sid in human_new or sentence_key(r.sentence) in human_new_keys:
                keep.append((r.page, r.sentence))                       # 사람·정식 등록의 '새 조건'
            elif len(new) == len(v) == len(done):
                _place(r.page, r.sentence, new, keep, widening, linked, fact_lines, resolved)   # 두 판정자 모두 찾음 — 방향·연결 사실대로
            else:
                resolved.append(Resolved(r.page, r.sentence, DISPUTED, "finding"))  # 한 명만 찾음·'새 조건'과 '조건 아님'으로 갈림(검토 2)
    if not resolved and not widening and not linked and not fact_lines and len(keep) == len(pending):
        return d
    facts = dict(getattr(d, "facts", None) or {})
    for f, page in linked.items():
        facts.setdefault(f, page)                     # 원문 정규식이 못 건 질문은 판정자가 연결한 문장의 쪽으로 건다(J F2)
    return replace(d, unclassified=keep, resolved=list(getattr(d, "resolved", []) or []) + resolved,
                   widening=list(getattr(d, "widening", []) or []) + widening, facts=facts,
                   fact_lines=list(getattr(d, "fact_lines", []) or []) + fact_lines)


def _place(page: int, text: str, new_rows, keep, widening, linked, fact_lines, resolved):
    """두 판정자가 모두 '새 조건'으로 본 문장 — 연결 사실이 같으면 그 질문이 대신(보류하지 않음), 모두 넓힘이면 '지원 가능'은 막지 않고
    지원 불가·정보 부족에만 확인 필요(widening), 모두 계산 바꿈이면 '산정 기준 확인'(COMPUTE — 지원 가능은 막지 않음, 12-13 A안),
    그 밖(좁힘·모름·갈림)은 지금처럼 보류(사용자 결정 12-03)."""
    direction, fact = joint(new_rows)
    if fact:
        # 질문은 extra_facts.for_layer가 거르는 계층에만 걸린다(특례 = 신혼부부) — 문장은 미분류에 두고, 질문이 걸리는 계층에서만
        # 빼게 연결을 남긴다(grading.layer_clauses, 피드백 세션 12-03 K 검토: 다른 계층에서 보류도 질문도 없이 넘어가던 구멍)
        linked.setdefault(fact, page)
        keep.append((page, text))
        fact_lines.append((page, text, fact))
    elif direction == "widen":
        widening.append((page, text))
    elif direction == "compute":
        resolved.append(Resolved(page, text, COMPUTE, "dual"))
    else:
        keep.append((page, text))


def record(store, d, sha256: str, page: int, sentence: str, verdict: str, source: str, judge: str, reason: str = "",
           direction: str = "", fact: str = ""):
    """판정 하나를 기록한다. 같은 문장에 다른 판정자의 잠정 기록(또는 시험 전 세션의 필수 문장 초안)이 있으면 교차 확인 —
    '조건 아님'이면 둘 다 확정, '새 조건'이면 그 기록을 취소한다(새 조건 기록이 남아 보류 유지). → 새 기록.
    시험 전 출처(LLM·위치 자동)의 초안은 교차 확인 대상이 아니고, 그 출처의 판정으로 교차 확인하지도 않는다."""
    r = make(d, sha256, page, sentence, verdict, source, judge, reason, direction, fact)
    if GATED.get(source) is not False:
        for old in store.resolutions_for(sha256, r.template):
            pending = old.status == PROVISIONAL or (old.status == PROPOSED and old.source == "session")
            if old.sentence_id != r.sentence_id or not pending or old.judge == judge or old.verdict != NOT_CONDITION:
                continue
            if verdict == NEW_CONDITION and source == "session" and old.source == "session":
                continue                                   # 세션끼리 갈림 — 취소하지 않고 읽을 때 계산(두 판정자 규칙, 완료 전엔 보류)
            store.set_resolution_status(old.id, ACTIVE if verdict == NOT_CONDITION else REVOKED)
            if verdict == NOT_CONDITION:
                r = replace(r, status=ACTIVE)          # 두 판정자가 같은 판단 — 확정
    rid = store.save_resolution(r)
    return replace(r, id=rid)


def revoke_judge(store, judge: str) -> Dict[str, int]:
    """판정자 단위 되돌리기(12-04 빈틈 ② — 운영 중 판정 모델 교체 절차). {demoted, revoked, rounds}.
    ① 이 판정자의 '조건 아님'에 동의해 확정된 다른 세션 판정자의 필수 문장 기록을 처음 상태(initial_status)로 — 남은 판정자 중 둘 이상이 같은
       판단이면 그대로 ② 이 판정자 기록 취소 ③ 이 판정자의 판정 완료 표시 지움(남은 판정자만으로 '완료'를 세고, 새 판정자가 들어오면 그와 두
       판정자 규칙). ①~③은 한 트랜잭션(store.revoke_judge_cascade) — 저장소가 실패하면 아무것도 바뀌지 않고 RuntimeError(일부만 바뀌어
       판정자 하나로 필수 문장이 풀리는 중간 상태가 없게, 피드백 세션 12-05 검토). 짝 기록 상태가 허용 값이 아니면(프로그램 실수)
       트랜잭션을 열기 전에 store.StoreMisuse — 역시 아무것도 바뀌지 않는다(12-06 assert 정리)."""
    partners = store.judge_partners(judge)
    if partners is None:
        raise RuntimeError(f"저장소에서 짝 기록을 읽지 못해 되돌리기를 멈췄습니다 — 아무것도 바꾸지 않았습니다({judge})")
    groups: Dict[Tuple[str, str], List[Resolution]] = {}
    for o in partners:
        groups.setdefault((o.sha256, o.sentence_id), []).append(o)
    demote = []
    for others in groups.values():
        if len({o.judge for o in others}) >= DUAL_JUDGES:
            continue                                         # 남은 판정자 둘 이상이 같은 판단 — 확정 유지
        for o in others:
            back = initial_status(o.source, o.verdict, o.tier)
            if o.status == ACTIVE and back != ACTIVE:
                demote.append((o.id, back))
    n = store.revoke_judge_cascade(judge, demote)
    if n is None:
        raise RuntimeError(f"되돌리기가 저장소에서 실패했습니다 — 한 트랜잭션이라 아무것도 바뀌지 않았습니다({judge})")
    return n


# ------------------------------------------------------------------ 공고 전체 훑기의 추가 발견(운영 1단계 — 피드백 세션 11-30 경계 권고)
# 판정자가 옮겨 적은 줄은 줄이거나 띄어쓰기가 달라 해시가 다를 수 있다 — 쪽 원문(정규화)에 붙여 원문 구간으로 바꾸고, 같은 쪽의 기존 구간
# (미분류 문장·다른 판정자의 발견)과 겹치거나 포함 관계면 그 기존 문장(같은 문장 id)으로 기록한다. 겹치는 기존 문장이 여럿이면 모두.
LINE_BOUND = re.compile(r"[•■□○◦▶●※]|(?<=[다음함임됨요])\.")
MAX_LINE = 600                   # 줄 경계로 넓힌 구간이 이보다 길면(표·경계 없는 글) 보고된 글 그대로
MIN_FINDING = 8                  # 이보다 짧은 줄은 어디에 붙는지 모호해 받지 않는다


def locate(page_text: str, sentence: str) -> Optional[Tuple[int, int]]:
    """정규화 쪽 글에서 문장 구간 — 통째로, 안 되면 앞 40자로."""
    want = sv.normalize(sentence)
    pos = page_text.find(want)
    if pos >= 0:
        return pos, pos + len(want)
    pos = page_text.find(want[:40]) if len(want) >= 40 else -1
    return (pos, pos + len(want)) if pos >= 0 else None


def anchor(page_text: str, reported: str) -> Optional[Tuple[int, int]]:
    """보고된 줄 → 쪽 원문 구간(앞뒤 줄 경계까지 넓힘). 원문에 없으면 None(기록 거부 — 판정자에게 다시 요청)."""
    want = sv.normalize(reported)
    if len(want) < MIN_FINDING:
        return None
    pos = page_text.find(want)
    if pos < 0:
        return None
    end = pos + len(want)
    left = max((m.end() for m in LINE_BOUND.finditer(page_text, 0, pos) if m.group() == "."), default=0)
    left = max([left] + [m.start() for m in LINE_BOUND.finditer(page_text, left, pos + 1) if m.group() != "."])
    nxt = LINE_BOUND.search(page_text, end)
    right = len(page_text) if nxt is None else (nxt.end() if nxt.group() == "." else nxt.start())
    right = max(right, end)
    return (left, right) if right - left <= MAX_LINE else (pos, end)


def _overlap(a: Tuple[int, int], b: Tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def record_finding(store, d, sha256: str, pages: Sequence[str], page: int, reported: str, judge: str, reason: str = "",
                   direction: str = "", fact: str = ""):
    """공고 전체 훑기의 추가 발견 하나 — 세션 '새 조건' 기록(들). 원문에서 못 찾으면 ValueError."""
    if not 1 <= page <= len(pages or []):
        raise ValueError(f"쪽 번호가 PDF 범위 밖입니다: p.{page}")
    text = pages[page - 1]
    span = anchor(text, reported)
    if span is None:
        raise ValueError(f"p.{page} 원문에서 그 줄을 찾지 못했습니다(옮겨 적은 글이 원문과 다름): {reported[:60]}")
    existing = [u for p, u in getattr(d, "unclassified", []) or [] if p == page]
    existing += [r.sentence for r in store.resolutions_for(sha256, getattr(d, "template", "") or "")
                 if r.sha256 == sha256 and r.page == page and r.source == "session" and r.judge != judge
                 and r.verdict == NEW_CONDITION and r.status != REVOKED]
    targets = {}
    for u in existing:
        at = locate(text, u)
        if at and _overlap(at, span):
            targets.setdefault(sentence_id(sha256, page, u), u)
    if not targets:
        targets = {"": text[span[0]:span[1]]}
    # 판정자가 옮겨 적은 원래 줄을 사유 끝에 남긴다 — 넓힌 구간에 이웃 문장이 붙어도 공통 문구 사전이 원래 줄로 판단하게(피드백 세션 12-03)
    note = f"{reason} {REPORTED}{reported}".strip()
    return [record(store, d, sha256, page, u, NEW_CONDITION, "session", judge, note, direction, fact) for u in targets.values()]


REPORTED = "[보고] "


def reported_of(r) -> str:
    """추가 발견 기록에서 판정자가 옮겨 적은 원래 줄(없으면 빈 글)."""
    return (r.reason or "").split(REPORTED, 1)[1] if REPORTED in (r.reason or "") else ""


def _program_finding(template: str, sentence: str, rows) -> str:
    """사업별 표준 문구 사전과 같은 추가 발견의 처리 — 'widen' / 'out'(세지 않음) / ''(사전 밖). 넓힌 구간 자체, 또는 기록한 판정자들이
    옮겨 적은 원래 줄이 모두 사전 문구일 때. 하나라도 넓힘 문구면 넓힘."""
    import common_phrases as CP
    import program_phrases as PP
    hit = PP.match(template, sentence, part=True)          # 넓힌 구간 — 사전 문구의 일부여도
    pool = PP.entries(template)

    def one(r):
        said = reported_of(r)
        return (PP.match(template, said) or CP.within(sentence, said, pool)) if said else None
    hits = [hit] if hit else [one(r) for r in rows]
    if not hits or not all(hits):
        return ""
    return "widen" if any(h["handling"] == "widen" for h in hits) else "out"


def _common_finding(sentence: str, rows) -> bool:
    """공통 문구 사전과 같은 추가 발견인가 — 넓힌 구간 자체가 사전 문구이거나, 기록한 판정자들이 옮겨 적은 원래 줄이 모두 사전 문구."""
    import common_phrases as CP
    if CP.match(sentence):
        return True
    said = [reported_of(r) for r in rows]
    return bool(said) and all(t and (CP.match(t) or CP.within(sentence, t)) for t in said)


def unjudged(d, sha256: str, rows: Iterable[Resolution], judges: Iterable[str]) -> List[Tuple[int, str]]:
    """빈틈 4(사용자 결정 12-06 (나)) — 공고를 '판정 완료'한 판정자들(judges, DUAL_JUDGES명 이상) 중 하나라도 판정 기록이 없는 지금 미분류 문장.
    분석 판이 바뀌어(장부·추출기) 새로 생긴 문장, 문장 자르기·정규화 판이 바뀌어 id가 달라진 문장(store.resolutions_for는 지금 판 기록만 줌)이
    여기 걸린다 — 완료 표시만 보고 대기에서 빼면 그 문장은 apply에서 영영 보류. 범위는 판정 요청 묶음(resolve_clauses.packet)과 같다:
    사람·정식 등록·문장 사전으로 이미 풀린 문장은 뺀다. '기록 있음'은 apply의 두 판정자 규칙과 같은 기준(_votes — 세션 출처, 취소 제외).
    완료한 판정자가 DUAL_JUDGES 미만이면 [] — 아직 처음 판정 중(묶음은 전부 보냄)."""
    judges = frozenset(judges)
    if len(judges) < DUAL_JUDGES:
        return []
    rows = list(rows)
    base = apply(d, sha256, [r for r in rows if r.source != "session"])
    votes = _votes(rows, sha256, judges)
    return [(p, t) for p, t in (getattr(base, "unclassified", None) or [])
            if len(votes.get(sentence_id(sha256, p, t), {})) < len(judges)]


def pending_rounds(store) -> List[Tuple[Dict, int, Dict]]:
    """판정 대기 공고 — 현재 엔진 판 분석에 미분류 문장이 있는데 판정 완료한 판정자가 DUAL_JUDGES 미만이거나, 완료했어도 판정 기록이 빠진
    문장이 있음(빈틈 4 — unjudged, 그 문장만 보충 판정). [(공고 행, 미분류 수(보충이면 빠진 문장 수), {판정자: 시각})].
    판정자 하나가 끝내 안 돌아도 대기열 문장은 보류로 남아 안전하다 — 운영자 화면에 보여 밀린 것을 알린다(피드백 세션 11-30)."""
    import analysis
    import draft
    version = analysis.analysis_version()
    rounds = store.judge_rounds()
    out = []
    for row in store.analyzed_notices(version=version):
        snap = store.latest_analysis(row["sha256"], version)
        if snap is None:
            continue
        n = len(snap.get("unclassified") or [])
        done = rounds.get(row["sha256"], {})
        if not n:
            continue
        if len(done) < DUAL_JUDGES:
            out.append((row, n, done))
            continue
        d = draft.from_snapshot(snap)
        left = unjudged(d, row["sha256"], store.resolutions_for(row["sha256"], getattr(d, "template", "") or ""), done)
        if left:
            out.append((row, len(left), done))
    return out


# ------------------------------------------------------------------ 대기열(문장 단위, 영향 큰 순서)
@dataclass(frozen=True)
class QueueItem:
    sha256: str
    title: str
    page: int
    sentence: str
    tier: str
    layers: Tuple[str, ...]      # 이 문장이 '지원 가능'을 보류시키는 계층
    open_now: bool               # 접수 중·예정
    sentence_id: str = field(default="")

    @property
    def priority(self) -> Tuple:
        return (len(self.layers), self.open_now, self.tier == REQUIRED)


def queue(entries: Sequence[Tuple[str, str, object, bool]]) -> List[QueueItem]:
    """entries: [(sha256, 제목, 해소 반영한 초안, 접수 중·예정)] → 아직 해소 안 된 미분류 문장(같은 공고·같은 문장은 하나),
    보류시키는 계층 수 × 접수 중·예정 × 필수 먼저 순서."""
    import grading
    out, seen = [], set()
    for sha, title, d, open_now in entries:
        if getattr(d, "notice", None) is None:
            continue
        for page, text in dict.fromkeys(d.unclassified):
            sid = sentence_id(sha, page, text)
            if sid in seen:
                continue
            seen.add(sid)
            layers = tuple(lay for lay in d.notice.layers if (page, text) in grading.layer_clauses(d, lay))
            out.append(QueueItem(sha, title, page, text, tier(d.doc, page, text), layers, bool(open_now), sid))
    return sorted(out, key=lambda q: q.priority, reverse=True)


def import_proposals(items: Iterable[Dict], judge: str, source: str = "sentence_check") -> List[Resolution]:
    """파싱 세션이 넘긴 판정 후보({sha256, sentence_id, page, sentence, tier, draft_verdict, reason, template, context?} —
    sentence_check.candidates 형식, context는 읽지 않음) → 기록. draft_verdict가 None인 후보는 건너뛴다.
    시험 전 출처라 상태는 초안 — 판정에 쓰지 않는다. id가 문장과 맞지 않으면 거부(문장 자르기·정규화가 달라진 것)."""
    out = []
    for it in items:
        sha, page, text = it["sha256"], int(it["page"]), it["sentence"]
        if it.get("sentence_id") and it["sentence_id"] != sentence_id(sha, page, text):
            raise ValueError(f"문장 id가 맞지 않습니다: {it['sentence_id']} (p.{page})")
        if it.get("draft_verdict") is None:
            continue                     # 판정 없는 후보(슬롯 없이 뽑은 문장) — 대기열에 남는다
        verdict = {"조건 아님": NOT_CONDITION, "새 조건": NEW_CONDITION}.get(it["draft_verdict"], it["draft_verdict"])
        if verdict not in (NOT_CONDITION, NEW_CONDITION):
            raise ValueError(f"판정 값이 맞지 않습니다: {it['draft_verdict']!r}")
        t = it.get("tier") or REQUIRED
        t = {"필수": REQUIRED, "참고": REFERENCE}.get(t, t)
        out.append(Resolution(sha, sentence_id(sha, page, text), page, text, verdict, t, source, judge, it.get("reason", ""),
                              initial_status(source, verdict, t), it.get("template", "")))
    return out
