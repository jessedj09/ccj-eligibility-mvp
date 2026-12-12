# -*- coding: utf-8 -*-
"""find.py — 청약 흥신소 주 흐름: 기본 조건 → 지금 모집 중인 LH·SH 공고 목록(docs/12 '2단계 재설계' ②-2).

    out = find_open(master, live_rows, today, analyzed=None, filters=None)

공고마다 판정 근거를 정한다:
    confirmed  그 공고문 기준 — 등록 공고(registered_id) 또는 올려서 분석된 공고(analyzed 콜백이 Draft를 돌려줌)
    preview    같은 사업 최근 등록 공고(대표 공고) 기준 예비 판정(src/live_judge.py) — 판정 틀은 있으나 공고문 분석 전
    none       판정하지 않는 사업 — 이름·기간·공식 링크만

결과(카드 묶음 — 화면 순서):
    eligible    지원 가능(이 공고문 기준)
    likely      지원 가능 (단, 공고문 내 지원자격 상세 확인 필요) — 예비. 2026-11-10 사용자 결정 표시
    needs_info  지원가능 판단을 위한 추가정보 요청 — 정보 부족(추가 질문과 연결)
    verify      실제 공고문 확인필요(접힘) — 수동 확인, 대표 공고 기준 지원 불가지만 공고마다 다를 수 있는 조건
    unlikely    지원 어려움(접힘) — 확정 지원 불가와 예비 '어려움'
    unjudged    판정하지 않는 사업(접힘)
    ('확인 필요'를 둘로 나눔 — 2026-11-11 사용자 결정: 목록 위쪽에는 실제로 넣어 볼 만한 공고만)

판정 로직은 엔진·매처·예비 판정을 그대로 부른다. 입력한 조건은 저장하지 않는다.
"""
import dataclasses
import logging
import re
from datetime import date, datetime
from difflib import SequenceMatcher
from typing import Callable, Dict, List, Optional, Tuple

import live_judge as J
import live_notices as LN
from matcher import FIELD_LABELS, Match, MasterProfile, evaluate_layer, missing_fields, scoped_profile
from notices_data import ALL_NOTICES
from rule_data import region_alias, region_groups

ELIGIBLE, LIKELY, NEEDS_INFO, VERIFY, UNLIKELY, UNJUDGED = (
    "eligible", "likely", "needs_info", "verify", "unlikely", "unjudged")
GROUPS = (ELIGIBLE, LIKELY, NEEDS_INFO, VERIFY, UNLIKELY, UNJUDGED)
COLLAPSED = (VERIFY, UNLIKELY, UNJUDGED)
CONFIRMED, PREVIEW, NONE = "confirmed", "preview", "none"
LABELS = {
    ELIGIBLE: "지원 가능",
    LIKELY: "지원 가능 (단, 공고문 내 지원자격 상세 확인 필요)",
    NEEDS_INFO: "지원가능 판단을 위한 추가정보 요청",
    VERIFY: "실제 공고문 확인필요",
    UNLIKELY: "지원 어려움",
    UNJUDGED: "판정하지 않는 사업",
}
BASIS_NOTE = {
    CONFIRMED: "이 공고문 기준 판정입니다.",
    PREVIEW: "같은 사업 최근 공고({title}, {date} 공고) 기준입니다. 이 공고문의 지원자격을 꼭 확인하세요 — 공고문을 올리면 바로 확정 판정합니다.",
    NONE: "이 사업은 아직 판정하지 않습니다. 공식 공고에서 자격을 확인하세요.",
}
SALE_TEMPLATES = frozenset({"lh.newlywed_town_sale", "lh.public_sale", "sh.land_sale", "lh.share_sale"})
RENT, SALE = "임대", "분양"

# 판정 틀이 있는데 이 공고문으로 확정하지 못한 카드의 '공고문 분석 상태'(2026-12-06 — 흥신소 '분석 요청'은 누르면 건수만 쌓이고 분석·결과가
# 없는 빈 약속이었고, 이미 자동 분석했는데 막힌 공고에도 '공고문 올리면 바로 확정'을 약속했다: 같은 공고문을 올리면 같은 분석이 나와 다시 막힌다).
# card["analysis"] = {state, upload, reason} — upload: 공고문을 올리면 이 공고문으로 판정할 길이 남았는가(화면이 '올리면 확정' 단추를 보일지).
log = logging.getLogger(__name__)

NO_PDF, QUEUED, FAILED, BLOCKED, UNUSED = "no_pdf", "queued", "failed", "blocked", "unused"
AUTO_DEAD_END = frozenset({"blocked", "unsupported", "unreadable", "not_notice"})   # 자동 분석이 끝났고 올려도 같은 결과
PREVIEW_NOTE_BLOCKED = ("같은 사업 최근 공고({title}, {date} 공고) 기준입니다. 이 공고문은 자동 분석했지만 아직 자동 판정할 수 없는 "
                        "공고입니다{why} — 공고문을 올려도 확정되지 않으니 지원자격은 공식 공고에서 확인하세요.")
PREVIEW_NOTE_UNUSED = ("같은 사업 최근 공고({title}, {date} 공고) 기준입니다. 이 사업은 자동 판정을 점검 중이라 이 공고문의 분석을 "
                       "지금은 쓰지 않습니다 — 지원자격은 공식 공고에서 확인하세요.")


def _analysis_version() -> str:
    import analysis           # 판 계산은 프로세스에 한 번(lru_cache)
    return analysis.analysis_version()


