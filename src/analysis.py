# -*- coding: utf-8 -*-
"""analysis.py — 업로드한 미등록 공고의 자동 분석 + 공유 저장소(v3 ④). 화면·API가 부르는 입구.

    d = analyze(pdf_bytes, ident)     # 같은 원문·같은 엔진으로 분석한 결과가 저장소에 있으면 그것, 없으면 분석해 저장

- 저장소가 없거나 멈춰도 결과는 같다(그때마다 분석할 뿐) — 판정 경로가 DB에 기대지 않는다.
- 엔진 판(analysis_version): 분석에 쓰는 코드 파일과 형제 공고(정답 시트)의 해시. 코드나 등록 공고가 바뀌면 판이 바뀌어
  예전 분석을 쓰지 않는다(손으로 올리는 버전 번호 없음).
- 후속 작업: 결정론이 못 채운 값이 있으면 enhance(PC 작업기가 로컬 LLM으로 보강), 규칙이 모르는 문장·대상 아닌 LH·SH 사업이면
  review(운영자), 기준 연도가 바뀌어 기준표 금액이 원문에 없으면 reference(새 기준표 후보 검토). 작업을 넣을 때만 PDF를 잠시 둔다 — **LH·SH 공고로 식별된 것만**(개인 문서 보관 방지).
"""
import dataclasses
import hashlib
import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Optional, Tuple

import draft
import grading
from store import get_store

ROOT = Path(__file__).resolve().parent.parent
CODE = ("src/draft.py", "src/grading.py", "src/rule_data.py", "tools/sheet_extract.py", "tools/templates.py",
        "tools/clause_ledger.py", "src/pdf_tables.py", "src/extra_facts.py",
        # 템플릿 빌더(초안 규칙 문서를 만드는 생성 스크립트) — 빌더만 바뀌어도(예: 2026-12-03 영구임대 다목 트랙) 다시 분석되게
        "tools/gen_c1_notices.py", "tools/gen_c3_layers.py", "tools/gen_c5_housing_weak.py", "tools/gen_c4_lh.py",
        "tools/gen_c4_sh.py", "tools/gen_c5_jeonse.py", "tools/gen_c6_public.py",
        # 추출·빌더가 읽는 지역 표(2026-12-06 A안) — 지역 이름을 고치기만 해도 다시 분석되게(전에는 regions.json이 판 밖이었다)
        "rules/reference/regions.json", "rules/reference/cities.json")
KEEP_PDF = ("LH", "SH")


@lru_cache(maxsize=1)
def analysis_version() -> str:
    import templates as T
    h = hashlib.sha256()
    for f in CODE:
        h.update((ROOT / f).read_bytes().replace(b"\r\n", b"\n"))
    h.update(json.dumps([T.gold_sheet(n) for n in sorted(T.sheet_ids())], ensure_ascii=False, sort_keys=True,
                        default=str).encode("utf-8"))
    return "v3-" + h.hexdigest()[:12]


# 직전 판 분석으로 잇기(2026-12-03 사용자 결정): 분석 판이 바뀐 뒤 다시 분석되기 전까지(병합 직후 수집 작업과 하루 5번 수집마다 16건, PDF가 없는 업로드
# 공고는 다시 올릴 때까지) 그 공고의 가장 최근 분석(이전 판)을 임시로 쓴다 — 흥신소 확정 카드가 '예비'로 돌아가지 않게. 판정 근거
# (basis.analysis_version)에는 실제로 쓴 판이 남는다. 판 변경이 안전과 관련된 수정이면(예: 놓치던 조건을 새로 잡음) NO_STALE_BEFORE에
# 그 배포 시각을 적어, 그보다 먼저 만든 분석은 잇지 않게 한다(지금처럼 예비로 돌아감).
STALE_OK = True
# 2026-12-02 장부 수정판(3309d48 — 놓치던 새 조건을 더 잡음, 안전 관련) master 07:15 + 배포 여유 1시간 — 그 이전 분석은 잇지 않음(사용자 12-03)
NO_STALE_BEFORE: Optional[str] = "2026-12-02T08:15:00+09:00"   # ISO 시각 — 이보다 먼저 만든 분석은 잇지 않음(None = 모두 이음)
# 판정 틀별로 잇지 않음(2026-12-10 사용자 결정): 든든전세는 수도권 밖 공고를 판정 중지로 바꾼 판(sheet_extract.capital_area_block) — 그 전 판의
# 'ok' 분석에는 수도권 고정 틀로 판정한 비수도권 공고가 있어, 다시 분석될 때까지(흥신소·재판소 재업로드 모두) 잇지 않는다(예비·판정 없음으로).
# 틀 단위라 이후 판 변경 때도 든든전세는 잇지 않는다 — 재분석 몇 시간 동안 예비로 보이는 비용만 있다.
NO_STALE_TEMPLATES = frozenset({"lh.deundeun"})


