# -*- coding: utf-8 -*-
"""upload_progress.py — 재판소 공고문 분석의 진행 단계(베타 UX v5 B1, 2026-12-12 사용자 결정: 바깥에서 지켜보기).

    job = start_job(run)          # run(job) → /upload와 같은 답. 백그라운드 스레드에서 돌리고 바로 job_id를 돌려준다
    progress(job_id)              # → {job_id, stage, stages, found, current, done, result, error} 또는 None(없음·만료)

- **분석 코드(analysis.CODE — draft.py·sheet_extract.py 등)는 고치지 않는다**(고치면 분석 판이 바뀌어 전 공고 재분석). 대신 분석이 부르는
  단계 함수(글자 읽기·추출·규칙 만들기·검증 관문·조항 장부)를 감싸 그 호출의 시작·끝을 이 스레드의 작업에 적는다. 작업이 없는 스레드
  (/upload·수집 등)에서는 그대로 지나간다 — 결과·속도 그대로. 감쌀 함수 이름이 바뀌면 install()이 실패하고 시험이 잡는다.
- 단계는 실제 진행과 같이 넘어간다. 숫자(쪽수·조건 수·대조 결과·조항 수)는 그 단계가 끝날 때의 실제 값. 가짜 진행 막대·추정 숫자 없음.
  current(지금 대조 중인 곳)는 실제 값을 뽑지 않으므로 늘 None.
- 작업 기록은 이 프로세스 메모리에만(Render 단일 인스턴스) TTL 동안. 올린 파일은 분석이 끝나면 버린다(작업에 남기지 않음).
"""
import logging
import secrets
import threading
import time
from typing import Any, Callable, Dict, List, Optional

log = logging.getLogger("ccj.api")
TTL = 600                       # 끝난 작업을 남겨 두는 시간(초) — 화면이 결과를 가져갈 여유
MAX_JOBS = 200                  # 메모리 상한(끝난 작업만 오래된 것부터 버림 — 진행 중인 작업은 지우지 않는다)
MAX_RUNNING = 2                 # 동시에 도는 분석 상한(무료 Render 메모리 — 큰 공고 2건이 한계, 검토 권고 12-12). 넘으면 429
BUSY = "지금 분석 중인 공고가 많습니다. 잠시 뒤 다시 올려 주세요."


class Busy(Exception):
    """동시 분석 상한에 걸림."""

STAGES = (("receive", "공고문 받기"), ("read", "글자·표 읽기"), ("find", "자격 조건 찾기"),
          ("verify", "원문과 대조"), ("other", "기타 조항 확인"))
KEYS = [k for k, _ in STAGES]
DONE, NOW, WAIT = "done", "now", "wait"


class Job:
    def __init__(self):
        self.id = secrets.token_urlsafe(12)
        self.state = {k: WAIT for k in KEYS}
        self.detail = {k: "" for k in KEYS}
        self.found: List[Dict[str, Any]] = []
        self.done, self.result, self.error = False, None, None
        self.ended: Optional[float] = None
        self.analyzing = False                  # 분석 중일 때만 단계 함수를 적는다(식별도 같은 글자 읽기 함수를 부름)
        self.touched = False                    # 이번에 실제로 분석했나(아니면 저장된 분석을 썼다)
        self.lock = threading.Lock()

    # ---- 단계 기록(분석 스레드에서)
    def begin(self, key: str, detail: str = "") -> None:
        with self.lock:
            for k in KEYS[:KEYS.index(key)]:          # 앞 단계가 열려 있으면 닫는다(단계는 차례대로만)
                if self.state[k] != DONE:
                    self.state[k] = DONE
            self.state[key] = NOW
            if detail:
                self.detail[key] = detail

    def end(self, key: str, detail: Optional[str] = None) -> None:
        with self.lock:
            self.state[key] = DONE
            if detail is not None:
                self.detail[key] = detail

    def skip_rest(self, why: str) -> None:
        """남은 단계를 건너뜀으로(등록 공고·이미 분석한 공고·판정하지 않는 공고 등) — 실제로 하지 않은 일을 한 것처럼 보이지 않게."""
        with self.lock:
            for k in KEYS:
                if self.state[k] != DONE:
                    self.state[k] = DONE
                    self.detail[k] = f"건너뜀({why})"

    def finish(self, result=None, error=None) -> None:
        with self.lock:
            self.done, self.result, self.error, self.ended = True, result, error, time.monotonic()

    # ---- 화면용
    def view(self) -> Dict[str, Any]:
        with self.lock:
            stages = [{"key": k, "title": t, "state": self.state[k], "detail": self.detail[k]} for k, t in STAGES]
            now = next((i for i, k in enumerate(KEYS) if self.state[k] == NOW), None)
            if now is None:
                now = max((i for i, k in enumerate(KEYS) if self.state[k] == DONE), default=0)
            found = [{"text": f["text"], "page": f["page"], "ok": f["ok"]} for f in self.found]
            return {"job_id": self.id, "stage": now + 1, "stages": stages, "found": found,
                    "current": None, "done": self.done, "result": self.result, "error": self.error}