def analysis_state(row: Dict) -> Dict:
    """수집 공고의 공고문 분석 상태 — 수집 작업의 자동 분석 기록(detail_key.auto, tools/collect_live_notices.auto_analyze)으로 정한다.
    no_pdf  자동으로 받을 공고문 주소가 없음(SH·청약홈 등) — 올리면 판정
    queued  아직 지금 판으로 분석하지 않음(처음·정정으로 주소 바뀜·엔진 판 바뀜) — 다음 수집 때 자동 분석, 올려도 됨
    failed  내려받기·분석 오류 — 올리면 판정
    blocked 지금 판으로 분석했는데 판정할 수 없음(막힘·판정 틀 밖·글자 없음·공고 아님) — 올려도 같은 결과
    unused  분석은 판정했으나 흥신소가 쓰지 않음(사업 자동 판정 멈춤 등) — 올려도 같은 결과"""
    dk = row.get("detail_key") or {}
    pdf, auto = dk.get("pdf"), dk.get("auto") or {}
    if row.get("source") != LN.LH_SOURCE or not pdf:
        return {"state": NO_PDF, "upload": True, "reason": None}
    if not auto or auto.get("pdf") != pdf or auto.get("ver") != _analysis_version():
        return {"state": QUEUED, "upload": True, "reason": None}
    result = auto.get("result")
    if result in AUTO_DEAD_END:
        return {"state": BLOCKED, "upload": False, "reason": auto.get("reason")}
    if result == "ok":
        return {"state": UNUSED, "upload": False, "reason": None}
    return {"state": FAILED, "upload": True, "reason": None}       # download_error·analysis_error·registered(등록 공고와 같은 파일)


def is_remainder(row: Dict) -> bool:
    """분양 사업의 잔여세대·추가 입주자 모집(2026-12-06 사용자 결정 — 예비 판정 대신 '실제 공고문 확인필요', live_notices.REMAINDER_NOTE)."""
    return row.get("template") in SALE_TEMPLATES and bool(LN.REMAINDER_TITLE.search(row.get("title") or ""))
STALE_HOURS = 24
MAX_QUESTIONS = 2
VERDICT_GROUP = {"ELIGIBLE": ELIGIBLE, "NEEDS_INFO": NEEDS_INFO, "MANUAL_REVIEW": VERIFY, "INELIGIBLE": UNLIKELY}


def preview_group(lp) -> str:
    """예비 판정 → 묶음. 확인 필요는 정보 부족이면 추가정보 요청, 그 밖(수동 확인·공고마다 다른 조건으로 지원 불가)은 공고문 확인."""
    if lp.outcome == J.LIKELY:
        return LIKELY
    if lp.outcome == J.UNLIKELY:
        return UNLIKELY
    return NEEDS_INFO if lp.verdict == "NEEDS_INFO" else VERIFY


# ------------------------------------------------------------------ 3상태(B단계, 2026-12-10 사용자 결정)
# 흥신소 6묶음(result) 위에 덧붙이는 화면 3상태 — 판정 흐름은 그대로 두고 마지막에 대응표 하나로만 정한다(result·label·counts는 호환용으로 남김).
# '지원 가능'은 이 공고문으로 확정한 판정만. 예비 '지원 가능'(같은 사업 최근 공고 기준)은 '확인 필요' + 충족 표시(hint)로 칸 맨 위에 —
# 운영 DB 비교(12-10, 22,800건)에서 예비 '지원 가능'이 확정에서도 지원 가능은 5%, 결론 못 냄 92%, 지원 불가 1%였다.
S_ELIGIBLE, S_CHECK, S_UNLIKELY = "eligible", "check", "unlikely"
STATUS3 = (S_ELIGIBLE, S_CHECK, S_UNLIKELY)
STATUS3_LABELS = {S_ELIGIBLE: "지원 가능", S_CHECK: "확인 필요", S_UNLIKELY: "지원 어려움"}
STATUS3_OF = {ELIGIBLE: S_ELIGIBLE, LIKELY: S_CHECK, NEEDS_INFO: S_CHECK, VERIFY: S_CHECK, UNLIKELY: S_UNLIKELY, UNJUDGED: None}
HINT_RECENT_OK = "recent_ok"
HINT_TEXT = {HINT_RECENT_OK: "최근 같은 사업 공고 기준 조건 충족"}
# 예비 '지원 가능'이 확정에서 자주 '지원 불가'였던 판정 틀 — 충족 표시를 붙이지 않는다(12-10 운영 DB: 청년매입임대 예비 '지원 가능'의 33%).
NO_HINT_TEMPLATES = frozenset({"lh.youth_rental"})
# 다음 할 일 — 결정론 문구만(LLM 없음), 새 단추·링크 없음(2026-12-06 원칙). '지원 가능'을 약속하는 말은 쓰지 않는다.
# 화면은 카드 오른쪽 한 줄로 쓴다 — 고정 문구는 30자 안팎(긴 사유는 basis_note).
INFO, SOURCE, UPLOAD, NOTICE = "info", "source", "upload", "notice"
NEXT_TEXT = {
    INFO: "{labels}{josa} 알려 주시면 판정합니다.",
    SOURCE: "공고문에서 확인할 조건이 있습니다.",
    SOURCE + "_page": "공고문 {page}쪽 조건을 확인하세요.",
    UPLOAD: "공고문을 올리면 바로 판정합니다.",
    NOTICE: "공식 공고에서 자격을 확인하세요.",
    LN.REMAINDER_NOTE: "잔여세대 모집이라 공고문 확인이 필요합니다.",
    LN.RELAXED_NOTE: "자격 완화 공고라 완화 내용을 확인하세요.",
    LN.FIRST_COME_NOTE: "선착순 모집이라 남은 주택을 확인하세요.",
}
RANGE_INCOME_LABEL = "정확한 소득"      # 소득을 범위로 골랐는데 기준선에 걸친 공고의 추가 질문 이름(B2)
CHECK_RANK = {"hint": 0, INFO: 1, SOURCE: 2, UPLOAD: 3, NOTICE: 4}   # 확인 필요 칸 안 순서(12-10 결정: 충족 표시 → 정보 필요 → 나머지)
# 충족한 조건 칩(v5 결과 카드 '✓무주택 ✓소득', 2026-12-12 화면 요청) — 조건 분류(RuleCondition.field) → 짧은 이름.
# 이 공고문으로 확정한 판정(CONFIRMED)의 지원 가능·확인 필요 카드만. 예비 판정은 다른 공고(대표 공고) 기준이라 싣지 않는다.
MET_CHIPS = {
    "home_ownership": "무주택", "home_ownership/self_ever_owned_home": "무주택",
    "monthly_income": "소득", "household_income": "소득", "income(본인+부모)": "소득", "monthly_income/dual_income": "소득",
    "monthly_income/parents_monthly_income/parents_count": "소득",
    "total_assets": "자산", "total_assets/parents_total_assets": "자산",
    "age": "나이", "age_or_social_rookie": "나이",
    "residence_area": "거주지",
    "car_value": "자동차", "car_value/parents_car_value": "자동차",
}
MET_ORDER = ("무주택", "소득", "자산", "나이", "거주지", "자동차")
MAX_MET = 3


