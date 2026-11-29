# -*- coding: utf-8 -*-
"""judge_context.py — 미분류 문장 판정에 함께 보여 줄 문맥(R-③ 판정 대기열, 2026-11-30 사용자 결정 (2)).

시험 ④(운영 DB 실제 공고 13건·44문장)에서 같은 판정자가 문장만 보고 판정하면 헛경보 16, 쪽 문맥을 함께 보면 0이었다(보류 17→7계층).
판정 지침 2판 ⓑ·ⓔ(docs/r3-judge-guideline.md)가 요구하는 것을 모은다 — **표시만**: 판정 규칙·저장 형식·sentence_id는 바꾸지 않는다.

- page_context: 문장이 있는 쪽 전체 글 + 추정 절 제목(쪽 안 또는 앞 쪽들에서 가장 가까운 'II.'·'4.' 같은 번호 머리)
  + 앞 쪽 끝(문장이 쪽 첫머리이거나 절 제목이 앞 쪽에 있을 때).
- basis: 판정 틀이 '어떻게 세는지'(2판 ⓑ 산정 기본값) — 계층별 조건 목록, 주택·소득·자산을 누구 기준으로 세는지(input_scope),
  조건에 든 원문 리터럴 날짜, 엔진의 공통 산정 방식, 그리고 화면 '확인하지 않은 것'·입력 안내의 전국 공통 예외(지침 e)·f) 판정용).

쪽 글은 source_verify가 정규화한 글(공백 없음, NFKC — 'Ⅱ'는 'II', '①'은 '1')이다. 개인정보 없음 — 공고 원문과 판정 틀만.
"""
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import source_verify as sv

HEAD_CHARS = 200          # 문장이 쪽 앞 이만큼(정규화 글자) 안에서 시작하면 '쪽 첫머리' — 앞 쪽 끝을 함께 보인다
PREV_TAIL = 1500          # 함께 보일 앞 쪽 끝 글자 수
HEADING_LOOKBACK = 3      # 절 제목을 찾아 거슬러 올라갈 앞 쪽 수
# 절 머리 세 가지(정규화 글 — 'Ⅱ'는 'II'): 장 'II.신청자격', 번호 '4.신청자격', 네모 '■무주택세대구성원'. 앞이 숫자·영문·마침표·쉼표가
# 아니고(날짜 '2026.06.10.'·금액·소수 제외) 뒤가 한글·괄호. 본문 속 참조('II.신청기준의…')·목록 번호('1.건물등기부등본')도 걸릴 수 있어
# '추정'으로만 보이고 쪽 전체를 함께 보인다.
HEADINGS = (("장", re.compile(r"(?<![0-9A-Za-z.,·\-~])[IVX]{1,4}\.(?=[가-힣\[<(「【])")),
            ("번호", re.compile(r"(?<![0-9A-Za-z.,·\-~])\d{1,2}\.(?=[가-힣\[<(「【])")),
            ("네모", re.compile(r"■(?=[가-힣\[<(「【])")))
HEADING_STOP = re.compile(r"[•■□○◦▶●※\-㉮㉯㉰*]|\d\)|\(\d|[가-힣]\)")
HEADING_CHARS = 30