_jobs: Dict[str, Job] = {}
_jobs_lock = threading.Lock()
_local = threading.local()


def current() -> Optional[Job]:
    return getattr(_local, "job", None)


def _sweep(now: float) -> None:
    for k in [k for k, j in _jobs.items() if j.ended is not None and now - j.ended > TTL]:
        del _jobs[k]
    ended = [k for k, j in _jobs.items() if j.ended is not None]     # 넣은 차례 = 오래된 차례
    while len(_jobs) > MAX_JOBS and ended:
        del _jobs[ended.pop(0)]


def _running() -> int:
    return sum(1 for j in _jobs.values() if j.ended is None)


def busy() -> bool:
    """동시 분석 상한에 이미 찼나(시작 전 확인 — 실제 자리 잡기는 start_job이 잠금 안에서)."""
    with _jobs_lock:
        return _running() >= MAX_RUNNING


def start_job(run: Callable[[Job], Any], on_error: Callable[[Exception], Dict]) -> Job:
    """run(job)을 백그라운드 스레드에서 — 답은 job.result, 예외는 on_error(e) → job.error."""
    install()
    job = Job()
    with _jobs_lock:
        _sweep(time.monotonic())
        if _running() >= MAX_RUNNING:
            raise Busy(BUSY)
        _jobs[job.id] = job

    def work():
        _local.job = job
        try:
            job.finish(result=run(job))
        except Exception as e:                  # noqa: BLE001 — 화면에 오류로 알리고 스레드는 끝낸다
            job.finish(error=on_error(e))
        finally:
            _local.job = None
    threading.Thread(target=work, name=f"upload-{job.id[:6]}", daemon=True).start()
    return job


def progress(job_id: str) -> Optional[Dict[str, Any]]:
    with _jobs_lock:
        _sweep(time.monotonic())
        job = _jobs.get(job_id)
    return None if job is None else job.view()


# ------------------------------------------------------------------ 분석 단계 지켜보기
class analyzing:
    """with analyzing(job): analysis.analyze(...) — 이 구간의 단계 함수 호출만 적는다."""

    def __init__(self, job: Optional[Job]):
        self.job = job

    def __enter__(self):
        if self.job is not None:
            self.job.begin("read")
            self.job.analyzing = True
        return self.job

    def __exit__(self, *exc):
        if self.job is not None:
            self.job.analyzing = False
        return False


def after_analysis(job: Optional[Job], d) -> None:
    """분석이 끝난 뒤 — 저장된 분석을 썼으면(같은 원문·같은 판) 그 결과로 목록·대조를 채우고 '전에 분석한 결과'로 표시한다.
    실제로 분석했으면 하지 않은 남은 단계(판정하지 않는 사업·규칙을 만들지 못함 등)를 건너뜀으로."""
    if job is None:
        return
    import draft
    if not job.touched:
        if d.doc and d.status == draft.OK:
            held = set().union(*d.held_conditions.values()) if d.held_conditions else set()
            with job.lock:
                job.found = _found_from_doc(d.doc)
                for f in job.found:
                    f["ok"] = not any(i in held for i in f["ids"])
                total, ok = len(job.found), sum(1 for f in job.found if f["ok"])
            details = {"read": "전에 분석한 결과", "find": f"조건 {total}개", "verify": f"원문 대조 {ok}/{total}",
                       "other": f"규칙에 없는 조건형 문장 {len(d.unclassified)}개"}
            for k, v in details.items():
                job.end(k, f"{v}(전에 분석한 결과)" if k != "read" else v)
            return
        job.skip_rest("전에 분석한 결과")
        return
    why = {draft.UNSUPPORTED: "자동 판정하지 않는 공고", draft.BLOCKED: "자동 판정할 수 없는 공고",
           draft.UNREADABLE: "글자를 읽지 못함"}.get(d.status, "")
    job.skip_rest(why or "해당 없음")