def status3_of(result: str, basis: str) -> Optional[str]:
    """6묶음 → 3상태. '지원 가능'은 확정(CONFIRMED)일 때만 — 그 밖의 경로로 eligible이 오면 확인 필요로 내린다(방어)."""
    s = STATUS3_OF[result]
    if s == S_ELIGIBLE and basis != CONFIRMED:
        log.warning("확정이 아닌 '지원 가능'(basis=%s) — 확인 필요로 내림", basis)
        return S_CHECK
    return s


def _label(field: str, m: Optional[MasterProfile]) -> str:
    """물을 항목의 화면 이름 — 소득을 범위로 골랐으면 '정확한 소득'(B2, 2026-12-12)."""
    import income_range
    if field == "monthly_income" and m is not None and income_range.has_range(m):
        return RANGE_INCOME_LABEL
    return FIELD_LABELS.get(field, field)


def josa_eul(word: str) -> str:
    """목적격 조사 — 마지막 글자에 받침이 있으면 '을', 없으면 '를'(한글이 아니면 '을(를)')."""
    ch = word[-1:] or " "
    if not "가" <= ch <= "힣":
        return "을(를)"
    return "을" if (ord(ch) - ord("가")) % 28 else "를"


def _next_action(card: Dict, matches: List[Match], m: MasterProfile, verify_note: Optional[str], checks) -> Optional[Dict]:
    """확인 필요 카드의 '다음 할 일' — 처음 맞는 규칙 하나(정보 → 공고 종류 안내 → 원문 확인 → 공고문 올리기/공식 공고)."""
    result, basis, state = card["result"], card["basis"], card.get("analysis")
    if result == NEEDS_INFO:
        given = _given(m)
        fields = [f for f, _ in missing_fields(matches).items() if f not in given][:MAX_QUESTIONS]
        if fields:
            out = [{"field": f, "label": _label(f, m)} for f in fields]
            labels = "·".join(x["label"] for x in out)
            return {"kind": INFO, "text": NEXT_TEXT[INFO].format(labels=labels, josa=josa_eul(labels)), "fields": out}
    if verify_note:
        return {"kind": NOTICE, "text": NEXT_TEXT.get(verify_note, NEXT_TEXT[NOTICE]), "fields": []}
    if basis == CONFIRMED:
        page = next((c.page for c in checks if getattr(c, "page", None)), None)
        text = NEXT_TEXT[SOURCE + "_page"].format(page=page) if page else NEXT_TEXT[SOURCE]
        return {"kind": SOURCE, "text": text, "fields": []}
    if state and state.get("upload"):
        return {"kind": UPLOAD, "text": NEXT_TEXT[UPLOAD], "fields": []}
    return {"kind": NOTICE, "text": NEXT_TEXT[NOTICE], "fields": []}


def three_state(card: Dict, matches: List[Match], m: MasterProfile, verify_note: Optional[str] = None,
                rep=None, checks=()) -> Dict:
    """카드에 덧붙일 3상태 필드 — status3·hint·next_action·check_rank, 계층마다 status3."""
    s = status3_of(card["result"], card["basis"])
    for layer in card["layers"]:
        layer["status3"] = status3_of(layer["result"], card["basis"])
    hint = (HINT_RECENT_OK if card["result"] == LIKELY and card["basis"] == PREVIEW and rep is not None
            and rep.template not in NO_HINT_TEMPLATES else None)
    nxt = _next_action(card, matches, m, verify_note, checks) if s == S_CHECK else None
    rank = None if s != S_CHECK else (CHECK_RANK["hint"] if hint else CHECK_RANK[nxt["kind"]])
    return {"status3": s, "hint": hint, "hint_text": HINT_TEXT.get(hint), "next_action": nxt, "check_rank": rank}


def _met_chips(match: Match, held: frozenset = frozenset()) -> List[str]:
    """한 계층 판정에서 충족한 조건 → 칩 이름(MET_ORDER 순, 중복 없음). 트랙은 충족한 트랙의 조건만 센다.
    held = 올린 공고 초안에서 원문으로 확인하지 못한 최상위 조건 ID — 엔진이 충족으로 셌어도 칩에서 뺀다(그 트랙 조건도)."""
    from matcher import _all_conditions
    r = match.result
    top = match.notice.layers[match.layer].conditions
    conds = {c.rule_id: c for c in _all_conditions(top)}
    ids = [i for i in r.matched if i not in held]
    if not any(c.rule_id in held for c in top if c.tracks):
        for tid in r.eligible_tracks:
            ids += r.tracks[tid].matched
    got = {MET_CHIPS.get(conds[i].field) for i in ids if i in conds}
    return [c for c in MET_ORDER if c in got]


