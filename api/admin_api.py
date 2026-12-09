# -*- coding: utf-8 -*-
"""서비스 관리(관리자) API — 2026-12-08 사용자 결정. 화면은 web(로그인한 관리자에게만 메뉴 '서비스 관리').

기능은 셋만(부가 기능 최소화):
  ① 공고 현황   GET  /admin/notices      지금 모집 중인 공고마다 분석 상태(확정·대기·막힘·사업 멈춤·문장 판정 대기)
  ② 사업 판정   GET  /admin/programs     사업별 자동 판정 비교 결과·멈춤 여부
               POST /admin/programs/{template}/pause · /resume   멈춤·다시 켜기(store.set_demoted — 쓰는 것은 이것 하나)
  ③ 이용 집계   GET  /admin/usage        날짜별 업로드·판정 건수
               GET  /admin/members      회원 목록(이메일·가입일·마지막 로그인·저장한 조건 수 — 조건 내용은 열지 않음)·가입 집계

관리자 = 회원 로그인(Bearer) + 이메일이 환경변수 CCJ_ADMIN_EMAILS에 있음(src/accounts.is_admin_email). 관리자가 아니면(로그인 안 함 포함)
모든 /admin 경로가 같은 404 — 관리 기능이 있다는 것도 드러내지 않는다. 사업 멈춤·켜기는 기존 저장 함수를 그대로 써서 API의 다른 요청에도
바로 반영된다(멈춘 사업 목록은 요청마다 저장소에서 읽음 — api/main._paused). 판정 로직 없음.
"""
import logging
from datetime import date, datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException

router = APIRouter(prefix="/admin", include_in_schema=False)   # 공개 /openapi.json·/docs에도 싣지 않는다(404와 같은 이유)
log = logging.getLogger("ccj.admin")
NOT_FOUND = "없는 주소입니다."

STATE_LABEL = {
    "registered": "등록 공고",
    "confirmed": "확정 판정(이 공고문)",
    "paused": "사업 자동 판정 멈춤",
    "queued": "분석 대기",
    "no_pdf": "공고문 자동 수집 안 됨(올리면 판정)",
    "failed": "분석 오류",
    "blocked": "막힘",
    "unused": "분석됨(흥신소 미사용)",
    "unsupported": "판정 안 하는 사업",
}


def admin_user(authorization: Optional[str] = Header(None)) -> str:
    """관리자 회원 id — 아니면 404(로그인 안 함·토큰 만료·관리자 아님 모두 같게)."""
    from api import accounts_api as AA
    acc = AA.get_accounts()
    token = AA._token(authorization)
    if acc is None or not token:
        raise HTTPException(404, NOT_FOUND)
    try:
        uid = acc.user_of(token)
    except Exception:          # noqa: BLE001 — AccountError(401) 등: 관리자 경로에서는 모두 404
        raise HTTPException(404, NOT_FOUND) from None
    if not acc.is_admin(uid):
        raise HTTPException(404, NOT_FOUND)
    return uid


def _store():
    from store import get_store
    return get_store()


def _has_store(s) -> bool:
    """공유 저장소에 붙었나 — 없으면(시험·화면 점검·DB 장애) 읽기는 빈 결과 + store=false, 쓰기는 503."""
    from store import NullStore
    return type(s) is not NullStore and getattr(s, "available", True)


def _iso(v):
    return v.isoformat() if isinstance(v, (datetime, date)) else v


# ------------------------------------------------------------------ ② 사업 판정
def _programs(store) -> List[Dict]:
    import draft
    rows = {r["program"]: r for r in store.program_health()}
    out = []
    for t, name in zip(draft.PASSING, draft.passing_programs()):
        r = rows.get(t, {})
        out.append({"template": t, "name": name, "compared": r.get("compared", 0), "same": r.get("same", 0),
                    "cautious": r.get("cautious", 0), "danger": r.get("danger", 0),
                    "paused": bool(r.get("demoted_at")), "paused_at": _iso(r.get("demoted_at"))})
    return out


