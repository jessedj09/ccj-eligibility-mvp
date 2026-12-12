# -*- coding: utf-8 -*-
"""판정 API (D2b, v3 ④-2) — 화면과 같은 판정(evaluate·match_all·자동 분석)을 HTTP로 제공한다.

실행: pip install -r requirements-api.txt && uvicorn api.main:app --reload   (문서: http://127.0.0.1:8000/docs)
배포: Dockerfile(Render 등) — 같은 이미지를 어느 호스팅에서나.

- GET  /health                     상태 확인
- GET  /notices?at=…               공고 목록 + 계층 + 접수 상태(at: 기준 시각, 기본 지금·한국 시간)
- POST /upload                     공고문 PDF 올리기(multipart `file`) → 식별 + (미등록이면) 자동 분석 — 판정할 수 있으면 계층 목록
- GET  /form?layer=…&notice_id=…|sha256=…   그 공고·계층에서 묻는 입력 양식(src/form_spec.py) — 화면은 이대로 그린다
- POST /evaluate                   공고·계층 하나 판정 — {"notice_id" | "sha256"(올린 공고), "layer", "profile": HouseholdProfile 항목
                                   (age 대신 birth_date를 주면 공고일 기준 만 나이로)}
- GET  /match/form                 '내 조건으로 공고 찾기' 입력 양식(src/form_spec.py master_form — 항목 이름 'master.x'는 저장 파일의 master)
- POST /match                      전 공고 판정 — {"profile": 저장 파일 형식(ccj-profile/1), "at"?, "only_open"?}
                                   (+ 화면 3상태·접수 일정·조건 하나만 부족한 공고와 금액 한도)
- GET  /find/form                  흥신소 첫 화면 기본 자격조건 양식
- POST /find                       기본 조건 → 지금 모집 중인 LH·SH 공고 목록(확정·예비 판정 — src/find.py)
- POST /find/request-analysis      분석 전 공고의 분석 요청(익명 건수)
- POST /whatif                     시나리오(혼인신고·예비신혼·거주지 이전·세대 분리) 전후 비교 — src/whatif.py

판정 로직은 갖지 않는다(src/의 엔진·매처·자동 분석을 그대로 호출). 서버는 받은 프로필을 저장하지 않는다.
올린 PDF는 LH·SH 공고로 식별되고 후속 작업(보강·검토)이 필요할 때만 공유 저장소에 잠시 둔다(src/analysis.py).
설정(환경변수): DATABASE_URL(공유 저장소 — 없으면 저장 없이 동작), CCJ_AUTO_JUDGE_PUBLIC(미등록 공고 자동 판정 공개, 기본 꺼짐),
CCJ_CORS_ORIGINS(화면 주소, 쉼표로 여럿 — 기본 http://localhost:3000), CCJ_UPLOAD_PER_HOUR(접속자당 시간당 업로드 상한, 기본 0 = 제한 없음).
"""
import dataclasses
import hashlib
import logging
import os
import sys
import threading
import time
from collections import Counter, OrderedDict, deque
from contextvars import ContextVar
from functools import lru_cache
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from display_status import COMMON_NOTE, display_result  # noqa: E402
from explainability import explain  # noqa: E402
from matcher import match_all, missing_fields, missing_inputs  # noqa: E402
import notice_identify as ni  # noqa: E402
from notice_identify import REGISTERED, SAME_NOTICE_OTHER_FILE, UNREGISTERED, identify_pdf  # noqa: E402
from notices_data import ALL_NOTICES  # noqa: E402
from profile_io import ProfileFormatError, household_from_dict, master_from_dict  # noqa: E402
from rule_engine import evaluate, validate_profile  # noqa: E402
from schedule import CLOSED, KST, OPEN, UPCOMING, load_schedules, now_kst, statuses  # noqa: E402
from store import GENS_MISSING, UNKNOWN_DEMOTED, UNKNOWN_STOPPED, get_store  # noqa: E402
import whatif  # noqa: E402

app = FastAPI(title="공공임대 자격 판정 API", version="1",
              description="LH·SH 공고문 기반 결정론적 자격 판정. 신청 자격(필수요건)만 판정하며 순위·가점·당첨은 포함하지 않습니다.")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in os.environ.get(
    "CCJ_CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()], allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"])

# 안전 스위치 변경 번호(12-08 사용자 결정, docs/14 '변경 번호') — "위험을 줄이는 운영자 조치(되돌리기·사업 멈춤·예비 판정 멈춤)는 다음
# 요청부터 반영하고, 확인하지 못하면 보수적으로 판정한다." 요청마다 cache_gen 번호를 한 번(필요한 요청만) 읽고, 기억(해소 기록·판정 완료 표·
# 멈춘 사업·예비 멈춤 틀)은 번호가 같을 때만 쓴다. 번호를 먼저 읽고 기록을 읽으므로 옛 기록이 새 번호로 기억되지 않는다.
SAFETY_TTL = 600             # 안전망 — 번호와 상관없이 10분 지나면 다시 읽기(트리거가 빠진 경로 대비)
_req_gens: ContextVar[Optional[Dict[str, Any]]] = ContextVar("ccj_req_gens", default=None)
_gen_ms: "deque[float]" = deque(maxlen=500)   # 번호 질의 시간(ms) — /health/gens에 p50·p95
_rereads: Counter = Counter()                 # 기억을 버리고 다시 읽은 횟수(표별) — 판정자 실행 중 다시 읽기 측정