def met_of(card: Dict, matches: List[Match], held: Optional[Dict[str, set]] = None) -> List[str]:
    """카드의 충족한 조건(최대 MAX_MET개) — 카드 결과를 낸 계층(같은 결과 계층이 여럿이면 칩이 가장 많은 것, 동률이면 앞 계층) 기준.
    소득을 범위로 골랐으면 엔진 결과가 두 끝을 합친 것이라 두 끝 모두 충족할 때만 '소득'이 들어간다(income_range.combine).
    held = 초안의 계층별 보류 조건(grading.judge는 판정만 낮추고 matched는 그대로 둔다 — 검토 review/eval-r5 4528447)."""
    if card["basis"] != CONFIRMED or card.get("status3") not in (S_ELIGIBLE, S_CHECK):
        return []
    best = {x["layer"] for x in card["layers"] if x["result"] == card["result"]}
    chips = [_met_chips(mt, frozenset((held or {}).get(mt.layer, ()))) for mt in matches if mt.layer in best]
    return max(chips, key=len, default=[])[:MAX_MET]


# ------------------------------------------------------------------ 대표 공고 후보(등록 공고)
_REGS: Optional[List[J.Registered]] = None
_INDEX: Optional[J.CommonIndex] = None


def registered() -> Tuple[List[J.Registered], J.CommonIndex]:
    """등록 공고 → 판정 틀(대표 공고 후보)과 공통 조건 색인. 배포 안에서 바뀌지 않으므로 한 번만 만든다."""
    global _REGS, _INDEX
    if _REGS is None:
        import sys
        from pathlib import Path
        tools = str(Path(__file__).resolve().parent.parent / "tools")
        if tools not in sys.path:
            sys.path.insert(0, tools)
        import templates as T
        base = {"N1": "lh.happy_housing", "N2": "lh.happy_housing", "N3": "lh.happy_housing"}
        regs = []
        for nid, n in ALL_NOTICES.items():
            tname = base.get(nid) or T.gold_sheet(nid)["template"]
            regs.append(J.Registered(nid, tname, n.meta.get("issuer"), n.meta.get("program"), n.announcement_date))
        _REGS, _INDEX = regs, J.CommonIndex(regs)
    return _REGS, _INDEX


# ------------------------------------------------------------------ 공고 한 건
def _d(s) -> Optional[date]:
    if s is None or isinstance(s, date):
        return s
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def kind_of(row: Dict) -> str:
    """임대 / 분양 — 판정 틀이 있으면 틀로, 없으면 출처 유형·제목으로(분양전환 임대는 임대)."""
    if row.get("template"):
        return SALE if row["template"] in SALE_TEMPLATES else RENT
    text = f"{row.get('kind') or ''} {row.get('program') or ''} {row.get('title') or ''}"
    return SALE if "분양" in text and "분양전환" not in text and "임대" not in (row.get("kind") or "") else RENT


def sido_of(area: Optional[str]) -> Optional[str]:
    """거주지(시·군 표준 이름) → 시·도 — 공고 지역(LH: '서울특별시'·'경기도' …)과 맞추려고."""
    if not area:
        return None
    for group, names in region_groups().items():
        if area in names:
            return "경기도" if group == "경기도" else area
    return area


def _region_ok(row: Dict, regions: Optional[List[str]]) -> bool:
    if not regions:
        return True
    r = region_alias((row.get("region") or "").strip()) or ""      # 예전 이름 칸('광주광역시'·'전라남도') → 전남광주통합특별시
    return not r or "전국" in r or any(region_alias(x)[:2] in r for x in regions)


def schedule_of(row: Dict, today: date) -> Dict:
    """접수 상태 — open(접수 중) / upcoming(접수 예정) / unknown, 마감·시작까지 남은 날."""
    s, e = _d(row.get("window_start")), _d(row.get("window_end"))
    if s and today < s:
        return {"code": "upcoming", "text": "접수 예정", "days": (s - today).days, "start": s.isoformat(),
                "end": e.isoformat() if e else None}
    if e and today <= e:
        return {"code": "open", "text": "접수 중", "days": (e - today).days, "start": s.isoformat() if s else None,
                "end": e.isoformat()}
    # 접수기간을 못 읽음 — '접수 중'이라고 단정하지 않는다(2026-11-12, 주택포털 SH 요약에 날짜가 없는 공고 등)
    text = (f"{row['status']} · 접수 일정은 공고문 확인" if row.get("status") in ("모집중", "공고중", "접수중")
            else "접수 일정은 공고문 확인")
    return {"code": "unknown", "text": text, "days": None,
            "start": s.isoformat() if s else None, "end": e.isoformat() if e else None}


def _confirmed_layers(m: MasterProfile, notice, judge: Optional[Callable] = None,
                      facts: Optional[Dict[str, int]] = None) -> Tuple[List[Dict], List[Match]]:
    """그 공고문 기준 계층별 판정 — judge가 있으면(올린 공고 초안) grading.judge, 없으면 등록 공고 판정(evaluate_layer).
    facts = 그 공고의 추가 확인 사실(src/extra_facts → 쪽) — 처음 입력에서 받은 답(m.facts)이 '예'·모름이면 '지원 가능'을 확인 필요로."""
    import extra_facts
    import income_range
    from rule_engine import evaluate
    layers, matches = [], []
    for layer in notice.layers:
        if judge is None:
            r = evaluate_layer(m, notice, layer)        # 소득 범위·맞벌이 모름은 evaluate_layer가 스스로 나눈다
        elif income_range.splits(m, notice.layers[layer].inputs):    # 경우마다 엔진 판정해 합친 결과에 등급을 매긴다
            raw = income_range.split_eval(m, notice.layers[layer].inputs,
                                          lambda v: evaluate(scoped_profile(v, notice, layer), notice, layer))
            r = judge(scoped_profile(m, notice, layer), layer, raw)
        else:
            r = judge(scoped_profile(m, notice, layer), layer)
        if r.verdict == "NOT_OFFERED":
            continue
        r, _ = extra_facts.apply(r, [], facts or {}, layer, notice.layers[layer].inputs, m.facts)
        layers.append({"layer": layer, "result": VERDICT_GROUP.get(r.verdict, VERIFY), "verdict": r.verdict})
        matches.append(Match(notice, layer, r))
    return layers, matches