# 화면 '확인하지 않은 것'(web/src/components/ResultView.tsx NOT_CHECKED와 같은 목록 — tests/test_judge_context.py가 대조)
NOT_CHECKED = (
    "공통 결격사유(과거 공공임대 불법 양도·전대 이력, 부정당첨, 1세대 중복 신청, 다른 공고와의 중복 신청·당첨 등)",
    "현재 공공임대주택에 사는 세대의 계약자·배우자 신청 제한(중복 입주 — 세대 분리 등 예외는 공고마다 다름)",
    "국적·외국인 세대 등 공통 신청 제한, 주민등록 말소·거주불명",
    "분양 공통 청약 제한(사전청약 당첨자 제한, 재당첨 제한 기간 등 — 판정 틀에 넣은 조건은 판정함)",
    "공고별 세대구성원·소득·자산 산정 특례(예: 형제자매 세대원 포함, 특정 소득 산정 방식)",
    "순위·배점·추첨과 당첨 여부",
    "서류 심사 — 입력하신 값과 실제 증빙(소득·자산 조회 결과)의 차이",
)
# 엔진이 모든 판정 틀에 같게 쓰는 산정 방식(2판 ⓑ — 문장이 이것을 다시 적으면 d), 바꾸면 3))
ENGINE_DEFAULTS = (
    "나이: 공고일 기준 만 나이",
    "혼인기간 N년 이내: 공고일에서 N년 전 날짜 이후 혼인신고(당일 포함). 자녀 N세 이하: 공고일에 만 N+1세가 되지 않음(공고일 N+1년 전 다음 날 이후 출생)",
    "출생자녀 가산: 2023.3.28. 이후 출생(입양·태아 포함) 자녀가 1명이라도 있으면 그 전 기존 미성년(공고일 기준 만 19세 미만) 자녀도 합산, "
    "최대 2명 — 세대별 주민등록표 등재 자녀만",
    "대학생: 재학 중·다음 학기 입학·복학 예정, 또는 졸업·중퇴 2년 이내(취업준비생)",
    "순위 지역: 1순위 등 지역 요건은 본인(필요하면 배우자·소득 근거지) 거주지로만 판정 — 판정 틀 목록 밖 지역 표현은 수동 확인",
    "소득·자산 기준액: 판정 틀이 가리키는 기준표(도시근로자 월평균소득·자산 기준)의 가구원수 행",
)
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class PageContext:
    page: int
    page_text: Optional[str]          # 그 쪽 전체(정규화) — PDF가 없으면 None
    found: bool                       # 쪽 글에서 문장 위치를 찾았는가
    heading: str = ""                 # 추정 절 머리 '장 › 번호 › 네모'('' = 못 찾음, 다른 쪽이면 (p.N))
    heading_page: Optional[int] = None   # 가장 가까운 머리의 쪽
    prev_page_tail: Optional[str] = None
    note: str = ""


def _last(rx, text: str, end: int):
    hit = None
    for m in rx.finditer(text, 0, end):
        hit = m
    return hit


def _cut(text: str, start: int) -> str:
    s = text[start:start + HEADING_CHARS + 6]
    stop = HEADING_STOP.search(s, 2)
    s = s[:stop.start()] if stop else s
    return s if len(s) <= HEADING_CHARS else s[:HEADING_CHARS] + "…"


def headings(pages: Sequence[str], page: int, pos: int) -> List[Tuple[str, str, int, int]]:
    """문장 위치(page, pos) 앞에서 가장 가까운 장·번호·네모 머리 — [(종류, 머리 글, 쪽, 위치)], 장 → 번호 → 네모 순서."""
    out = []
    for kind, rx in HEADINGS:
        for p in range(page, max(0, page - 1 - HEADING_LOOKBACK), -1):
            text = pages[p - 1]
            m = _last(rx, text, pos if p == page else len(text))
            if m:
                out.append((kind, _cut(text, m.start()), p, m.start()))
                break
    return out


def page_context(pages: Optional[Sequence[str]], page: int, sentence: str) -> PageContext:
    """문장 하나의 쪽 문맥. pages는 쪽별 정규화 글(sv.extract_pages_bytes) — 없으면 note만."""
    if not pages:
        return PageContext(page, None, False, note="보관된 PDF가 없습니다(보관 기간이 지났거나 LH·SH 공고가 아님) — 원문에서 확인")
    if not 1 <= page <= len(pages):
        return PageContext(page, None, False, note=f"쪽 번호가 PDF 범위({len(pages)}쪽) 밖입니다")
    text = pages[page - 1]
    want = sv.normalize(sentence)
    pos = -1
    for n in (40, 20, 10):
        if want[:n]:
            pos = text.find(want[:n])
            if pos >= 0:
                break
    found = pos >= 0
    heads = headings(pages, page, pos if found else 0)
    heading = " › ".join(h + (f"(p.{p})" if p != page else "") for _, h, p, _ in heads)
    nearest = max(heads, key=lambda x: (x[2], x[3]))[2] if heads else None      # 가장 가까운 머리의 쪽
    need_prev = page >= 2 and (not found or pos < HEAD_CHARS or (nearest is not None and nearest < page))
    return PageContext(page, text, found, heading, nearest,
                       pages[page - 2][-PREV_TAIL:] if need_prev else None,
                       "" if found else "쪽 글에서 문장 위치를 찾지 못했습니다(추출이 다름) — 쪽 전체를 보고 판단")