def _found_from_doc(doc: Dict) -> List[Dict[str, Any]]:
    """만든 규칙의 조건 → 찾은 조건 목록(설명·쪽). 계층마다 같은 조건이 되풀이되면 한 번만."""
    import sheet_extract as X
    out, seen = [], set()
    for ld in (doc or {}).get("layers", {}).values():
        for c in X._walk(ld["conditions"]):
            text = (c.get("note") or c.get("field") or c["id"]).split(" — ")[0]
            text += ")" * max(0, text.count("(") - text.count(")"))     # 괄호 안의 ' — '에서 잘렸으면 닫는다
            page = (c.get("source") or {}).get("page")
            if (text, page) in seen:
                continue
            seen.add((text, page))
            out.append({"text": text, "page": page, "ids": [c["id"]], "ok": None})
    return out


def _note(cb, *args) -> None:
    """단계 기록 — 기록 쪽 오류가 사용자의 분석을 깨지 않게(그 단계 표시만 덜 채워진다, 검토 권고 12-12)."""
    try:
        cb(*args)
    except Exception:                    # noqa: BLE001
        log.warning("분석 단계 기록 실패(%s) — 분석은 계속", getattr(cb, "__name__", cb), exc_info=True)


def _wrap(mod, name: str, before=None, after=None) -> None:
    f = getattr(mod, name)                       # 이름이 바뀌었으면 여기서 AttributeError — 시험이 잡는다
    if getattr(f, "_progress_wrapped", False):
        return

    def w(*a, **k):
        job = current()
        if job is None or not job.analyzing:
            return f(*a, **k)
        job.touched = True
        if before:
            _note(before, job, a, k)
        r = f(*a, **k)
        if after:
            _note(after, job, a, k, r)
        return r
    w._progress_wrapped = True
    w.__wrapped__ = f
    setattr(mod, name, w)


_installed = False
_install_lock = threading.Lock()


def install() -> None:
    """분석이 부르는 단계 함수를 한 번 감싼다(작업 없는 스레드에서는 그대로 지나감)."""
    global _installed
    with _install_lock:
        if _installed:
            return
        import draft
        import sheet_extract as X
        import source_verify as sv
        import templates as T

        def read_end(job, a, k, pages):
            job.end("read", f"{len(pages)}쪽")
            job.begin("find")

        def build_end(job, a, k, r):             # 규칙(조건 목록)이 만들어짐 — 조건 찾기 끝, 대조 시작
            doc = r[0] if isinstance(r, tuple) else None
            if doc is None:
                return
            with job.lock:
                job.found = _found_from_doc(doc)
            if job.state["find"] != DONE:
                job.end("find", f"조건 {len(job.found)}개")
                job.begin("verify")

        def gate_end(job, a, k, g):
            doc = g.get("doc")
            if doc is None:
                job.end("find", job.detail["find"] or "판정 규칙을 만들지 못함")
                job.end("verify", "건너뜀(판정 규칙 없음)")
                return
            held = X.held_condition_ids(doc, g.get("missing") or [])
            with job.lock:
                job.found = _found_from_doc(doc)
                for f in job.found:
                    f["ok"] = not any(i in held for i in f["ids"])
                total, ok = len(job.found), sum(1 for f in job.found if f["ok"])
            job.end("find", f"조건 {total}개")
            job.end("verify", f"원문 대조 {ok}/{total}")
            job.begin("other")

        def other_end(job, a, k, rows):
            job.end("other", f"규칙에 없는 조건형 문장 {len(rows)}개")

        def extract_begin(job, a, k):
            if job.state["find"] == WAIT:        # 쪽을 읽지 않고 넘겨받았으면 여기서 찾기 시작
                job.begin("find")

        _wrap(sv, "extract_pages_bytes", after=read_end)
        _wrap(X, "extract", before=extract_begin)
        _wrap(T, "build", after=build_end)
        _wrap(X, "gate", after=gate_end)
        _wrap(draft, "_unclassified", after=other_end)
        _installed = True