def _preview_layers(m: MasterProfile, rep: J.Registered, announced: Optional[date],
                    stopped: frozenset = frozenset(), region: Optional[str] = None) -> Tuple[List[Dict], List[Match]]:
    """region = 수집 공고의 지역 칸 — 대표 공고의 지역 조건이 그 시·도를 덮지 않으면 '공고문 확인'(live_judge 묶음 G)."""
    regs, index = registered()
    notice = ALL_NOTICES[rep.notice_id]
    dated = dataclasses.replace(notice, announcement_date=announced) if announced else notice
    import income_range
    layers, matches = [], []
    for layer in notice.layers:
        # 나이는 수집 공고의 공고일 기준. 소득 범위의 두 끝·맞벌이 모름의 두 경우는 각각 예비 판정해 합친다
        lp = income_range.split_eval(m, notice.layers[layer].inputs,
                                     lambda x: J.preview_layer(scoped_profile(x, dated, layer), layer, notice, rep.template,
                                                               index, announced, region), _range_preview)
        if lp.outcome == J.NONE:
            continue
        if lp.outcome == J.UNLIKELY and rep.template in stopped:     # 예비 판정 감시가 놓침을 기록한 틀 — '어려움'을 쓰지 않는다
            lp = dataclasses.replace(lp, outcome=J.CHECK)
        layers.append({"layer": layer, "result": preview_group(lp), "verdict": lp.verdict,
                       "reasons": lp.reasons[:3]})
        if lp.result is not None:
            matches.append(Match(dated, layer, lp.result))
    return layers, matches


def _range_preview(lo, hi, axis=None):
    """두 경우(소득 범위의 두 끝, 외벌이·맞벌이 — axis = 가른 항목)의 예비 판정 → 하나. 같으면 그대로,
    다르면 '공고문 확인'(엔진 결과는 합친 것 — 갈린 조건은 정보 부족, 물을 항목은 axis)."""
    import income_range
    if (lo.outcome, lo.verdict) == (hi.outcome, hi.verdict) or J.NONE in (lo.outcome, hi.outcome):
        return lo
    r = income_range.combine(lo.result, hi.result, axis) if lo.result is not None and hi.result is not None else None
    return dataclasses.replace(lo, outcome=J.CHECK, verdict=r.verdict if r is not None else "NEEDS_INFO",
                               reasons=list(dict.fromkeys(lo.reasons + hi.reasons)),
                               fields=list(dict.fromkeys(lo.fields + hi.fields)), result=r)


def _best(layers: List[Dict]) -> str:
    got = {x["result"] for x in layers}
    return next((g for g in GROUPS if g in got), UNJUDGED)


RESIDENCE_VARS = ('"var": "residence_area"', '"var": "residence_city"')


def residence_sidos(doc: Optional[Dict], held: Optional[Dict[str, set]] = None) -> set:
    """분석 규칙 문서의 거주 요건(residence_area·residence_city를 읽는 조건)이 가리키는 시·도들 — 없으면 빈 집합.
    held(계층 → 보류한 최상위 조건 ID — 원문에서 인용을 찾지 못해 확정에 쓰지 않는 조건)는 뺀다: 판정 틀 기본값(예: 든든전세 '수도권')이
    원문에 없어 보류된 것을 '읽은 지역'으로 세지 않게."""
    import json
    from cities import sido_of
    out: set = set()

    def strings(x):
        if isinstance(x, str):
            s = sido_of(x)
            if s:
                out.add(s)
        elif isinstance(x, list):
            for y in x:
                strings(y)
        elif isinstance(x, dict):
            for k, y in x.items():
                if not k.startswith("review_if"):
                    strings(y)

    def walk(conds):
        for c in conds or []:
            if c.get("check") is not None:
                text = json.dumps(c["check"], ensure_ascii=False)
                if any(v in text for v in RESIDENCE_VARS):
                    strings(c["check"])
            for t in c.get("tracks") or []:
                walk(t.get("conditions"))
    for layer, ldoc in (doc or {}).get("layers", {}).items():
        skip = (held or {}).get(layer, set())
        walk([c for c in ldoc.get("conditions") or [] if c.get("id") not in skip])
    return out


def region_clash(d, row: Dict) -> Optional[str]:
    """교차 확인(A안 docs/15 4-5): 분석에서 읽은 거주 요건의 시·도에 수집 공고의 지역 칸(시·도)이 없으면 그 이유 — 그 분석으로
    확정하지 않는다(시·군을 잘못 읽은 틀린 '불가'를 막음). 지역 칸이 '전국'·빈칸·시·도 이름이 아니면 확인하지 않는다."""
    sido = J.notice_sido(row.get("region"))
    if not sido or (sido not in region_groups().get("그 밖의 시도", ()) and sido not in ("서울특별시", "인천광역시", "경기도")):
        return None
    found = residence_sidos(getattr(d, "doc", None), getattr(d, "held_conditions", None))
    if not found or sido in found:
        return None
    return f"공고문에서 읽은 거주 요건 지역({'·'.join(sorted(found))})이 이 공고의 지역({sido})과 달라 확정하지 않았습니다"