# ------------------------------------------------------------------ 판정 틀의 산정 기본값(2판 ⓑ)
def _dates(obj) -> List[str]:
    out = []
    if isinstance(obj, dict):
        for v in obj.values():
            out += _dates(v)
    elif isinstance(obj, list):
        for v in obj:
            out += _dates(v)
    elif isinstance(obj, str):
        out += DATE.findall(obj)
    return out


def _condition(c: Dict) -> Dict:
    src = c.get("source") or {}
    row = {"id": c.get("id"), "note": c.get("note"), "field": c.get("field"), "page": src.get("page")}
    dates = sorted(set(_dates(c.get("check"))))
    if dates:
        row["dates"] = dates
    tracks = [{"id": t.get("id"), "label": t.get("label"), "conditions": [_condition(x) for x in t.get("conditions", []) if isinstance(x, dict)]}
              for t in (c.get("tracks") or []) if isinstance(t, dict)]
    if tracks:
        row["tracks"] = tracks
    return row


def _scopes(notice, layers) -> Dict[str, Dict[str, str]]:
    if notice is None:
        return {}
    import json
    import matcher
    labels = json.loads((matcher.RULES_DIR / "reference" / "input_scope.json").read_text(encoding="utf-8"))["scopes"]
    out = {}
    for lay in layers:
        try:
            rule = matcher.scope_for(notice, lay)
        except ValueError:
            continue
        out[lay] = {"주택": labels["home"].get(rule.get("home"), rule.get("home")),
                    "소득·자산": labels["income"].get(rule.get("income"), rule.get("income"))}
    return out


def basis(doc: Optional[Dict], notice=None) -> Dict:
    """판정 틀이 어떻게 세는지 — 판정자가 문장이 '다시 적은 것'(d)인지 '계산을 바꾼 것'(3)인지 가를 때 본다."""
    import form_spec
    layers = {}
    for lay, L in ((doc or {}).get("layers") or {}).items():
        conds = L.get("conditions") if isinstance(L, dict) else L
        layers[lay] = [_condition(c) for c in conds or [] if isinstance(c, dict)]
    return {
        "announcement_date": (doc or {}).get("announcement_date"),
        "layers": layers,
        "scope": _scopes(notice, list(layers)),
        "household": form_spec.HOUSEHOLD_HELP,
        "engine_defaults": list(ENGINE_DEFAULTS),
        "not_checked": list(NOT_CHECKED),
        "common_exceptions": {"무주택으로 보는 경우": [t for _, t in form_spec.OWNERSHIP_EXCEPTIONS],
                              "총자산에서 빼는 부동산": [t for _, t in form_spec.ASSET_EXCLUSIONS]},
    }


def render_basis(b: Dict) -> str:
    """basis를 사람이 읽는 글로(대기열 출력·운영자 화면)."""
    lines = [f"공고일 {b.get('announcement_date') or '?'}"]
    for lay, conds in b["layers"].items():
        sc = b["scope"].get(lay)
        lines.append(f"[{lay}]" + (f" 주택: {sc['주택']} / 소득·자산: {sc['소득·자산']}" if sc else ""))
        for c in conds:
            lines.append(f"  - {c['id']}: {c.get('note') or ''}" + (f" (날짜 {', '.join(c['dates'])})" if c.get("dates") else ""))
            for t in c.get("tracks", []):
                lines.append(f"    · {t.get('label') or t.get('id')}: " + " / ".join(x.get("note") or x["id"] for x in t["conditions"]))
    lines.append("가구원수: " + b["household"])
    lines += ["엔진 공통 산정: " + x for x in b["engine_defaults"]]
    lines += ["화면 '확인하지 않은 것': " + x for x in b["not_checked"]]
    for k, v in b["common_exceptions"].items():
        lines.append(f"입력 안내 전국 공통 예외 — {k}: " + " · ".join(v))
    return "\n".join(lines)


def render_context(c: PageContext) -> str:
    """쪽 문맥을 사람이 읽는 글로."""
    if c.page_text is None:
        return c.note
    out = [f"절 제목(추정): {c.heading or '못 찾음'}"]
    if c.note:
        out.append(c.note)
    if c.prev_page_tail:
        out.append(f"[p.{c.page - 1} 끝] …{c.prev_page_tail}")
    out.append(f"[p.{c.page} 전체] {c.page_text}")
    return "\n".join(out)