def stale_usable(created_at, template: Optional[str]) -> bool:
    """이전 판 분석을 이어 써도 되는가(STALE_OK이고 NO_STALE_BEFORE 이후에 만든 것, 판정 틀이 있고 잇지 않는 틀이 아님).
    판정 틀을 모르면(None) 잇지 않는다 — 안전 쪽(검토 지적 12-10)."""
    if not STALE_OK or template is None or template in NO_STALE_TEMPLATES:
        return False
    if not NO_STALE_BEFORE:
        return True
    from datetime import datetime
    if created_at is None:
        return False
    at = created_at if isinstance(created_at, datetime) else datetime.fromisoformat(str(created_at))
    return at >= datetime.fromisoformat(NO_STALE_BEFORE)


def overall_grade(d: draft.Draft) -> Optional[str]:
    """공고 전체 등급 — 모든 계층이 자동 확정이면 auto, 하나라도 일부 확인이면 partial. 판정할 수 없는 초안이면 None."""
    if d.status != draft.OK:
        return None
    gs = grading.grades(d)
    return grading.AUTO if gs and all(g.grade == grading.AUTO for g in gs.values()) else grading.PARTIAL


def follow_up(d: draft.Draft, issuer: Optional[str]) -> Optional[Tuple[str, int]]:
    """(작업 종류, 우선순위) 또는 None. 우선순위가 클수록 먼저."""
    if issuer not in KEEP_PDF:
        return None
    if d.status == draft.OK and d.stale:
        return "reference", 8              # 기준 연도가 바뀐 공고 — LLM으로 풀 수 없고, 운영자가 새 기준표 후보를 검토(docs/09 §21)
    if d.status == draft.BLOCKED or (d.status == draft.OK and (d.missing or d.held_fields)):
        return "enhance", 10 if d.status == draft.BLOCKED else 5
    if d.status == draft.OK and overall_grade(d) == grading.PARTIAL:
        return "review", 3                 # 미분류 문장·새 제한 문구 — LLM으로 풀 수 없고 운영자가 분류
    if d.status == draft.UNSUPPORTED and d.program:
        return "review", 1                 # 아직 대상이 아닌 사업의 공고 — 사업 확장 후보
    return None


def pdf_title(data: bytes) -> Optional[str]:
    """PDF 첫 쪽 윗부분에서 공고 제목으로 보이는 줄('공고'·'모집'이 든 첫 줄) — 올린 공고를 흥신소 수집 공고와 잇는 데 쓴다(2026-11-14).
    읽지 못하면 None."""
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(data)
        text = doc[0].get_textpage().get_text_range() if len(doc) else ""
    except Exception:       # noqa: BLE001 — 제목은 보조 정보
        return None
    lines = [" ".join(x.split()) for x in text.splitlines() if x.strip()][:20]
    return next((x for x in lines if ("공고" in x or "모집" in x) and 6 <= len(x) <= 120), None)


def analyze(data: bytes, ident=None, store=None, title: Optional[str] = None, origin: str = "upload",
            source_url: Optional[str] = None) -> draft.Draft:
    """origin: upload(재판소에 올린 공고) / collect(수집 작업이 공식 API 주소로 받은 LH 공고 — title은 수집 목록의 공고명)."""
    store = store or get_store()
    sha = hashlib.sha256(data).hexdigest()
    version = analysis_version()
    snap = store.latest_analysis(sha, version)
    if snap is not None:
        try:
            return draft.from_snapshot(snap)
        except (KeyError, ValueError, TypeError):
            pass                            # 형식이 맞지 않는 저장본은 무시하고 다시 분석
    d = draft.make_draft(data)
    # 자동 분석이 사업을 못 알아봤어도 식별(notice_candidates — 사업 이름표가 더 넓다)이 알아본 사업이면 그 이름으로 안내
    known = getattr(ident, "program", None)
    if d.status == draft.UNSUPPORTED and not d.template and known:
        d = dataclasses.replace(d, program=known, reason=draft.unsupported_reason(known))
    issuer = getattr(ident, "issuer", None)
    store.save_notice(sha, issuer=issuer, program=d.program or getattr(ident, "program", None),
                      title=title or pdf_title(data), origin=origin, source_url=source_url,
                      announcement_date=d.announcement_date or getattr(ident, "announcement", None))
    store.save_analysis(sha, version, draft.to_snapshot(d, sha, created=datetime.now(timezone.utc).isoformat()),
                        overall_grade(d))
    job = follow_up(d, issuer)
    if job and store.put_pdf(sha, data):
        store.enqueue(sha, *job)
    return d