def judge_row(m: MasterProfile, row: Dict, today: date, analyzed: Optional[Callable] = None,
              stopped: frozenset = frozenset(), sha_of: Optional[Callable] = None) -> Tuple[Dict, List[Match]]:
    """수집 공고(같은 공고 묶은 행) 하나 → 공고 카드와 판정(추가 질문 집계용).
    sha_of(row) = 그 행을 확정한 분석 공고의 지문(재판소가 열 수 있을 때만, 아니면 None) — 카드 '판결문 보기'(/court?sha256=)."""
    announced = _d(row.get("announced"))
    basis, rep, layers, matches, state, checks = NONE, None, [], [], None, []
    held, no_met = None, False                  # 초안의 보류 조건·선착순/자격 완화(충족 칩을 싣지 않음)
    sha = None                                  # 이 카드를 확정한 분석 공고의 지문(재판소로 열기)
    rid = row.get("registered_id")
    verify_note = {LN.FIRST_COME_ROUTE: LN.FIRST_COME_NOTE, LN.RELAXED_ROUTE: LN.RELAXED_NOTE}.get(row.get("route"))
    if verify_note:
        pass                                   # 선착순·입주자격 완화 — 판정하지 않고 '실제 공고문 확인필요'(사유)
    elif rid and rid in ALL_NOTICES:
        import registered_facts
        basis = CONFIRMED
        layers, matches = _confirmed_layers(m, ALL_NOTICES[rid], facts=registered_facts.for_registered(rid))
    elif row.get("template"):
        d = analyzed(row) if analyzed else None
        clash = region_clash(d, row) if d is not None and d.notice is not None else None
        if d is not None and d.notice is not None and not clash:
            import grading
            basis = CONFIRMED
            held = getattr(d, "held_conditions", None)
            sha = sha_of(row) if sha_of else None
            no_met = bool(getattr(d, "first_come", False) or getattr(d, "relaxed", ""))   # 일반 기준 결과는 참고로만

            def _judge(p, layer, raw=None):   # 원문에서 확인할 곳(수동 확인일 때만) — '다음 할 일'의 쪽 번호
                r, cs = grading.judge(d, p, layer) if raw is None else grading.judge(d, p, layer, raw=raw)
                if r.verdict == "MANUAL_REVIEW":
                    checks.extend(cs)
                return r
            layers, matches = _confirmed_layers(m, d.notice, _judge, facts=getattr(d, "facts", None))
        else:
            state = {"state": BLOCKED, "upload": False, "reason": clash} if clash else analysis_state(row)
            if is_remainder(row):
                verify_note = LN.REMAINDER_NOTE       # 이 공고문 분석으로 확정되지 않은 잔여세대·추가 모집 — 다른 공고로 미리 판정하지 않음
            else:
                regs, _ = registered()
                rep = J.pick_representative(row["template"], row.get("issuer"), row.get("program"), announced, regs)
                if rep is not None:
                    basis = PREVIEW
                    layers, matches = _preview_layers(m, rep, announced, stopped, row.get("region"))
    result = _best(layers) if basis != NONE else UNJUDGED
    if basis != NONE and not layers:
        result = UNJUDGED if basis == PREVIEW else VERIFY
    note = BASIS_NOTE[basis]
    if verify_note:
        result, note = VERIFY, verify_note
    if basis == PREVIEW:
        if state and state["state"] == BLOCKED:
            note = PREVIEW_NOTE_BLOCKED
        elif state and state["state"] == UNUSED:
            note = PREVIEW_NOTE_UNUSED
        why = f"({state['reason']})" if state and state.get("reason") else ""
        note = note.format(title=ALL_NOTICES[rep.notice_id].title, date=rep.announcement_date.isoformat(), why=why)
    card = {
        "key": f"{row['source']}:{row['external_id']}", "source": row["source"], "external_id": row["external_id"],
        "title": LN.clean_title(row["title"]), "issuer": row.get("issuer"), "program": row.get("program"),
        "kind": kind_of(row), "region": row.get("region"), "announced": announced.isoformat() if announced else None,
        "schedule": schedule_of(row, today), "url": row.get("url"), "basis": basis, "basis_note": note,
        "preview_from": None if rep is None else {"notice_id": rep.notice_id, "title": ALL_NOTICES[rep.notice_id].title,
                                                   "announced": rep.announcement_date.isoformat()},
        "registered_id": rid if basis == CONFIRMED and rid else None,
        "sha256": sha,              # 분석 공고로 확정한 카드만 — 재판소 /court?sha256=(등록 공고는 registered_id)
        "result": result, "label": LABELS[result], "layers": layers,
        "related": [{"title": r["title"], "url": r.get("url")} for r in row.get("related", [])],
        "info": _info(row.get("extra")),
        "analysis": state,          # 판정 틀이 있는데 이 공고문으로 확정하지 못한 카드만(그 밖은 None) — analysis_state
    }
    card.update(three_state(card, matches, m, verify_note, rep, checks))
    card["met"] = [] if no_met else met_of(card, matches, held)
    return card, matches


def _info(extra) -> Optional[Dict]:
    """마이홈 보조 정보(묶음 C) → 카드 한 줄 — 단지 주소·임대보증금·월임대료(범위, 원)·공급 세대수."""
    if not isinstance(extra, dict):
        return None
    out = {k: extra.get(k) for k in ("address", "deposit", "rent", "supply", "complexes", "myhome_url") if extra.get(k)}
    if extra.get("addresses", 0) > 1:
        out["more_addresses"] = extra["addresses"] - 1
    return out or None


# ------------------------------------------------------------------ 목록
_LIVE_FIELDS = {f.name for f in dataclasses.fields(LN.LiveNotice)}


def relink(rows: List[Dict]) -> List[Dict]:
    """저장된 수집 행을 지금 코드로 다시 잇는다(사업 분류·판정 틀·등록 공고) — 수집 뒤 등록한 공고·분류 보완이 바로 반영되게."""
    out = []
    for r in rows:
        kw = {k: (r.get(k).isoformat() if isinstance(r.get(k), date) else r.get(k)) for k in _LIVE_FIELDS}
        for k in ("kind", "region", "status", "url", "title"):
            kw[k] = kw[k] or ""
        kw["detail_key"] = kw["detail_key"] or {}
        n = LN.link(LN.LiveNotice(**kw))
        out.append({**r, **n.as_dict()})
    return out


def _is_open(row: Dict, today: date) -> bool:
    e = _d(row.get("window_end"))
    return row.get("status") not in LN.CLOSED_STATUS and (e is None or e >= today)