@router.get("/programs")
def programs(uid: str = Depends(admin_user)):
    s = _store()
    return {"store": _has_store(s), "items": _programs(s)}


def _set_paused(template: str, paused: bool, uid: str):
    import draft
    if template not in draft.PASSING:
        raise HTTPException(404, "없는 사업입니다.")
    store = _store()
    if not _has_store(store) or store.set_demoted(template, paused) is False:
        raise HTTPException(503, "공유 저장소에 접속할 수 없어 바꾸지 못했습니다.")
    log.warning("관리자 %s: 사업 %s 자동 판정 %s", uid, template, "멈춤" if paused else "다시 켬")   # 감사 기록(Render 로그) — 이메일 대신 회원 id
    return {"template": template, "paused": paused, "items": _programs(store)}


@router.post("/programs/{template}/pause")
def pause(template: str, uid: str = Depends(admin_user)):
    return _set_paused(template, True, uid)


@router.post("/programs/{template}/resume")
def resume(template: str, uid: str = Depends(admin_user)):
    return _set_paused(template, False, uid)


# ------------------------------------------------------------------ ① 공고 현황
def _pending_rounds(store) -> Dict[str, int]:
    """문장 판정 대기 공고(sha256 → 판정을 기다리는 미분류 문장 수). 읽지 못하면 빈 표(현황 표시만 빠짐)."""
    import clause_resolution as CR
    try:
        return {r["sha256"]: n for r, n, _done in CR.pending_rounds(store)}
    except Exception:          # noqa: BLE001
        log.exception("문장 판정 대기 계산 실패")
        return {}


@router.get("/notices")
def notices(uid: str = Depends(admin_user)):
    from api import main as M
    import find
    import live_notices as LN
    store = _store()
    rows, analyzed, ok = M._live_rows()
    peers = M._live["peers"]
    waiting = _pending_rounds(store)
    today = M._at(None).date()          # 한국 시간 오늘(흥신소와 같은 기준)
    items = []
    for r in LN.merge_duplicates([r for r in rows if find._is_open(r, today)]):
        auto = (r.get("detail_key") or {}).get("auto") or {}
        st = find.analysis_state(r)
        state, reason, grade, sha = st["state"], st.get("reason"), None, None
        if r.get("route") == "registered":
            state = "registered"
        elif r.get("route") == "unsupported":
            state = "unsupported"
        else:
            sha = find.match_analyzed(r, analyzed, peers)
            d = M._draft_for(sha) if sha else None
            if d is not None:
                paused = M._paused(d, store)
                state, reason = ("paused", paused) if paused else ("confirmed", None)
                grade = auto.get("grade") if auto.get("sha") == sha else None
        items.append({"title": r.get("title"), "issuer": r.get("issuer"), "program": r.get("program") or r.get("kind"),
                      "region": r.get("region"), "window_start": _iso(r.get("window_start")), "window_end": _iso(r.get("window_end")),
                      "state": state, "state_label": STATE_LABEL.get(state, state), "reason": reason, "grade": grade,
                      "judge_waiting": waiting.get(sha or auto.get("sha"), 0), "url": r.get("url")})
    counts: Dict[str, int] = {}
    for it in items:
        counts[it["state"]] = counts.get(it["state"], 0) + 1
    return {"store": _has_store(store), "ok": ok, "labels": STATE_LABEL, "counts": counts, "items": items}


# ------------------------------------------------------------------ ③ 이용 집계·회원
@router.get("/usage")
def usage(days: int = 14, uid: str = Depends(admin_user)):
    days, s = max(1, min(days, 90)), _store()
    return {"store": _has_store(s), "items": [{"day": _iso(u["day"]), "uploads": u["uploads"], "judged": u["judged"], "unjudged": u["unjudged"]}
                      for u in s.usage(days)]}


@router.get("/members")
def members(days: int = 14, uid: str = Depends(admin_user)):
    from api import accounts_api as AA
    return AA._acc().members(max(1, min(days, 90)))
