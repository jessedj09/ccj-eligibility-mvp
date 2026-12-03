# -*- coding: utf-8 -*-
"""draft.py — 미등록 공고의 '검증 전 초안' 판정(P2 준비, docs/09 §17). 화면이 부르는 단일 입구.

    d = make_draft(pdf_bytes)              # 업로드한 공고문 → 초안(규칙) 또는 판정할 수 없는 이유
    verdict, notes = judge(d, profile, layer)
    result, notes = evaluate_draft(d, profile, layer)   # 화면용 — 낮춘 판정을 담은 엔진 결과(근거 표시에 그대로 쓴다)

- **합격한 사업만**(PASSING — P1 평가에서 안전 0건·자동 채움 ≥90%·결정론만으로 시험용 판정 100% 같음). AI를 쓰지 않는다.
- 추출·검증은 tools/(sheet_extract·templates — 생성 스크립트 재사용)를 그대로 쓴다. 형제 공고 = 같은 템플릿의 등록 공고 전부.
- 보류된 조건(인용문을 원문에서 못 찾음, 기준표 연도 다름)이 판정에 쓰이거나 템플릿에 없는 제한 문구가 있으면 '지원 가능'을
  '수동 확인'으로 낮춘다. 핵심 빈칸이 보류면 판정하지 않는다.
- 업로드 파일은 디스크에 남기지 않는다(규칙 생성에 필요한 임시 파일은 바로 지움).
- 등록 도구(tools/notice_intake.py --draft)는 `only=None`으로 모든 사업의 초안을 만든다 — 추출 내역(fields)·시트(sheet)·
  찾지 못한 인용문(missing)을 등록 작업의 출발점으로 쓴다(판정에는 쓰지 않음).
"""
import os
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_TOOLS = str(Path(__file__).resolve().parent.parent / "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import sheet_extract as X  # noqa: E402
import source_verify as sv  # noqa: E402
import templates as T  # noqa: E402
from rule_data import build_notice  # noqa: E402
from rule_engine import evaluate  # noqa: E402

# 자동 판정 공개 사업. 뒤의 3종(행복주택·SH 신혼·미리내집·SH 장기미임대)은 2026-11-01 사용자 결정으로 공개 — 등록 공고 17건을 처음 보는
# 공고처럼 다시 분석해 비교했을 때 위험 0(행복주택은 새 공고 N27·N28 포함). 1순위 지역만 모집하는 공고(지역 조항)는 계속 판정하지 않는다.
PASSING = ("lh.youth_rental", "lh.newlywed_rental", "lh.deundeun", "sh.jeonse", "sh.jeonse2",
           "lh.happy_housing", "sh.newlywed", "sh.vacant",
           "lh.public_rental",     # G4(2026-11-01): 처음 보는 공고 5건 위험 0 — 당시 공개 기준(3건) 충족
           # 2026-11-02 사용자 결정: 판정 틀이 있는 사업은 처음 보는 공고 수와 관계없이 모두 공개한다(당시 기준 '3건'은 폐지).
           # 2026-11-14 원칙: 처음 보는 공고 비교·독립 검증은 검증 상태(src/verification.py)를 올리는 절차 — 공개 조건이 아니다.
           # 안전장치(변형 공고 차단·보류 조건·조항 장부·기준표 연도·위험 시 자동 강등)는 그대로다.
           "lh.national_rental", "lh.permanent_rental", "lh.integrated_rental",
           "lh.newlywed_town_sale", "lh.public_sale", "sh.land_sale",
           "sh.national_rental", "sh.permanent_rental", "lh.elderly_welfare", "sh.multichild_rental", "lh.integrated_job", "sh.happy_housing",
           "sh.youth_rental",   # SH 청년 매입임대(2026-11-14 묶음 D — 2026년 1차로 만든 틀 — 2025년 2차 얼린 초안은 막혀 처음 보는 공고 검증은 다음 공고 때)
           "sh.hope_housing",   # SH 희망하우징 공공기숙사(2026-11-14 묶음 D — 2026년 2차로 만든 틀 — 3차 잔여세대는 대학 요건이 달라 막힘, 검증은 다음 일반 모집 때)
           "sh.youth_safe",     # SH 청년안심주택 공공임대(2026-11-14 묶음 D — 2026년 1차로 만든 틀 — 2025년 3차 얼린 초안은 막혀 처음 보는 공고 검증은 다음 공고 때)
           "lh.share_sale",    # G6(2026-11-03): LH 나눔형 — 2024.1. 사전청약 기준(같은 금액·비율 문구의 공고만 판정)
           "lh.select_rental")  # G7(2026-11-03): LH 선택형 공공임대 — 같은 원칙   # G5(2026-11-03): SH 국민·영구임대 — 공고 1건씩으로 만든 틀(같은 원칙으로 공개)
OK, UNSUPPORTED, BLOCKED, UNREADABLE = "ok", "unsupported", "blocked", "unreadable"
DRAFT_ID = "DRAFT"
UPLOAD_NAME = "upload.pdf"
NOTE = "검증 전 초안 — 자동으로 읽은 공고입니다. 신청 전 원문을 확인하세요."


def unsupported_reason(program: Optional[str]) -> str:
    """판정하지 않는 사업의 안내 — 분양도 일부(LH 공공분양·나눔형·선택형 등)는 판정하므로 사업 이름만 알리고, 지원 사업 목록은
    화면이 함께 보여 준다(api /upload supported_programs)."""
    import notice_candidates as nc
    if not program:
        return "공고문에서 사업 유형을 알아보지 못했습니다."
    if nc.is_sale(program):
        return f"이 분양 공고({program})는 아직 자동 판정을 지원하지 않습니다(판정 틀을 만드는 대로 차례로 추가합니다)."
    return f"이 사업({program})은 아직 자동 판정을 지원하지 않습니다(판정 틀을 만드는 대로 차례로 추가합니다)."


def _program_name(ext: Dict) -> Optional[str]:
    """미지원 안내에 쓸 사업 이름 — 판정 틀이 없어도 사업을 알아봤으면 기관과 함께 알린다(예 'SH 매입임대주택')."""
    program, issuer = ext["program"], ext.get("issuer")
    if not program or not issuer or program.startswith(issuer):
        return program
    return f"{issuer} {program}"


def passing_programs() -> List[str]:
    """자동 판정하는 사업(PASSING 템플릿)의 화면 이름 — 판정할 수 없는 공고를 올린 사용자에게 무엇을 지원하는지 알린다."""
    out = []
    for t in PASSING:
        d = T.TEMPLATES[t]
        out.append(d["program"] if d["program"].startswith(d["issuer"]) else f"{d['issuer']} {d['program']}")
    return out


@dataclass
class Draft:
    status: str
    reason: str = ""
    template: Optional[str] = None
    program: Optional[str] = None
    announcement_date: Optional[str] = None
    notice: object = None                                  # NoticeRuleSet(초안) — status == ok일 때
    held_conditions: Dict[str, set] = field(default_factory=dict)   # 계층 → 보류 대상 최상위 조건 ID
    stale: List[str] = field(default_factory=list)          # 기준표 연도가 다른 조건
    restrictions: List[tuple] = field(default_factory=list)  # 템플릿에 없는 제한 문구 (쪽, 문구)
    held_fields: List[str] = field(default_factory=list)
    fields: Dict = field(default_factory=dict)              # 추출 내역(공고일 + 빈칸별 status·value·page·quote·how)
    sheet: Optional[Dict] = None                            # 파라미터 시트 초안(보류 빈칸은 자리표시 값)
    missing: List[str] = field(default_factory=list)        # 원문에서 찾지 못한 인용문(기준표 연도 포함) — 그 조건은 보류
    doc: Optional[Dict] = None                              # 초안 규칙 문서(JSON) — 만들 수 있었을 때
    unclassified: List[tuple] = field(default_factory=list)  # 조항 장부의 미분류 문장 (쪽, 문장) — 규칙이 모르는 조건일 수 있음(v3 ②)
    first_come: bool = False                                 # 표지에 '선착순' — 판정하지 않고 확인 필요(2026-11-15, grading.judge)
    relaxed: str = ""                                        # 입주자격 완화 공고의 사유(쪽·문구) — 확인 필요(2026-11-15, grading.judge)
    facts: Dict[str, int] = field(default_factory=dict)       # 추가 확인 사실(src/extra_facts) → 원문 쪽 — 그 사실을 묻는 공고(2026-12-02)
    resolved: List = field(default_factory=list)             # R-③ 해소로 미분류에서 뺀 문장(clause_resolution.Resolved) — 스냅샷에 넣지 않음(읽을 때 반영)
    fact_lines: List[tuple] = field(default_factory=list)    # 두 판정자가 같은 추가 확인 사실에 연결한 미분류 문장 (쪽, 문장, 사실) — 그 질문이 걸리는 계층에서만 미분류에서 뺀다(12-03)
    widening: List[tuple] = field(default_factory=list)      # 두 판정자가 '넓힘'으로 본 새 조건 (쪽, 문장) — '지원 가능'은 막지 않고 지원 불가·정보 부족에만 확인 필요(12-03, 읽을 때 반영)


FIELD_KEYS = {"status", "value", "page", "quote", "how"}


def field_rows(fields: Dict, prefix: str = "") -> List[Tuple[str, Dict]]:
    """추출 내역(중첩 dict)을 (빈칸 경로, 내역) 목록으로 편다 — 예: ("dates.marriage", {status, value, page, …})."""
    out = []
    for k, v in fields.items():
        if isinstance(v, dict) and set(v) == FIELD_KEYS:
            out.append((prefix + k, v))
        elif isinstance(v, dict):
            out += field_rows(v, prefix + k + ".")
    return out


def _siblings_except(exclude: str = ""):
    def f(template):
        return [T.gold_sheet(n) for n in T.sheet_ids() if n != exclude and T.gold_sheet(n)["template"] == template]
    return f


_siblings = _siblings_except()


def make_draft(data: bytes, only=PASSING, pages: Optional[List[str]] = None, exclude: str = "", slot=None) -> Draft:
    """only: 초안을 만들 템플릿(None = 전부 — 등록 도구용). pages: 이미 읽은 쪽 텍스트(없으면 data에서 읽는다).
    exclude: 형제에서 뺄 등록 공고(평가 — 등록 공고를 '처음 보는 공고'처럼 만들 때. 실제 사용에서는 비움).
    slot: LLM 슬롯(tools/llm_slot.py) — PC 보강 작업기(tools/worker.py)만 넘긴다. 결정론이 못 채운 빈칸만 묻고, 낸 값은 같은
    검증(원문 대조·주제 일치)을 통과해야 쓴다. 화면·API는 넘기지 않는다(판정 경로에 LLM 없음)."""
    if pages is None:
        try:
            pages = sv.extract_pages_bytes(data, label="<초안>", cache=False)
        except ValueError as e:
            return Draft(UNREADABLE, str(e))
    if not any(p.strip() for p in pages):
        return Draft(UNREADABLE, "글자를 읽을 수 없는 PDF입니다(스캔 이미지일 수 있음).")
    llm = X.LLM(slot, _raw_pages(data)) if slot is not None else None
    ext = X.extract(pages, _siblings_except(exclude), llm)
    ann = ext["announcement_date"].value if ext["announcement_date"].status == X.FILLED else None
    rep = X.field_report(ext)
    base = dict(template=ext["template"], program=ext["program"], announcement_date=ann,
                fields={"announcement_date": rep["announcement_date"], **rep["fields"]})
    if not ext["template"] or (only is not None and ext["template"] not in only):
        return Draft(UNSUPPORTED, unsupported_reason(_program_name(ext)), **base)
    fd, tmp = tempfile.mkstemp(suffix=".pdf")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        g = X.gate(ext, Path(tmp), pages, DRAFT_ID, llm)
        if g["doc"]:
            g["doc"]["source"]["document"] = UPLOAD_NAME   # 임시 파일 이름 대신 — 같은 원문이면 같은 초안(저장·비교)
        unclassified = _unclassified(Path(tmp), g["doc"], ext["template"], exclude) if g["doc"] else []
    finally:
        os.remove(tmp)
    base.update(held_fields=g["held"], missing=g["missing"], stale=g["stale"], restrictions=g["restrictions"],
                sheet=X.to_sheet(ext, DRAFT_ID), doc=g["doc"], unclassified=unclassified)
    base["relaxed"] = g.get("relaxed") or ""
    if g["blocked"] or g["critical_held"]:
        reason = g["blocked"] or base["relaxed"] or "판정에 꼭 필요한 값을 원문에서 확인하지 못했습니다: " + \
            ", ".join(X.field_label(ext["template"], p) for p in g["critical_held"])
        return Draft(BLOCKED, reason, **base)
    base["doc"] = dict(g["doc"], title=f"{ext['program']} (검증 전 초안)")
    notice = build_notice(base["doc"])
    ids = X.held_condition_ids(base["doc"], g["missing"])
    held = {layer: X.affected_conditions(ls.conditions, ids) for layer, ls in notice.layers.items()}
    import extra_facts
    return Draft(OK, "", notice=notice, held_conditions=held, first_come=_first_come(pages), facts=extra_facts.find(pages), **base)


def _first_come(pages: List[str]) -> bool:
    """표지 제목 영역에 '선착순' 모집 — 흥신소와 같은 기준(live_notices.FIRST_COME, 2026-11-15)."""
    from live_notices import FIRST_COME, FIRST_COME_HEAD
    return bool(pages) and bool(FIRST_COME.search(pages[0][:FIRST_COME_HEAD]))


def _raw_pages(data: bytes) -> List[str]:
    """LLM에게 보여 줄 쪽 텍스트(띄어쓰기 유지)."""
    import llm_slot as L
    fd, tmp = tempfile.mkstemp(suffix=".pdf")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        return L.raw_pages(tmp)
    finally:
        os.remove(tmp)


def _unclassified(pdf: Path, doc: Dict, template: Optional[str], exclude: str = "") -> List[tuple]:
    """조항 장부(v3 ②): 규칙 근거·형제 공고·무관 범주 어디에도 없는 조건형 문장 (쪽, 문장)."""
    import clause_ledger as CL
    rows = CL.ledger_for_draft(pdf, doc, CL.template_siblings(template, exclude), exclude)
    return [(p, u) for p, u, label in rows if label == CL.UNCLASSIFIED]


def evaluate_draft(d: Draft, profile, layer: str):
    """초안 규칙으로 판정 → (엔진 결과, 안내). 판정은 엔진 그대로, 그 사용자의 결론이 확실하지 않은 값·문장에 따라 갈리면
    '수동 확인'으로 낮춘 결과(verdict만 바꾼 복사본)와 원문에서 확인할 곳(grading.judge)."""
    import grading
    r, checks = grading.judge(d, profile, layer)
    return r, [NOTE] + [c.text for c in checks]


def judge(d: Draft, profile, layer: str) -> Tuple[str, List[str]]:
    """초안 규칙으로 판정 → (판정, 안내)."""
    r, notes = evaluate_draft(d, profile, layer)
    return r.verdict, notes


# ------------------------------------------------------------------ 초안 스냅샷(B2 — 등록 전에 얼려 두고 등록 후 판정과 비교)
SNAPSHOT_FORMAT = "draft-snapshot/1"


def to_snapshot(d: Draft, sha256: str, source: str = "", created: str = "") -> Dict:
    """초안을 파일로 얼린다 — 규칙 문서와 함께 판정을 낮추는 데 쓰는 보류 조건·제한 문구까지(evaluate_draft를 그대로 재현).
    판정할 수 없는 초안도 이유와 함께 남긴다(그 공고는 '초안 판정 없음'으로 비교된다)."""
    return {"format": SNAPSHOT_FORMAT, "sha256": sha256, "file": source, "created": created,
            "status": d.status, "reason": d.reason, "template": d.template, "program": d.program,
            "announcement_date": d.announcement_date, "held_fields": d.held_fields,
            "held_conditions": {layer: sorted(ids) for layer, ids in d.held_conditions.items()},
            "restrictions": [list(r) for r in d.restrictions], "stale": d.stale, "missing": d.missing, "doc": d.doc,
            "unclassified": [list(u) for u in d.unclassified], "first_come": d.first_come, "relaxed": d.relaxed,
            "facts": dict(d.facts)}


def from_snapshot(s: Dict) -> Draft:
    if s.get("format") != SNAPSHOT_FORMAT:
        raise ValueError(f"초안 스냅샷 형식이 아닙니다(format={s.get('format')!r})")
    return Draft(s["status"], s["reason"], template=s["template"], program=s["program"],
                 announcement_date=s["announcement_date"],
                 notice=build_notice(s["doc"]) if s["status"] == OK else None,
                 held_conditions={layer: set(ids) for layer, ids in s["held_conditions"].items()},
                 stale=s["stale"], restrictions=[tuple(r) for r in s["restrictions"]], held_fields=s["held_fields"],
                 missing=s["missing"], doc=s["doc"], unclassified=[tuple(u) for u in s.get("unclassified", [])],
                 first_come=bool(s.get("first_come")), relaxed=s.get("relaxed") or "",
                 facts={k: int(v) for k, v in (s.get("facts") or {}).items()})