def registered_open_rows(at: datetime, linked: set) -> List[Dict]:
    """접수 중·예정인 등록 공고 중 수집 목록에 없는 것(SH 공고 — 수집 전, 저장소 장애 때 대체 목록)."""
    from schedule import load_schedules, statuses
    stat, sched = statuses(list(ALL_NOTICES), at), load_schedules()
    out = []
    for nid, s in stat.items():
        if not s.applicable or nid in linked:
            continue
        n, sc = ALL_NOTICES[nid], sched.get(nid)
        ws = [w for w in sc.windows] if sc else []
        out.append({"source": "registered", "external_id": nid, "title": n.title, "issuer": n.meta.get("issuer"),
                    "kind": n.meta.get("program") or "", "region": "", "announced": n.announcement_date.isoformat(),
                    "window_start": min(w.start for w in ws).date().isoformat() if ws else None,
                    "window_end": max(w.end for w in ws).date().isoformat() if ws else None,
                    "status": s.text, "url": n.meta.get("source", {}).get("url") or "", "program": n.meta.get("program"),
                    "template": None, "registered_id": nid, "route": LN.REGISTERED, "related": []})
    return out


def _sort_key(card: Dict):
    s = card["schedule"]
    return (GROUPS.index(card["result"]), {"open": 0, "upcoming": 1}.get(s["code"], 2),
            s["end"] or "9999", card["title"])


def _given(m: MasterProfile) -> set:
    """이미 입력한 항목(엔진 필드 이름) — 여러 항목을 읽는 조건이 정보 부족이어도 이미 준 것은 다시 묻지 않는다."""
    given = {k for k, v in m.common.items() if v is not None}
    import income_range
    if not income_range.could_be_dual(m):            # 미혼·한부모·1인 가구는 맞벌이를 모름이어도 외벌이로 판정한다(income_range) — 묻지 않는다
        given.add(income_range.DUAL)
    if m.birth_date is not None:
        given.add("age")
    if m.home_self is not None or m.home_household is not None:
        given.add("home_ownership")
    if m.common.get("household_size") == 1:          # 1인 가구면 본인 = 세대
        for f, own, house in (("monthly_income", m.income_self, m.income_household),
                              ("total_assets", m.assets_self, m.assets_household),
                              ("car_value", m.car_self, m.car_household)):
            if own is not None or house is not None:
                given.add(f)
    return given


def questions(matches: List[Match], m: Optional[MasterProfile] = None) -> List[Dict]:
    """정보 부족이 가장 많이 걸린 항목 MAX_QUESTIONS개 — '이것만 알려 주시면 N건이 더 판정됩니다'."""
    given = _given(m) if m is not None else set()
    counts = [(f, n) for f, n in missing_fields(matches).items() if f not in given]
    return [{"field": f, "label": _label(f, m), "notices": n} for f, n in counts[:MAX_QUESTIONS]]


# 흥신소는 첫 입력을 줄여 받는다 — 이 항목의 키가 없으면 엔진 기본값(가구원수 1·청약통장 없음)이 아니라 '모름'으로 판정한다
# (2026-12-12 사용자 승인 B안: 키를 빼면 공공분양이 묻지도 않고 '지원 어려움'이 되던 것). 저장 파일 형식(profile_io)은 그대로.
FIND_UNKNOWN_IF_MISSING = ("household_size", "has_subscription_account")


def unknown_if_missing(m: MasterProfile) -> MasterProfile:
    """FIND_UNKNOWN_IF_MISSING 중 common에 키가 없는 항목을 None(모름)으로 — 값을 준 항목(null 포함)은 그대로."""
    missing = [k for k in FIND_UNKNOWN_IF_MISSING if k not in m.common]
    return dataclasses.replace(m, common={**m.common, **{k: None for k in missing}}) if missing else m


def find_open(m: MasterProfile, live_rows: List[Dict], at: datetime, analyzed: Optional[Callable] = None,
              regions: Optional[List[str]] = None, kind: Optional[str] = None, live_ok: bool = True,
              stopped: frozenset = frozenset(), sha_of: Optional[Callable] = None) -> Dict:
    """기본 조건 → 지금 모집 중인 공고 카드 목록. live_rows: 저장소의 수집 공고(같은 공고 묶기 전).
    sha_of: 카드에 실을 분석 공고 지문(judge_row) — API가 재판소 공개 스위치까지 보고 준다.
    live_ok=False(저장소에 닿지 않음)면 등록 공고만으로 만들고 알린다."""
    m = unknown_if_missing(m)
    today = at.date()
    rows = [r for r in LN.merge_duplicates([r for r in live_rows if _is_open(r, today)])] if live_ok else []
    linked = {r.get("registered_id") for r in rows if r.get("registered_id")}
    rows += registered_open_rows(at, linked)
    cards, matches = [], []
    for row in rows:
        if not _region_ok(row, regions) or (kind in (RENT, SALE) and kind_of(row) != kind):
            continue
        card, ms = judge_row(m, row, today, analyzed, stopped, sha_of)
        cards.append(card)
        matches += ms
    cards.sort(key=_sort_key)
    seen = [r.get("last_seen") for r in live_rows if r.get("last_seen")]
    collected = max(seen) if seen else None
    stale = bool(collected and isinstance(collected, datetime)
                 and (at - (collected if collected.tzinfo else collected.replace(tzinfo=at.tzinfo))).total_seconds()
                 > STALE_HOURS * 3600)
    notice = None
    if not live_ok:
        notice = "실시간 공고 목록을 잠시 불러오지 못했습니다. 지금은 등록된 공고만 보여 드립니다."
    elif stale:
        notice = f"공고 목록이 {collected:%m월 %d일 %H시} 이후 갱신되지 않았습니다. 공식 공고에서 최신 상태를 확인하세요."
    return {"at": at.isoformat(), "collected_at": collected.isoformat() if isinstance(collected, datetime) else None,
            "stale": stale, "notice": notice, "labels": LABELS, "groups": list(GROUPS), "collapsed": list(COLLAPSED),
            "counts": {g: sum(1 for c in cards if c["result"] == g) for g in GROUPS},
            "questions": questions(matches, m), "items": cards, **three_state_summary(cards)}