class _GenScope:
    """요청마다 번호 기억 자리 하나(ASGI) — 같은 요청 안의 공고·카드는 같은 번호를 쓴다(질의 1번)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        token = _req_gens.set({})
        try:
            await self.app(scope, receive, send)
        finally:
            _req_gens.reset(token)


app.add_middleware(_GenScope)


def _gens(s):
    """→ {표: 번호} | GENS_MISSING(번호 표 없음 — 시간 기준으로) | None(읽기 실패 — 보수적으로). 요청 안에서는 한 번만 읽는다."""
    memo = _req_gens.get()
    if memo is not None and memo.get("store") is s:
        return memo["gens"]
    t0 = time.perf_counter()
    got = s.cache_gens()
    if got is not GENS_MISSING:
        _gen_ms.append((time.perf_counter() - t0) * 1000)
    if got is None:
        _rereads["gens_failed"] += 1
    if memo is not None:
        memo.update(store=s, gens=got)
    return got


def _token(gens, *names):
    """기억 열쇠 — 번호가 있으면 그 표들의 번호(없는 행은 0), 번호 표가 없으면 None(시간 기준)."""
    return tuple(gens.get(n, 0) for n in names) if isinstance(gens, dict) else None


def _fresh(at, tok, cur, now, ttl_missing):
    """기억을 써도 되나 — 열쇠가 같고, 번호가 있으면 안전망(SAFETY_TTL) 안, 없으면 예전 시간 제한 안."""
    return at is not None and tok == cur and now - at < (SAFETY_TTL if cur is not None else ttl_missing)


from api.accounts_api import router as accounts_router  # noqa: E402 — 회원가입·로그인·내 조건(2026-11-03)
app.include_router(accounts_router)
from api.admin_api import router as admin_router  # noqa: E402 — 서비스 관리(관리자, 2026-12-08)
app.include_router(admin_router)

PUBLIC_ENV = "CCJ_AUTO_JUDGE_PUBLIC"
MAX_UPLOAD = 20 * 1024 * 1024
# 업로드 횟수 제한(C9) — 같은 접속자(IP) 기준 한 시간에 UPLOAD_PER_HOUR건. **기본 0 = 제한 없음**(2026-11-01 사용자 결정 — 필요해지면
# 환경변수로 켠다). IP는 이 프로세스 메모리에만 잠깐 두고(해시) 저장하지 않는다 — 재시작하면 사라진다.
UPLOAD_PER_HOUR = int(os.environ.get("CCJ_UPLOAD_PER_HOUR", "0"))
_uploads: Dict[str, list] = {}
_uploads_lock = threading.Lock()
KEEP_DRAFTS = 64          # 올린 공고의 분석 결과를 프로세스에 둘 개수(저장소가 없어도 올린 뒤 판정할 수 있게)
_drafts: "OrderedDict[str, object]" = OrderedDict()
_drafts_lock = threading.Lock()


class EvaluateRequest(BaseModel):
    notice_id: Optional[str] = None
    sha256: Optional[str] = None       # /upload로 올려 자동 분석한 공고
    layer: str
    profile: Dict[str, Any]
    facts: Optional[Dict[str, Optional[bool]]] = None   # 추가 확인 사실(src/extra_facts) — 답 없음·null = 모름


class MatchRequest(BaseModel):
    profile: Dict[str, Any]
    at: Optional[datetime] = None
    only_open: bool = False


SCENARIOS = {"marry": "혼인신고를 하면", "prenuptial": "예비신혼부부로 신청하면", "move": "거주지를 옮기면",
             "separate": "세대를 분리하면"}


class WhatIfRequest(MatchRequest):
    scenario: str                              # SCENARIOS의 키
    marriage_date: Optional[date] = None       # marry — 없으면 오늘(한국 시간)
    spouse_income: Optional[int] = None        # marry·prenuptial — 배우자 소득·자산·자동차(모르면 null)
    spouse_assets: Optional[int] = None
    spouse_car: Optional[int] = None
    spouse_has_home: bool = False
    dual_income: bool = False
    region: Optional[str] = None               # move — 옮길 거주지(지역 표준 이름)


def _at(at: Optional[datetime]) -> datetime:
    if at is None:
        return now_kst()
    return at if at.tzinfo else at.replace(tzinfo=KST)


def _status_json(s) -> Dict[str, Any]:
    w = s.window
    return {"code": s.code, "text": s.text, "applicable": s.applicable,
            "window": None if w is None else {"label": w.label, "start": w.start.isoformat(), "end": w.end.isoformat()}}


def _explanation_json(exp) -> Dict[str, Any]:
    return dataclasses.asdict(exp)


@app.get("/health")
def health():
    return {"status": "ok", "notices": len(ALL_NOTICES)}


def _pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 1) if xs else None


@app.get("/health/gens")
def health_gens():
    """변경 번호 확인(운영 세션 점검용 — 화면은 부르지 않는다: /health는 서버 깨우기라 DB를 건드리지 않게 둠). 표별 번호·바뀐 시각,
    이 질의 시간, 이 프로세스의 번호 질의 시간 p50·p95, 기억을 버리고 다시 읽은 횟수."""
    s = get_store()
    t0 = time.perf_counter()
    got = s.cache_gens(detail=True)
    ms = round((time.perf_counter() - t0) * 1000, 1)
    state = "failed" if got is None else "missing" if got is GENS_MISSING else "ok"
    recent = list(_gen_ms)
    return {"state": state, "gens": got if state == "ok" else None, "ms": ms,
            "query_ms": {"n": len(recent), "p50": _pct(recent, 0.5), "p95": _pct(recent, 0.95)}, "rereads": dict(_rereads)}


@app.get("/notices")
def notices(at: Optional[datetime] = None):
    at = _at(at)
    stat = statuses(list(ALL_NOTICES), at)
    sched = load_schedules()
    return {"at": at.isoformat(), "notices": [
        {"notice_id": nid, "title": n.title, "issuer": n.meta.get("issuer"), "program": n.meta.get("program"),
         "announcement_date": n.announcement_date.isoformat(), "layers": list(n.layers),
         "schedule": _status_json(stat[nid]), "schedule_note": sched[nid].note if nid in sched else None}
        for nid, n in ALL_NOTICES.items()]}


def auto_public() -> bool:
    """미등록 공고 자동 판정(v3)을 공개했는가 — 화면(operator_mode.auto_judge_public)과 같은 환경변수, 기본 꺼짐."""
    return os.environ.get(PUBLIC_ENV, "").strip().lower() in ("1", "true", "yes", "on")


def _remember(sha: str, d) -> None:
    with _drafts_lock:
        _drafts[sha] = d
        _drafts.move_to_end(sha)
        while len(_drafts) > KEEP_DRAFTS:
            _drafts.popitem(last=False)


def _draft_for(sha: str):
    """올린 공고의 분석 결과(R-③ 공고 단위 해소를 반영한 것) — 분석은 이 프로세스에 있으면 그것, 없으면 공유 저장소(같은 엔진 판)."""
    d = _analysis_for(sha)
    return None if d is None else _with_resolutions(d, sha)


def _analysis_for(sha: str):
    with _drafts_lock:
        if sha in _drafts:
            return _drafts[sha]
    import analysis
    import draft
    snap = get_store().latest_analysis(sha, analysis.analysis_version())
    if snap is None:
        return _stale_analysis(sha)
    d = draft.from_snapshot(snap)
    _remember(sha, d)
    _used_version.pop(sha, None)
    return d


STALE_TTL = 300              # 이전 판 분석을 프로세스에 두는 시간(초) — 다시 분석되면 이 안에 새 판으로 바뀐다
_stale: Dict[str, Any] = {}
_used_version: Dict[str, str] = {}   # 이전 판 분석으로 판정한 공고 → 그 판(판정 근거 basis에 남김)


def _stale_analysis(sha: str):
    """직전 판 분석으로 잇기(analysis.STALE_OK, 2026-12-03 사용자 결정) — 지금 판 분석이 아직 없으면 가장 최근 분석을 임시로 쓴다.
    프로세스 기억(_drafts)에는 넣지 않는다(다시 분석되면 바로 새 판을 쓰게) — 짧게(STALE_TTL)만 둔다."""
    import analysis
    import draft
    if not analysis.STALE_OK:
        return None
    now = time.monotonic()
    hit = _stale.get(sha)
    if hit is not None and now - hit[0] < STALE_TTL:
        return hit[1]
    got = get_store().latest_analysis_any(sha)
    d = None
    if got is not None and analysis.stale_usable(got[2], (got[0] or {}).get("template")):
        try:
            d = draft.from_snapshot(got[0])
            _used_version[sha] = got[1]
        except (KeyError, TypeError, ValueError):    # 예전 스냅샷 형식이 맞지 않으면 잇지 않는다(예비 판정으로)
            d = None
    _stale[sha] = (now, d)
    return d


RESOLUTION_TTL = 60          # 해소 기록을 다시 읽는 간격(초) — 새 판정·취소가 늦어도 1분 안에 모든 사용자에게 반영
_resolutions: Dict[str, Any] = {}

# 판정 완료 표(judge_rounds)는 프로세스 공용으로 1분에 한 번만 읽는다(12-06 판정 기록 정리 ②, 사용자 결정 최종안) — 공고마다 읽던 표 전체·
# 완료 판정자 질의를 없애 공고마다 DB 질의 1번(해소 기록). 표 내용이 바뀌면(판정 완료·보충 판정·되돌리기) 판 번호를 올려 모든 공고의 해소 기록
# 묶음을 다음 요청에 다시 읽는다 — 다른 공고의 판정 완료로 문장 사전이 바뀌는 경우까지(표와 기록이 어긋난 채 쓰이지 않게). 남는 어긋남은
# '기록은 새것·완료 표시는 옛것'(최대 1분)뿐인데, 판정자가 기록 뒤 완료를 남기는 사이 지금도 생기는 상태와 같다(apply가 보류 쪽으로 다룸).
ROUNDS_TTL = 60              # 공용 표를 다시 읽는 간격(초)
ROUNDS_RETRY = 10            # 읽기 실패 뒤 다시 시도까지(초) — 그동안 직전 표를 쓴다
ROUNDS_WARN = 20_000         # 표가 이보다 크면 '필요한 공고만 읽기'(sha 목록으로 좁혀 읽기) 전환 검토
_rounds_lock = threading.Lock()
_rounds: Dict[str, Any] = {"store": None, "at": None, "ttl": ROUNDS_TTL, "data": None, "gen": 0, "tok": None}
_ASK = object()


def _shared_rounds(s, gens=_ASK):
    """공용 판정 완료 표 → (표, 판 번호). 변경 번호가 있으면 judge_rounds 번호가 같고 안전망 안일 때만 기억을 쓰고, 읽기 실패면 (None, 판)
    — 기억하지 않음(부르는 쪽은 해소 기록 없이 = 보류 쪽). 번호 표가 없으면(GENS_MISSING) 예전 방식: ROUNDS_TTL마다 읽고, 실패면 직전 표를
    지키며 ROUNDS_RETRY 뒤 다시 시도(직전 표가 없으면 빈 표). 저장소가 바뀌면(시험 등) 다시 읽고 판 번호를 올린다. 잠금 안에서 읽어 옛 표가
    새 표를 덮지 않는다."""
    if gens is _ASK:
        gens = _gens(s)
    cur = _token(gens, "judge_rounds")
    with _rounds_lock:
        c, now = _rounds, time.monotonic()
        same = c["store"] is s
        if same and c["at"] is not None and c["tok"] == cur and now - c["at"] < (SAFETY_TTL if cur is not None else c["ttl"]):
            return c["data"], c["gen"]
        _rereads["judge_rounds"] += 1
        got = s.judge_rounds_or_none()
        if got is None:
            if cur is not None:
                return None, c["gen"]                 # 번호 방식 — 실패한 읽기는 기억하지 않는다(다음 요청이 다시 읽음)
            if not same or c["data"] is None:
                c["gen"] += 1
                c["data"] = {}
            c.update(store=s, at=now, ttl=ROUNDS_RETRY, tok=cur)
            return c["data"], c["gen"]
        if not same or got != c["data"]:
            c["gen"] += 1                             # 표가 바뀜 — 모든 공고의 해소 기록 묶음을 다음 요청에 다시 읽는다
        size = sum(len(v) for v in got.values())
        if size > ROUNDS_WARN:
            logging.getLogger("ccj.api").warning("판정 완료 표 %d행 — 공고별로 좁혀 읽기 전환 검토(ROUNDS_WARN)", size)
        c.update(store=s, at=now, ttl=ROUNDS_TTL, data=got, tok=cur)
        return got, c["gen"]


def _with_resolutions(d, sha: str):
    """R-③: 그 공고(와 같은 사업의 같은 문장)의 해소 기록을 초안에 반영 — 기록이 없거나 DB가 없으면 그대로(판정은 DB 없이도 같다).
    판정 완료한 판정자(두 판정자 규칙)와 공고별 완료 판정자(문장 사전 — 완료한 판정자 기록만, 12-05)는 공용 표에서."""
    import clause_resolution as CR
    if not getattr(d, "unclassified", None) and not CR.FULL_SCAN:
        return d
    s = get_store()
    gens = _gens(s)
    if gens is None:
        return d                                       # 번호를 못 읽음(DB 장애) — 해소 기록 없이(보류 쪽)
    rounds, gen = _shared_rounds(s, gens)
    if rounds is None:
        return d
    cur = _token(gens, "clause_resolutions")
    key, now = (sha, d.template or ""), time.monotonic()
    hit = _resolutions.get(key)              # (읽은 시각, 기록, 표 판 번호, 번호 열쇠)
    if hit is None or hit[2] != gen or not _fresh(hit[0], hit[3], cur, now, RESOLUTION_TTL):
        _rereads["clause_resolutions"] += 1
        rows = s.resolutions_for_or_none(sha, d.template or "")
        if rows is None:
            return d                                   # 읽기 실패 — 기억하지 않고 해소 기록 없이
        hit = (now, rows, gen, cur)
        _resolutions[key] = hit
    return CR.apply(d, sha, hit[1], done=frozenset(rounds.get(sha) or ()), rounds=rounds)


def _ident_json(ident) -> Dict[str, Any]:
    return {"status": ident.status, "notice_id": ident.notice_id, "reason": ident.reason, "issuer": ident.issuer,
            "program": ident.program, "announcement": ident.announcement, "pages": ident.pages,
            "windows": [{"start": w["start"], "end": w["end"], "page": w["page"]} for w in ident.windows[:3]],
            "similar": ident.similar, "corrects": ident.corrects}


def _correction(ident, filename: Optional[str]):
    """정정 공고(피드백 B3): LH·SH 정정 공고는 본문에 '정정' 표시가 없고 내려받은 파일 이름에만 붙는다. 등록 공고와 공고일·사업·단지가
    같은 다른 파일인데 파일 이름에 '정정'이 있고 등록 원문은 정정본이 아니면, 옛 등록 규칙으로 판정하자고 묻지 않고 이 파일(최신 판)을
    새로 분석한다. 파일 이름이 없거나 바뀌었으면 지금처럼 경고와 함께 사용자 확인을 받는다."""
    if ident.status != SAME_NOTICE_OTHER_FILE or "정정" not in (filename or ""):
        return ident
    n = ALL_NOTICES[ident.notice_id]
    if "정정" in n.meta.get("source", {}).get("document", ""):
        return ident
    return dataclasses.replace(ident, status=UNREGISTERED, notice_id=None, corrects=ident.notice_id, reason=(
        f"등록 공고 {ident.notice_id}({n.title})의 정정 공고로 보입니다(파일 이름). 정정으로 조건이 바뀌었을 수 있어 "
        "등록된 규칙 대신 이 파일을 새로 읽어 판정합니다."))


def _identify(data: bytes, store):
    """식별 — 같은 파일을 전에 식별했으면(공유 저장소, 같은 식별 판) PDF를 다시 읽지 않는다. 큰 공고는 읽는 데 수십 초라
    여러 사용자가 같은 공고를 올릴 때 처음 한 번만 기다리게(A2). 등록 공고 원문은 지문만으로 알아보므로 저장하지 않는다."""
    sha, version = hashlib.sha256(data).hexdigest(), ni.ident_version()
    hit = store.get_ident(sha, version)
    if hit is not None:
        try:
            return ni.from_dict(hit)
        except TypeError:
            pass                          # 형식이 다른 저장본은 무시하고 다시 식별
    ident = identify_pdf(data)
    if ident.status != REGISTERED:
        store.save_ident(sha, version, ni.to_dict(ident))
    return ident


def _paused(d, store) -> Optional[str]:
    """그 사업(템플릿)의 자동 판정을 멈췄으면 그 이유 — 비교에서 위험이 나와 자동 강등됐거나 운영자가 멈춤(A3, program_health).
    멈춘 사업 목록을 읽지 못하면(DB 장애) 모든 사업을 멈춘 것으로 본다(피드백 A4) — 등록 공고 판정은 계속된다."""
    if d is None or not d.template:
        return None
    demoted = _demoted_programs(store)
    if demoted is UNKNOWN_DEMOTED:
        return STORE_DOWN
    return PAUSED.format(d.program) if d.template in demoted else None


_demoted_lock = threading.Lock()
_demoted_cache: Dict[str, Any] = {"store": None, "at": None, "tok": None, "data": None}


def _demoted_programs(store) -> frozenset:
    """멈춘 사업 목록 — program_health 번호가 같으면 기억(카드마다 하던 질의를 요청당 0~1번으로). 번호를 못 읽으면 UNKNOWN_DEMOTED
    (모든 사업 멈춤 = STORE_DOWN), 번호 표가 없으면 예전처럼 매번 읽는다. 읽기 실패(UNKNOWN_DEMOTED)는 기억하지 않는다."""
    gens = _gens(store)
    if gens is None:
        return UNKNOWN_DEMOTED
    cur = _token(gens, "program_health")
    if cur is None:
        return store.demoted_programs()
    with _demoted_lock:
        c = _demoted_cache
        if c["store"] is store and _fresh(c["at"], c["tok"], cur, time.monotonic(), 0):
            return c["data"]
    _rereads["program_health"] += 1
    got = store.demoted_programs()
    if got is not UNKNOWN_DEMOTED:
        with _demoted_lock:
            _demoted_cache.update(store=store, at=time.monotonic(), tok=cur, data=got)
    return got


PAUSED = "이 사업({})은 정확도 점검 중이라 자동 판정을 잠시 멈췄습니다. 점검이 끝나면 다시 판정합니다."
STORE_DOWN = ("서버 점검 중이라 새 공고 자동 판정을 잠시 멈췄습니다. 등록된 공고는 목록에서 그대로 판정할 수 있습니다. "
              "잠시 뒤 다시 올려 주세요.")


def _client(request: Request) -> str:
    """접속자 구분(해시) — 호스팅의 프록시 뒤에서는 X-Forwarded-For의 첫 주소."""
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
          or (request.client.host if request.client else ""))
    return hashlib.sha256(ip.encode()).hexdigest()[:16]


def _rate_limit(request: Request) -> None:
    if UPLOAD_PER_HOUR <= 0:
        return
    import time
    now, key = time.time(), _client(request)
    with _uploads_lock:
        recent = [t for t in _uploads.get(key, []) if now - t < 3600]
        if len(recent) >= UPLOAD_PER_HOUR:
            wait = int(3600 - (now - recent[0])) // 60 + 1
            raise HTTPException(429, f"한 시간에 {UPLOAD_PER_HOUR}건까지 올릴 수 있습니다. 약 {wait}분 뒤에 다시 올려 주세요. "
                                     "등록된 공고는 '목록에서 고르기'로 바로 판정할 수 있습니다.")
        recent.append(now)
        _uploads[key] = recent
        if len(_uploads) > 10_000:                      # 오래된 접속자 정리(메모리 상한)
            for k in [k for k, v in _uploads.items() if now - v[-1] >= 3600]:
                del _uploads[k]


@app.post("/upload")
def upload(request: Request, file: UploadFile = File(...)):
    """공고문 PDF → 식별 → 등록 공고면 그 공고의 검증된 규칙, 미등록이면 자동 분석(공개했을 때)으로 판정할 수 있는지.
    판정은 /evaluate(notice_id 또는 sha256). judge.by: registered / confirm(같은 공고의 다른 파일 — 사용자가 확인한 뒤 notice_id로) /
    analysis / none(판정할 수 없음 — reason)."""
    data = _read_upload(request, file)
    return _upload_body(data, file.filename)


def _read_upload(request: Request, file: UploadFile) -> bytes:
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "파일이 너무 큽니다(20MB까지).")
    if not data.startswith(b"%PDF"):
        raise HTTPException(422, "PDF 파일이 아닙니다. 공고문 PDF를 올려 주세요.")
    _rate_limit(request)                 # 형식 오류는 세지 않는다 — 실제로 읽는 업로드만
    return data


def _upload_body(data: bytes, filename: Optional[str], job=None) -> Dict[str, Any]:
    """/upload의 답 — /upload/start의 작업도 같은 함수(job이 있으면 단계를 적는다, src/upload_progress.py)."""
    import upload_progress as UP
    store = get_store()
    if job is not None:
        job.begin("receive")
    ident = _correction(_identify(data, store), filename)
    store.count("uploads")
    if job is not None:
        job.end("receive", {REGISTERED: "등록된 공고", SAME_NOTICE_OTHER_FILE: "등록 공고와 같은 공고의 다른 파일",
                            UNREGISTERED: "새 공고"}.get(ident.status, "공고문으로 알아보지 못함"))
    body = {"sha256": ident.sha256, "identification": _ident_json(ident)}
    if ident.status in (REGISTERED, SAME_NOTICE_OTHER_FILE):
        n = ALL_NOTICES[ident.notice_id]
        body["judge"] = {"by": "registered" if ident.status == REGISTERED else "confirm", "notice_id": ident.notice_id,
                         "title": n.title, "layers": list(n.layers),
                         "unsupported_layers": [{"name": u["name"], "note": u["note"], "page": u.get("page")}
                                                for u in n.meta.get("unsupported_layers", [])]}
        if job is not None:
            job.skip_rest("등록된 공고 — 검증된 규칙으로 판정")
        return body
    d = None
    if ident.status == UNREGISTERED and auto_public():
        import analysis
        with UP.analyzing(job):
            d = analysis.analyze(data, ident, store)
        UP.after_analysis(job, d)
    elif job is not None:
        job.skip_rest("자동 분석하지 않는 공고")
    paused = _paused(d, store)
    if d is None or d.notice is None or paused:
        import draft
        store.count("unjudged")
        if paused:
            reason = paused
        elif d is not None:
            reason = d.reason
        elif ident.status == UNREGISTERED:
            reason = "새 공고 자동 판정은 아직 공개 전입니다."
        else:
            reason = ident.reason
        # 무엇을 할 수 있는지 함께 알린다: 자동 판정하는 사업, 등록 공고는 목록에서 판정
        body["judge"] = {"by": "none", "reason": reason, "auto_public": auto_public(),
                         "supported_programs": draft.passing_programs(), "registered": len(ALL_NOTICES)}
        return body
    import grading
    _remember(ident.sha256, d)
    body["judge"] = {"by": "analysis", "program": d.program, "announcement_date": d.announcement_date,
                     "layers": list(d.notice.layers),
                     "grades": {k: g.grade for k, g in grading.grades(_with_resolutions(d, ident.sha256)).items()}}
    return body


@app.post("/upload/start")
def upload_start(request: Request, file: UploadFile = File(...)):
    """/upload와 같은 일을 백그라운드로 — 바로 {job_id}. 진행은 GET /upload/progress/{job_id}(베타 UX v5 B1, 2026-12-12).
    파일 크기·형식·횟수 제한은 여기서 바로 HTTP 오류로(/upload와 같다)."""
    import upload_progress as UP
    if UP.busy():                        # 읽기 전에 — 거절한 업로드는 횟수 제한에 세지 않는다
        raise HTTPException(429, UP.BUSY)
    data = _read_upload(request, file)
    name = file.filename
    try:
        job = UP.start_job(lambda j: _upload_body(data, name, j), _job_error)
    except UP.Busy:                      # 확인과 시작 사이에 다른 요청이 자리를 차지함
        raise HTTPException(429, UP.BUSY)
    return {"job_id": job.id}


def _job_error(e: Exception) -> Dict[str, Any]:
    if isinstance(e, HTTPException):
        return {"status": e.status_code, "detail": e.detail}
    logging.getLogger("ccj.api").exception("업로드 분석 작업 실패")
    return {"status": 500, "detail": "공고문을 분석하다 오류가 났습니다. 잠시 뒤 다시 올려 주세요."}


@app.get("/upload/progress/{job_id}")
def upload_progress(job_id: str):
    """분석 단계 — {job_id, stage, stages:[{key, title, state, detail}], found:[{text, page, ok}], current, done, result, error}.
    result는 /upload의 답과 같다. 없거나 끝난 지 10분이 지난 작업은 404(다시 올리기)."""
    import upload_progress as UP
    got = UP.progress(job_id)
    if got is None:
        raise HTTPException(404, "분석 작업이 없거나 만료됐습니다. 공고문을 다시 올려 주세요.")
    return got


def _profile(raw: Dict[str, Any], notice=None):
    """요청의 profile → HouseholdProfile. birth_date(YYYY-MM-DD)를 주면 공고일 기준 만 나이로 바꾼다(생일 경계 하루 차이까지 —
    화면이 나이를 계산하지 않게). age와 함께 주면 422."""
    raw = dict(raw)
    if "birth_date" in raw:
        if "age" in raw or notice is None:
            raise HTTPException(422, "birth_date와 age 중 하나만 주세요.")
        try:
            b = date.fromisoformat(raw.pop("birth_date"))
        except (TypeError, ValueError):
            raise HTTPException(422, "birth_date는 'YYYY-MM-DD' 형식이어야 합니다.")
        ann = notice.announcement_date
        raw["age"] = ann.year - b.year - ((ann.month, ann.day) < (b.month, b.day))
    try:
        profile = household_from_dict(raw)
    except ProfileFormatError as e:
        raise HTTPException(422, str(e))
    errors = validate_profile(profile)
    if errors:
        raise HTTPException(422, " / ".join(errors))
    return profile


def _result_json(result, notice, checks=()) -> Dict[str, Any]:
    """엔진 설명(5상태) + 화면 3상태 표시 + 원문에서 확인할 곳 + 공통 문구."""
    shown = display_result(result.verdict, result.review_reasons, len(checks), {c.kind for c in checks}, result.unknown)
    out = _explanation_json(explain(result, notice))
    out.update(display={"group": shown.group, "title": shown.title, "icon": shown.icon, "todo": shown.todo, "kind": shown.kind},
               checks=[{"kind": c.kind, "page": c.page, "text": c.text} for c in checks], common_note=COMMON_NOTE)
    return out


def _target(notice_id: Optional[str], sha256: Optional[str], layer: str):
    """판정 대상 → (공고 규칙, 자동 분석 초안 또는 None). 등록 공고(notice_id) 또는 올린 공고(sha256) 하나."""
    if (notice_id is None) == (sha256 is None):
        raise HTTPException(422, "notice_id와 sha256 중 하나만 주세요.")
    if sha256 is not None:
        if not auto_public():
            raise HTTPException(403, "미등록 공고 자동 판정은 아직 공개되지 않았습니다.")
        d = _draft_for(sha256)
        if d is None or d.notice is None:
            raise HTTPException(404, "이 공고의 분석 결과가 없습니다. 공고문을 다시 올려 주세요(/upload).")
        paused = _paused(d, get_store())
        if paused:
            raise HTTPException(403, paused)
        notice, where = d.notice, "이 공고"
    else:
        d, notice, where = None, ALL_NOTICES.get(notice_id), notice_id
        if notice is None:
            raise HTTPException(404, f"공고가 없습니다: {notice_id}")
    if layer not in notice.layers:
        unsupported = {u["name"]: u for u in notice.meta.get("unsupported_layers", [])}
        if layer in unsupported:
            raise HTTPException(404, f"'{layer}' 계층은 이 공고에 있지만 아직 판정을 지원하지 않습니다. {unsupported[layer]['note']}")
        raise HTTPException(404, f"{where}에 '{layer}' 계층이 없습니다 (있는 계층: {list(notice.layers)})")
    return notice, d


@app.get("/form")
def form(layer: str, notice_id: Optional[str] = None, sha256: Optional[str] = None):
    """공고·계층 하나를 판정할 때 묻는 입력 양식(src/form_spec.py) — 화면은 이대로 그린다."""
    import form_spec
    notice, d = _target(notice_id, sha256, layer)
    return form_spec.form_for(notice, layer, _facts_found(notice_id, d))


def _facts_found(notice_id: Optional[str], d) -> Dict[str, int]:
    """그 공고에서 묻는 추가 확인 사실(src/extra_facts) → 원문 쪽. 자동 분석 공고는 분석 때 찾아 둔 것, 등록 공고는 미리 계산한 표
    (src/registered_facts — 표에 없으면 원문 PDF에서)."""
    import registered_facts
    if d is not None:
        return dict(getattr(d, "facts", None) or {})
    return registered_facts.for_registered(notice_id) if notice_id else {}


ROOT = Path(__file__).resolve().parent.parent
ENGINE_FILES = ("src/rule_engine.py", "src/rule_data.py", "src/explainability.py", "src/display_status.py")


def _digest(paths) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


@lru_cache(maxsize=1)
def engine_version() -> str:
    """판정 엔진·기준표의 판 — 엔진 코드나 소득 기준표가 바뀌면 달라진다(결과 보관·재현성, 피드백 B2)."""
    return "e-" + _digest([ROOT / f for f in ENGINE_FILES] + sorted((ROOT / "rules" / "reference").glob("*.json")))


@lru_cache(maxsize=None)
def rule_version(nid: str) -> str:
    """등록 공고 규칙의 판 — 규칙 파일이 바뀌면 달라진다."""
    return "r-" + _digest([ROOT / "rules" / "notices" / f"{nid}.json"])


def _basis(req: "EvaluateRequest", notice, d) -> Dict[str, Any]:
    """무엇으로 판정했는가 — '같은 공고·같은 입력·같은 규칙(또는 분석)·같은 엔진 판이면 같은 결과'를 확인할 수 있게(피드백 B2)."""
    out = {"judged_at": now_kst().isoformat(timespec="seconds"), "layer": req.layer,
           "announcement_date": str(notice.announcement_date), "engine_version": engine_version()}
    if d is None:
        out.update(by="registered", notice_id=req.notice_id, title=notice.title, rule_version=rule_version(req.notice_id),
                   source_sha256=notice.meta.get("source", {}).get("sha256"))
    else:
        import analysis
        out.update(by="analysis", sha256=req.sha256, program=d.program,
                   analysis_version=_used_version.get(req.sha256) or analysis.analysis_version())
    return out


# 엔진이 자녀 생년월일에서 계산하는 항목 — 질문은 원래 입력란(자녀 생년월일)으로 한다
DERIVED_INPUT = {"has_children": "children_birth_dates", "youngest_child_birth_date": "children_birth_dates"}


def _questions(result, notice, layer: str) -> list:
    """피드백 B1: '정보 부족' 조건마다 그 조건이 읽는 입력 항목 — 화면은 이 항목만 다시 물어 바로 다시 판정한다.
    '수동 확인'(해석이 필요한 조건·원문을 찾지 못한 조건)은 질문으로 풀 수 없어 넣지 않는다(기관 문의·원문 확인)."""
    conds = {}

    def walk(cs):
        for c in cs:
            conds[c.rule_id] = c
            for t in c.tracks or []:
                walk(t.conditions)
    walk(notice.layers[layer].conditions)
    ids = list(dict.fromkeys(list(result.unknown) + [u for t in result.tracks.values() for u in t.unknown]))
    split = dict(result.split)             # 맞벌이 두 경우로 갈린 조건 — 그 항목만 묻는다(income_range.combine)
    for t in result.tracks.values():
        split.update(t.split)
    out = []
    for rid in ids:
        c = conds.get(rid)
        if c is None or c.tracks:          # 순위 묶음 자체가 아니라 그 안의 조건을 묻는다
            continue
        fields = sorted({DERIVED_INPUT.get(f, f) for f in (split.get(rid) or c.inputs)})
        if fields:
            out.append({"rule_id": rid, "description": c.note, "source_ref": c.source_ref, "fields": fields})
    return out


@app.post("/evaluate")
def evaluate_one(req: EvaluateRequest):
    import extra_facts
    notice, d = _target(req.notice_id, req.sha256, req.layer)
    profile = _profile(req.profile, notice)
    try:
        answers = extra_facts.parse_answers(req.facts)
    except ValueError as e:
        raise HTTPException(422, str(e))
    resolved = []
    import income_range
    # 맞벌이를 모르면(null) 외벌이·맞벌이 두 경우로 판정해 합친다 — 흥신소와 같은 규칙(2026-12-12 사용자 승인, 12-13 재판소에도)
    raw = income_range.household_split(profile, notice.layers[req.layer].inputs, lambda p: evaluate(p, notice, req.layer))
    if d is not None:
        import grading
        result, checks = grading.judge(d, profile, req.layer, raw=raw)
        resolved = grading.resolved_for(d, req.layer)      # R-③: 운영 검토로 확인할 곳에서 뺀 문장(확정 / 교차 확인 중)
    else:
        result, checks = raw, []
    # 추가 확인 사실(2026-12-02 사용자 결정): '예'·'모름'이면 '지원 가능'을 '확인 필요'로 — 엔진 판정 자체는 그대로
    result, checks = extra_facts.apply(result, checks, _facts_found(req.notice_id, d), req.layer,
                                       notice.layers[req.layer].inputs, answers)
    get_store().count("judged")
    return dict(_result_json(result, notice, checks), basis=_basis(req, notice, d),
                questions=_questions(result, notice, req.layer), verification=_verification(notice, d), resolved=resolved)


def _demoted() -> frozenset:
    """멈춘 사업 목록 — 읽지 못하면(DB 장애) 빈 목록으로 표시만 한다(판정 멈춤은 _paused가 따로 막는다)."""
    d = _demoted_programs(get_store())
    return frozenset() if d is UNKNOWN_DEMOTED else d


def _verification(notice, d) -> Optional[Dict[str, Any]]:
    """R-⑤(2026-11-14): 이 판정에 쓴 사업(판정 틀)의 검증 상태 — 독립 검증 완료 / 검증 중 / 정확도 점검 중. 표시만(판정 불변)."""
    import verification as V
    from find import registered
    template = d.template if d is not None else {r.notice_id: r.template for r in registered()[0]}.get(notice.notice_id)
    return V.verification_json(template, _demoted())


TARGET_MISS = "이 공고는 지금 바로 판정할 수 없습니다. 공고문 PDF를 올려 주세요."   # /target 404 — 화면에 그대로 보임(두 경우 같은 문구)


@app.get("/target")
def target(notice_id: Optional[str] = None, sha256: Optional[str] = None):
    """재판소가 공고 하나를 열 때 필요한 것 — /upload 답의 judge와 같은 모양(첫 화면 '지금 모집 중' 카드 → /court, 2026-12-12).
    등록 공고 {by: registered, notice_id, title, layers, unsupported_layers}, 분석 공고 {by: analysis, sha256, program,
    announcement_date, layers, grades}. 없는 공고·분석 없음·지금 판정할 수 없는 공고는 404(화면은 공고문 올리기 안내), 둘 다·둘 다 없음은 422.
    받는 조건 없음(읽기만)."""
    if (notice_id is None) == (sha256 is None):
        raise HTTPException(422, "notice_id와 sha256 중 하나만 주세요.")
    if notice_id is not None:
        n = ALL_NOTICES.get(notice_id)
        if n is None:
            raise HTTPException(404, TARGET_MISS)
        return {"by": "registered", "notice_id": notice_id, "title": n.title, "layers": list(n.layers),
                "unsupported_layers": [{"name": u["name"], "note": u["note"], "page": u.get("page")}
                                       for u in n.meta.get("unsupported_layers", [])]}
    d = _draft_for(sha256) if auto_public() else None
    if d is None or d.notice is None or _paused(d, get_store()):
        raise HTTPException(404, TARGET_MISS)
    import grading
    return {"by": "analysis", "sha256": sha256, "program": d.program, "announcement_date": d.announcement_date,
            "layers": list(d.notice.layers), "grades": {k: g.grade for k, g in grading.grades(d).items()}}


@app.get("/verification")
def verification_list():
    """이용 안내 지원 범위 표 — 새 공고 자동 판정 사업마다 이름·검증 상태(R-⑤)."""
    import verification as V
    return {"programs": V.all_programs(_demoted())}


@app.get("/match/form")
def match_form():
    """'내 조건으로 공고 찾기' 입력 양식(src/form_spec.py) — 화면은 이대로 그리고, 'master.' 항목은 저장 파일의 master에 넣는다."""
    import form_spec
    return form_spec.master_form()


def _master(raw: Dict[str, Any]):
    try:
        return master_from_dict(raw)
    except ProfileFormatError as e:
        raise HTTPException(422, str(e))


def _match_all(master):
    try:
        return match_all(master, ALL_NOTICES)
    except (TypeError, ValueError) as e:      # 항목 값의 형식 오류(예: 가구원수에 문자열)
        raise HTTPException(422, f"프로필 값 오류: {e}")


def _window_json(w) -> Dict[str, Any]:
    return {"label": w.label, "start": w.start.isoformat(), "end": w.end.isoformat()}


def _match_json(x, stat, sched, checks=()) -> Dict[str, Any]:
    n, nid = x.notice, x.notice.notice_id
    shown = display_result(x.verdict, x.result.review_reasons, len(checks), {c.kind for c in checks}, x.result.unknown)
    s = sched.get(nid)
    return {"notice_id": nid, "title": n.title, "layer": x.layer, "verdict": x.verdict,
            "issuer": n.meta.get("issuer"), "program": n.meta.get("program"),
            "announcement_date": n.announcement_date.isoformat(),
            "display": {"group": shown.group, "title": shown.title, "icon": shown.icon, "todo": shown.todo, "kind": shown.kind},
            "eligible_tracks": list(x.result.eligible_tracks), "schedule": _status_json(stat[nid]),
            "windows": [_window_json(w) for w in s.windows] if s else [], "schedule_note": s.note if s else None,
            "explanation": _explanation_json(explain(x.result, n))}


def _near_json(nm) -> Dict[str, Any]:
    x = nm.match
    return {"notice_id": x.notice.notice_id, "title": x.notice.title, "layer": x.layer, "condition": nm.description,
            "after": nm.after, "thresholds": [{"field": t.field, "label": t.label, "scope": t.scope, "current": t.current,
                                               "limit": t.limit, "review_limit": t.review_limit, "gap": t.gap}
                                              for t in nm.thresholds]}


@app.post("/match")
def match(req: MatchRequest):
    """전 공고 판정. matches는 판정 순서(충족 → 수동 확인 → 정보 부족 → 불충족)·공고일 늦은 순 — 화면이 접수 상태로 다시 묶는다.
    near_misses: 지원 불가 중 걸린 조건이 하나뿐인 것(금액 한도가 있으면 그 한도, src/whatif.py)."""
    import extra_facts
    import registered_facts
    master = _master(req.profile)
    at = _at(req.at)
    stat = statuses(list(ALL_NOTICES), at)
    # 추가 확인 사실(처음 입력에서 받은 답) — '예'·모름이면 그 공고의 '지원 가능'을 확인 필요로(2026-12-02).
    # 등록 공고의 사실은 미리 계산한 표에서(2026-12-06 — 첫 요청이 75건 원문을 읽어 9~41초 걸리던 것)
    pairs = [extra_facts.apply_match(x, registered_facts.for_registered(x.notice.notice_id), master.facts)
             for x in _match_all(master)]
    from matcher import VERDICT_ORDER
    pairs.sort(key=lambda p: (VERDICT_ORDER.index(p[0].verdict), -p[0].notice.announcement_date.toordinal(),
                              p[0].notice.notice_id, p[0].layer))   # match_all과 같은 순서로 다시
    matches = [x for x, _ in pairs]
    checks = {id(x): c for x, c in pairs}
    if req.only_open:
        matches = [x for x in matches if stat[x.notice.notice_id].applicable]
    counts: Dict[str, int] = {}
    for x in matches:
        counts[x.verdict] = counts.get(x.verdict, 0) + 1
    sched = load_schedules()
    return {"at": at.isoformat(), "only_open": req.only_open, "counts": counts, "notices_total": len(ALL_NOTICES),
            "schedule_counts": {c: sum(1 for s in stat.values() if s.code == c) for c in (OPEN, UPCOMING, CLOSED)},
            "missing_inputs": missing_inputs(matches), "missing_fields": missing_fields(matches), "common_note": COMMON_NOTE, "whatif_caveat": whatif.CAVEAT,
            "matches": [_match_json(x, stat, sched, checks.get(id(x), ())) for x in matches],
            "near_misses": [_near_json(nm) for nm in whatif.near_misses(master, matches)]}


# ---------------------------------------------------------------- 흥신소 주 흐름(2026-11-10, docs/12 '2단계 재설계' ②-2)
class FindRequest(BaseModel):
    profile: Dict[str, Any]                   # 저장 파일 형식(ccj-profile/1) — 기본 자격조건만 있어도 된다
    at: Optional[datetime] = None
    regions: Optional[List[str]] = None       # 시·도(예: 서울특별시·경기도) — 없으면 전국
    kind: Optional[str] = None                # 임대 / 분양 / None(둘 다)


class AnalysisRequest(BaseModel):
    source: str
    external_id: str


LIVE_TTL = 300                                # 수집 공고는 3시간마다 바뀌므로 프로세스 안에서 5분 둔다
_live = {"t": 0.0, "rows": [], "analyzed": [], "ok": False, "peers": []}
_live_lock = threading.Lock()
_requested: Dict[str, float] = {}             # 분석 요청 반복 막기(접속자 해시·공고 → 시각, 메모리에만)


def _live_rows():
    """→ (수집 공고 행, 올려서 분석된 공고, 저장소에 닿았나). 저장소가 없거나 비었으면 ok=False(등록 공고만으로 목록)."""
    import time
    now = time.time()
    with _live_lock:
        if now - _live["t"] < LIVE_TTL:
            return _live["rows"], _live["analyzed"], _live["ok"]
    store = get_store()
    ok = type(store).__name__ != "NullStore" and getattr(store, "available", False)
    import find
    rows = find.relink(store.live_notices(open_only=True, limit=1000)) if ok else []
    fixture = os.environ.get("CCJ_LIVE_FIXTURE")          # 화면 점검 전용(저장소 없이 수집 공고 표본) — 운영에는 두지 않는다
    if not ok and fixture:
        import json
        rows = json.loads(Path(fixture).read_text(encoding="utf-8"))
        for r in rows:
            r["last_seen"] = datetime.fromisoformat(r["last_seen"]) if r.get("last_seen") else None
        rows, ok = find.relink(rows), True
    import analysis
    # 지금 판의 분석만(_draft_for와 같은 기준) — 직전 판 분석으로 잇기가 켜져 있으면 판과 상관없이 분석된 공고(_stale_analysis가 고른다)
    analyzed = store.analyzed_notices(version=None if analysis.STALE_OK else analysis.analysis_version()) if ok else []
    import live_notices as LN
    # 업로드 분석을 '같은 날 같은 사업 공고가 하나뿐'으로 잇는 규칙(find.match_analyzed 3)의 비교 대상 — 마감된 공고까지 센다
    # (접수 중만 세면 같은 날 다른 공고가 마감된 뒤 '하나뿐'이 거짓으로 참이 된다, 2026-11-30)
    peers = LN.merge_duplicates(store.live_notices(open_only=False, limit=5000)) if analyzed else []
    with _live_lock:
        _live.update(t=now, rows=rows, analyzed=analyzed, ok=ok and bool(rows), peers=peers)
        return rows, analyzed, _live["ok"]


_stopped_lock = threading.Lock()
_stopped_cache: Dict[str, Any] = {"store": None, "at": None, "tok": None, "data": None}


def _stopped(store) -> frozenset:
    """예비 판정 감시가 '어려움'을 멈춘 판정 틀 — preview_checks·preview_resumed 번호가 같으면 기억(수집 목록 5분 기억과 분리 — 멈춤이
    다음 요청부터). 번호나 목록을 못 읽으면 모든 틀을 멈춘 것으로(UNKNOWN_STOPPED — 예전엔 빈 목록을 5분 기억 = 위험 쪽), 기억하지 않는다.
    번호 표가 없으면 예전 간격(LIVE_TTL)으로 기억한다."""
    gens = _gens(store)
    if gens is None:
        return UNKNOWN_STOPPED
    cur = _token(gens, "preview_checks", "preview_resumed")
    with _stopped_lock:
        c = _stopped_cache
        if c["store"] is store and _fresh(c["at"], c["tok"], cur, time.monotonic(), LIVE_TTL):
            return c["data"]
    _rereads["preview"] += 1
    got = store.preview_stopped_or_none()
    if got is None:
        return UNKNOWN_STOPPED
    with _stopped_lock:
        _stopped_cache.update(store=store, at=time.monotonic(), tok=cur, data=got)
    return got


@app.get("/find/form")
def find_form():
    """흥신소 첫 화면 — 기본 자격조건 양식(src/form_spec.py basic_form, 이름은 /match/form과 같다)."""
    import form_spec
    return form_spec.basic_form()


@app.post("/find")
def find_open_notices(req: FindRequest):
    """기본 조건 → 지금 모집 중인 LH·SH 공고 카드 목록(src/find.py). 확정(이 공고문) / 예비(같은 사업 최근 공고 기준 —
    '지원 가능 (단, 공고문 내 지원자격 상세 확인 필요)') / 판정하지 않는 사업. 받은 조건은 저장하지 않는다."""
    import find
    master = _master(req.profile)
    rows, analyzed, ok = _live_rows()
    store = get_store()
    peers = _live["peers"]          # 같은 날 같은 사업 공고가 하나뿐인지 볼 비교 대상(마감 포함 — _live_rows)

    found: Dict[tuple, str] = {}          # 행 → 판정에 쓴 분석 지문(카드 '판결문 보기' — /live/summary sha_of와 같은 조건)

    def from_upload(row):
        sha = find.match_analyzed(row, analyzed, peers)
        if sha is None:
            return None
        d = _draft_for(sha)
        if d is None or _paused(d, store):
            return None
        found[(row["source"], row["external_id"])] = sha
        return d

    def sha_of(row):                      # 재판소 공개 전이면 /target이 열지 못한다 — 싣지 않음
        return found.get((row["source"], row["external_id"])) if auto_public() else None
    try:
        return find.find_open(master, rows, _at(req.at), from_upload, req.regions,
                              req.kind if req.kind in (find.RENT, find.SALE) else None, ok, _stopped(store) if ok else frozenset(),
                              sha_of)
    except (TypeError, ValueError) as e:
        raise HTTPException(422, f"프로필 값 오류: {e}")


LIVE_SUMMARY_CACHE = "public, max-age=60"


@app.get("/live/summary")
def live_summary(response: Response, at: Optional[datetime] = None):
    """첫 화면 '지금 모집 중' 요약(src/live_summary.py) — 공고 수(흥신소 /find와 같은 목록)와 마감이 가까운 카드 4장. 받는 조건 없음.
    sha: 분석된 공고로 이어지고 지금 판정할 수 있으면(흥신소가 '이 공고문 기준'으로 판정하는 것과 같은 조건) 그 지문."""
    import find
    import live_summary as LS
    rows, analyzed, ok = _live_rows()
    store = get_store()
    peers = _live["peers"]

    def sha_of(row):
        if not auto_public():                     # 공개 전이면 /target·/evaluate도 열지 못한다 — 카드도 공식 공고로(검토 권고 12-12)
            return None
        sha = find.match_analyzed(row, analyzed, peers)
        d = _draft_for(sha) if sha else None
        if d is None or d.notice is None or _paused(d, store) or find.region_clash(d, row):
            return None
        return sha
    response.headers["Cache-Control"] = LIVE_SUMMARY_CACHE     # 첫 화면을 열 때마다 불린다 — 1분은 브라우저·중계가 다시 씀
    return LS.summarize(rows, _at(at), ok, sha_of)


@app.post("/find/request-analysis")
def request_analysis(req: AnalysisRequest, request: Request):
    """분석 전 공고의 '분석 요청' — 공고별 익명 건수 +1(운영자 분석 대기 순서). 같은 접속자의 같은 공고는 하루 한 번."""
    import time
    key, now = f"{_client(request)}:{req.source}:{req.external_id}", time.time()
    with _live_lock:
        if now - _requested.get(key, 0) < 86400:
            return {"ok": True, "counted": False}
        _requested[key] = now
        if len(_requested) > 50_000:
            for k in [k for k, t in _requested.items() if now - t >= 86400]:
                del _requested[k]
    return {"ok": True, "counted": bool(get_store().request_analysis(req.source, req.external_id))}


@app.post("/whatif")
def what_if(req: WhatIfRequest):
    """시나리오로 바꿔 전 공고를 다시 판정하고 전후를 비교한다(화면 3상태별 개수, 새로 지원 가능·빠지는 공고). 판정은 같은 엔진."""
    import form_spec
    master = _master(req.profile)
    if req.scenario in ("marry", "prenuptial"):
        prenuptial = req.scenario == "prenuptial"
        when = None if prenuptial else (req.marriage_date or now_kst().date())
        change = lambda m: whatif.marry(m, when, req.spouse_income, req.spouse_assets, req.spouse_car,  # noqa: E731
                                        req.spouse_has_home, req.dual_income, prenuptial=prenuptial)
    elif req.scenario == "move":
        if req.region not in form_spec.region_options()[1:]:
            raise HTTPException(422, f"옮길 거주지를 지역 표준 이름으로 주세요: {req.region!r}")
        change = lambda m: whatif.move(m, req.region)  # noqa: E731
    elif req.scenario == "separate":
        change = whatif.separate_household
    else:
        raise HTTPException(422, f"알 수 없는 시나리오: {req.scenario!r} (가능: {list(SCENARIOS)})")
    _match_all(master)                          # 형식 오류는 422로
    at = _at(req.at)
    stat = statuses(list(ALL_NOTICES), at)
    keep = (lambda x: stat[x.notice.notice_id].applicable) if req.only_open else None
    res = whatif.run_scenario(SCENARIOS[req.scenario], master, change, ALL_NOTICES, keep=keep)
    after = {(y.notice.notice_id, y.layer): y for y in match_all(change(master), ALL_NOTICES)}

    def lost(x):
        y = after[(x.notice.notice_id, x.layer)]
        why = explain(y.result, y.notice)
        return {"notice_id": x.notice.notice_id, "title": x.notice.title, "layer": x.layer,
                "reason": why.failed[0].description if why.failed else why.headline}

    return {"scenario": req.scenario, "name": res.name, "at": at.isoformat(), "only_open": req.only_open,
            "caveat": whatif.CAVEAT, "before": res.before, "after": res.after,
            "gained": [{"notice_id": x.notice.notice_id, "title": x.notice.title, "layer": x.layer} for x in res.gained],
            "lost": [lost(x) for x in res.lost]}