def three_state_summary(cards: List[Dict]) -> Dict:
    """응답 맨 위 3상태 필드 — 화면은 status3_keys 순서대로 그린다(칸 안 순서: 지원 가능·지원 어려움은 기존 순서, 확인 필요는
    충족 표시 → 정보 필요 → 나머지, 같은 묶음 안은 기존 순서 = 접수 중·예정·마감일). 판정하지 않는 사업은 칸에서 빼고 맨 아래 한 줄."""
    keys = {s: [c["key"] for c in cards if c["status3"] == s] for s in STATUS3}
    rank = {c["key"]: c["check_rank"] for c in cards}
    keys[S_CHECK].sort(key=lambda k: rank[k])        # 안정 정렬 — 같은 순위 안은 기존 순서
    return {"status3_labels": STATUS3_LABELS, "status3_order": list(STATUS3),
            "status3_counts": {s: len(keys[s]) for s in STATUS3},
            "status3_hint_count": sum(1 for c in cards if c["hint"]),
            "status3_keys": keys, "unjudged_count": sum(1 for c in cards if c["status3"] is None)}


# ------------------------------------------------------------------ 올려서 분석된 공고 잇기(F35)
def _same_slot(a_issuer, a_date, a_prog, b_issuer, b_date, b_prog) -> bool:
    wa, wb = LN._program_key(a_prog), LN._program_key(b_prog)
    return a_issuer == b_issuer and str(a_date)[:10] == str(b_date)[:10] and not (wa and wb and wa != wb)


GENERIC_TITLE = re.compile(r"주택|지역|본부|정정|정례")
# 날짜 모양만 뗀다 — 블록·단지 번호('수서1'·'수서2', 'A-66블록'·'A-67블록')는 같은 날 같은 사업의 다른 공고를 가르는 부분이라 남긴다(2026-11-30)
TITLE_DATE = re.compile(r"[`'‘’]?(?:20)?\d{2}\s*[.\-/년]\s*\d{1,2}\s*[.\-/월]\s*\d{1,2}\s*[.일]?|20\d{2}\s*년")


def _distinct_title(title: str, *programs: Optional[str]) -> str:
    """제목에서 단지·지역을 가르는 부분만 — 날짜, 꼬리말(LN._norm_short), 사업 이름, 일반어를 뗀다. '김해시 지역 국민임대주택 예비입주자
    모집(2026.11.16.공고)' → '김해시'. 사업 이름까지 남기면 같은 날 같은 사업 공고는 지역이 달라도 비슷함 0.7을 넘는다(2026-11-30 결함).
    블록·단지 번호는 남긴다."""
    s = LN._norm_short(TITLE_DATE.sub("", LN.clean_title(title or "")))
    for p in programs:
        k = LN._program_key(p)
        if k:
            s = s.replace(k, "")
    return GENERIC_TITLE.sub("", s)


def match_analyzed(row: Dict, candidates: List[Dict], peers: Optional[List[Dict]] = None) -> Optional[str]:
    """수집 공고와 같은 공고로 보이는 분석 공고의 sha256.
    1) 수집 작업이 그 공고의 공고문을 직접 내려받았으면(detail_key.auto — 2026-11-14 A안) **그 지문으로만** 잇는다. 공고일·사업 이름이
       목록과 공고문에서 조금 달라도(정정·표기) 같은 PDF다(2026-11-15). 그 분석이 막혔거나 아직 없으면 잇지 않는다 — 다른 공고의 분석을
       빌리지 않는다(2026-11-30: 서귀포동홍3 영구임대가 자기 분석이 막히자 같은 날 안산시 영구임대 분석에 이어져, 제주 거주자가 '안산시 거주'
       조건으로 지원 불가를 받던 결함).
    2) 기관·공고일·사업 키가 같고 단지·지역 부분 제목(_distinct_title)이 비슷(0.7 이상)하며 블록·단지 번호가 같을 때 — 그런 분석 공고가
       둘 이상이면 고르지 않는다.
    3) 제목을 모를 수 있는 업로드(PDF 첫 쪽에서 읽은 제목은 부정확 — 2026-11-14)만: 같은 기관·공고일·사업의 수집 공고(peers — 마감된
       공고까지 넣어 셀 것)와 분석 공고가 **각각 하나뿐**이면 제목이 달라도 잇는다. 수집 작업이 분석한 공고는 자기 수집 공고가 따로 있으므로
       이 규칙을 쓰지 않는다."""
    auto = ((row.get("detail_key") or {}).get("auto") or {}).get("sha")
    if auto:
        return auto if any(c.get("sha256") == auto for c in candidates) else None
    title = _distinct_title(row.get("title") or "", row.get("program"))
    same = [c for c in candidates if _same_slot(c.get("issuer"), c.get("announcement_date"), c.get("program"),
                                                 row.get("issuer"), row.get("announced"), row.get("program"))]
    close = set()
    for c in same:
        other = _distinct_title(c.get("title") or "", c.get("program"), row.get("program"))
        if (title and other and re.findall(r"\d+", title) == re.findall(r"\d+", other)     # 블록·단지 번호가 같아야('수서1' ≠ '수서2')
                and SequenceMatcher(None, title, other).ratio() >= 0.7):
            close.add(c["sha256"])
    if len(close) == 1:
        return close.pop()
    if close:
        return None                 # 비슷한 분석 공고가 둘 이상 — 고르지 않는다(이웃 블록·같은 공고의 다른 판일 수 있음)
    if peers is not None and len(same) == 1 and (same[0].get("origin") or "upload") == "upload":
        slot = [p for p in peers if p.get("route") == LN.TEMPLATE and _same_slot(
            p.get("issuer"), p.get("announced"), p.get("program"), row.get("issuer"), row.get("announced"), row.get("program"))]
        if len(slot) == 1:
            return same[0]["sha256"]
    return None

