# -*- coding: utf-8 -*-
"""store.py — 공유 저장소(Neon PostgreSQL, v3 ④ — 설계·개발 문서 §5). **판정은 이것 없이도 동작한다.**

    s = get_store()                      # DATABASE_URL이 없거나 접속이 안 되면 NullStore(아무것도 저장하지 않음)
    s.latest_analysis(sha, version)      # 같은 원문·같은 엔진으로 분석한 결과(초안 스냅샷) — 없으면 None
    s.save_analysis(sha, version, snapshot, grade)
    s.enqueue(sha, "enhance")  /  job = s.claim("enhance")  /  s.finish(job.id, ok)
    s.put_pdf(sha, data)  /  s.get_pdf(sha)  /  s.delete_pdf(sha)
    s.save_ident(sha, version, data)  /  s.get_ident(sha, version)   # 식별 결과 — 같은 파일을 다시 읽지 않게(A2)
    s.record_comparison(program, same, cautious, danger)  /  s.demoted_programs()   # 사업별 정확도·자동 강등(A3)
    s.upsert_live(rows)  /  s.live_notices(open_only=True)  /  s.live_detail_needed()  # 지금 모집 중인 공고(docs/12)

- DB는 원본이 아니다(원본 = git의 검증된 규칙 + 공고 원문). 공유 캐시·작업 대기열·분석 중 PDF만 둔다.
- 사용자 조건·판정 결과·IP는 저장하지 않는다(usage_daily는 날짜별 건수만).
- 화면(Streamlit·Next.js)과 무관 — 설정은 환경변수 `DATABASE_URL`, 없으면 로컬 개발용 `.streamlit/secrets.toml`(git 제외).
- 표준 PostgreSQL만 쓴다(Neon 전용 기능 없음) — 다른 호스팅·AWS로 옮겨도 그대로.
- 질의가 실패하면 경고를 남기고 기본값을 돌려준다. 접속 실패 뒤 RETRY_AFTER초 동안은 다시 시도하지 않는다(판정을 늦추지 않게).
"""
import json
import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

log = logging.getLogger("ccj.store")

ENV = "DATABASE_URL"
SECRETS = Path(__file__).resolve().parent.parent / ".streamlit" / "secrets.toml"
CONNECT_TIMEOUT = 8          # Neon은 5분 쉬면 잠들고 첫 접속에 1초 안팎으로 깬다
RETRY_AFTER = 60             # 접속 실패 뒤 이 시간 동안은 DB 없이 동작
MAX_PDF = 20 * 1024 * 1024   # 파일당 상한
MAX_PDF_TOTAL = 300 * 1024 * 1024   # 보관 중인 PDF 합계 상한(무료 1GB의 일부)
PDF_TTL_DAYS = 14            # 분석이 끝나지 않아도 이 기간이 지나면 지운다
MAX_ATTEMPTS = 3             # 작업 재시도 상한 — 넘으면 failed(운영자 검토로)
KINDS = ("enhance", "review", "register", "reference")   # reference: 기준 연도가 바뀐 공고 — 새 기준표 후보 검토(docs/09 §21)
USAGE = ("uploads", "judged", "unjudged")
JOB_CLOSE = ("done", "failed")   # 운영자가 작업을 닫을 때의 상태(close_job)


class StoreMisuse(ValueError):
    """저장소에 허용하지 않는 값을 넘긴 프로그램 실수 — DB 장애가 아니므로 _safe가 삼키지 않는다(12-06 assert 정리: python -O면
    assert가 사라져 틀린 값이 그대로 저장되고, 살아 있어도 'DB 실패'처럼 기본값으로 숨어 '이미 대기 중'·'저장소 실패'로 보였다)."""


def _allowed(value, allowed, what):
    """DB에 손대기 전에 값을 확인한다 — NullStore(시험·DB 없음)도 같은 확인을 해서 오타가 DB 없는 시험에서도 드러난다."""
    if value not in allowed:
        raise StoreMisuse(f"저장소 {what}: 허용하지 않는 값 {value!r} — 허용 {', '.join(map(str, allowed))}")
    return value


def _resolution_statuses():
    import clause_resolution as CR
    return (CR.PROPOSED, CR.PROVISIONAL, CR.ACTIVE, CR.REVOKED)


def _demote_statuses():
    import clause_resolution as CR
    return (CR.PROPOSED, CR.PROVISIONAL)


def _check_demote(demote):
    """판정자 되돌리기의 짝 기록 상태 — 트랜잭션을 열기 전에 모두 확인(하나라도 틀리면 아무것도 바꾸지 않음)."""
    demote = list(demote)
    for _rid, status in demote:
        _allowed(status, _demote_statuses(), "revoke_judge_cascade 짝 기록 상태")
    return demote

SCHEMA = """
CREATE TABLE IF NOT EXISTS notices (
    sha256 text PRIMARY KEY,
    issuer text, program text, title text, announcement_date date,
    window_start timestamptz, window_end timestamptz, source_url text,
    origin text NOT NULL DEFAULT 'upload',           -- upload / collect / registered
    registered_id text,                              -- 등록 공고 N번호
    first_seen timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS analyses (
    id bigserial PRIMARY KEY,
    sha256 text NOT NULL REFERENCES notices(sha256) ON DELETE CASCADE,
    engine_version text NOT NULL,
    status text NOT NULL,                            -- 초안 상태: ok / unsupported / blocked / unreadable
    grade text,                                      -- auto / partial (status = ok일 때)
    snapshot jsonb NOT NULL,                         -- 초안 스냅샷(draft.to_snapshot) — 규칙·보류·장부 포함
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by text NOT NULL DEFAULT 'engine'        -- engine / worker / operator
);
CREATE INDEX IF NOT EXISTS analyses_lookup ON analyses (sha256, engine_version, id DESC);
CREATE TABLE IF NOT EXISTS jobs (
    id bigserial PRIMARY KEY,
    sha256 text NOT NULL REFERENCES notices(sha256) ON DELETE CASCADE,
    kind text NOT NULL,                              -- enhance / review / register / reference
    status text NOT NULL DEFAULT 'pending',          -- pending / running / done / failed
    priority int NOT NULL DEFAULT 0,
    attempts int NOT NULL DEFAULT 0,
    error text,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS jobs_one_open ON jobs (sha256, kind) WHERE status IN ('pending', 'running');
CREATE TABLE IF NOT EXISTS pdf_blobs (
    sha256 text PRIMARY KEY,
    bytes bytea NOT NULL,
    size int NOT NULL,
    expires_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS program_health (
    program text PRIMARY KEY,
    compared int NOT NULL DEFAULT 0, same int NOT NULL DEFAULT 0,
    cautious int NOT NULL DEFAULT 0, danger int NOT NULL DEFAULT 0,
    demoted_at timestamptz
);
CREATE TABLE IF NOT EXISTS identifications (
    sha256 text NOT NULL, version text NOT NULL, data jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (sha256, version)
);
CREATE TABLE IF NOT EXISTS usage_daily (
    day date PRIMARY KEY,
    uploads int NOT NULL DEFAULT 0, judged int NOT NULL DEFAULT 0, unjudged int NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS live_notices (                -- 공공데이터포털에서 모은 공고 목록(docs/12) — 개인정보 없음
    source text NOT NULL, external_id text NOT NULL,     -- lh / applyhome, 공고 ID
    title text NOT NULL, issuer text, kind text, region text,
    announced date, window_start date, window_end date, status text, url text,
    program text, template text, registered_id text, route text,   -- 판정과 잇기(live_notices.link)
    detail_key jsonb, detail_fetched_at timestamptz,     -- LH 상세 조회 인자·마지막 조회 시각
    first_seen timestamptz NOT NULL DEFAULT now(), last_seen timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (source, external_id)
);
CREATE INDEX IF NOT EXISTS live_notices_open ON live_notices (window_end, last_seen);
ALTER TABLE live_notices ADD COLUMN IF NOT EXISTS request_count integer NOT NULL DEFAULT 0;   -- 흥신소 '분석 요청'(익명 건수)
ALTER TABLE live_notices ADD COLUMN IF NOT EXISTS last_requested_at timestamptz;
ALTER TABLE live_notices ADD COLUMN IF NOT EXISTS extra jsonb;      -- 마이홈 보조 정보(주소·보증금·월임대료·공급 세대수 — 묶음 C)
CREATE TABLE IF NOT EXISTS preview_checks (                -- 예비 판정 감시(docs/12 — 분석된 공고의 예비 ↔ 확정 비교, 2026-11-13)
    sha256 text PRIMARY KEY, template text NOT NULL, compared integer NOT NULL, missed integer NOT NULL,
    likely_ok integer NOT NULL, likely_wrong integer NOT NULL, checked_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS preview_resumed (               -- 놓침으로 멈춘 판정 틀의 '어려움'을 운영자가 다시 켠 시각
    template text PRIMARY KEY, resumed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS clause_resolutions (            -- R-③ 공고 단위 해소(src/clause_resolution.py) — 공고 원문 문장만, 개인정보 없음
    id bigserial PRIMARY KEY,
    sha256 text NOT NULL, sentence_id text NOT NULL, page int NOT NULL, sentence text NOT NULL,
    template text NOT NULL DEFAULT '', sentence_key text NOT NULL,
    verdict text NOT NULL,                           -- not_condition / new_condition
    tier text NOT NULL,                              -- required / reference
    source text NOT NULL, judge text NOT NULL, reason text NOT NULL DEFAULT '',
    status text NOT NULL,                            -- proposed / provisional / active / revoked
    normalize_version int NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE clause_resolutions ADD COLUMN IF NOT EXISTS units_version int NOT NULL DEFAULT 4;
ALTER TABLE clause_resolutions ADD COLUMN IF NOT EXISTS direction text NOT NULL DEFAULT '';   -- '새 조건'의 방향(narrow/widen/compute, 12-03)
ALTER TABLE clause_resolutions ADD COLUMN IF NOT EXISTS fact text NOT NULL DEFAULT '';        -- 연결 확인 사실(src/extra_facts id)   -- 장부 문장 자르기 판(src/ledger_units — 지금 판만 읽음)
CREATE INDEX IF NOT EXISTS clause_resolutions_sha ON clause_resolutions (sha256);
CREATE INDEX IF NOT EXISTS clause_resolutions_key ON clause_resolutions (template, sentence_key);
CREATE TABLE IF NOT EXISTS judge_rounds (                  -- 문장 판정 운영 1단계: 판정자가 그 공고를 다 판정했는가(대기열 + 공고 전체 훑기)
    sha256 text NOT NULL, judge text NOT NULL, done_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (sha256, judge)
);
"""


# 안전 스위치 변경 번호(12-08 사용자 결정, docs/14 '변경 번호') — 운영자의 위험 줄이기 조치(되돌리기·사업 멈춤·예비 판정 멈춤)를 API가
# 다음 요청부터 반영하게, 아래 표가 바뀔 때마다 cache_gen의 그 표 번호를 **쓰는 트랜잭션 안에서** 1 올린다(문장 단위 트리거 — 손 SQL·다른
# 작업도 빠짐없이). API는 요청마다 번호를 한 번 읽고 번호가 같으면 기억을 쓴다(api/main.py _gens). 시퀀스는 쓰지 않는다(커밋 전에 보임).
GEN_TABLES = ("clause_resolutions", "judge_rounds", "program_health", "preview_checks", "preview_resumed")
GEN_TRIGGER = "ccj_gen_v1"   # 트리거 판 — 트리거 정의(대상 동작·시점)를 바꾸면 v2로 올린다: migrate가 새 판을 만들고 옛 판(ccj_gen_v*)을 지운다
GEN_LOCK = 72_011_208        # 구조 만들기 advisory 잠금(스키마별) — API·수집·판정자가 동시에 시작해도 함수·트리거를 한 번씩만
GEN_SCHEMA = """
CREATE TABLE IF NOT EXISTS cache_gen (table_name text PRIMARY KEY, gen bigint NOT NULL DEFAULT 0, changed_at timestamptz NOT NULL DEFAULT now());
CREATE OR REPLACE FUNCTION ccj_bump_gen() RETURNS trigger LANGUAGE plpgsql AS $f$
BEGIN
    -- 트리거가 걸린 표와 같은 스키마의 cache_gen(시험 스키마도) — 쓰는 쪽 search_path와 상관없이
    EXECUTE format('INSERT INTO %I.cache_gen AS g (table_name, gen, changed_at) VALUES ($1, 1, now())
                    ON CONFLICT (table_name) DO UPDATE SET gen = g.gen + 1, changed_at = now()', TG_TABLE_SCHEMA) USING TG_TABLE_NAME;
    RETURN NULL;
EXCEPTION WHEN undefined_table THEN
    RETURN NULL;   -- 번호 표만 먼저 지운 경우에도 쓰기는 막지 않는다(API는 표가 없으면 시간 기준으로 돌아감 — 되돌리기 순서는 docs/14)
END $f$;
"""


class _GensMissing:
    """cache_gen 표가 없음(되돌린 상태·구조 만들기 실패) — DB 장애(None)와 구별: API는 예전 시간 기준 기억으로 돌아간다."""
    def __repr__(self):
        return "GENS_MISSING"


GENS_MISSING = _GensMissing()


@dataclass(frozen=True)
class Job:
    id: int
    sha256: str
    kind: str
    attempts: int


def database_url() -> Optional[str]:
    """CCJ_STORE=off면 없음(화면 점검·로컬 시험이 운영 DB에 쓰지 않게)."""
    if os.environ.get("CCJ_STORE", "").strip().lower() == "off":
        return None
    url = os.environ.get(ENV, "").strip()
    if url:
        return url
    if SECRETS.exists():
        import tomllib
        try:
            return (tomllib.loads(SECRETS.read_text(encoding="utf-8")).get(ENV) or "").strip() or None
        except (OSError, ValueError) as e:
            log.warning("secrets.toml을 읽지 못했습니다: %s", e)
    return None


class _AllPrograms(frozenset):
    """멈춘 사업 목록을 읽지 못함(DB 장애) — 모든 사업이 멈춘 것으로 본다(피드백 A4). 빈 목록을 돌려주면 위험 때문에 멈춘 사업이
    장애 동안 다시 자동 판정된다. 등록 공고 판정은 이 목록을 보지 않으므로 계속된다."""
    def __contains__(self, item):
        return True


UNKNOWN_DEMOTED = _AllPrograms()
UNKNOWN_STOPPED = _AllPrograms()   # 예비 판정 멈춘 틀 목록을 읽지 못함 — 모든 틀의 '어려움'을 쓰지 않는다(변경 번호, 12-08)


class NullStore:
    """DB가 없을 때 — 아무것도 저장하지 않고, 찾으면 늘 없음."""
    available = False

    def migrate(self): return False
    def save_notice(self, sha, **meta): return False
    def save_analysis(self, sha, version, snapshot, grade=None, by="engine"): return None
    def latest_analysis(self, sha, version): return None
    def latest_analysis_any(self, sha): return None
    def enqueue(self, sha, kind, priority=0):
        _allowed(kind, KINDS, "enqueue 작업 종류")
        return False
    def claim(self, kind): return None
    def finish(self, job_id, ok, error=""): return False
    def put_pdf(self, sha, data): return False
    def get_pdf(self, sha): return None
    def delete_pdf(self, sha): return False
    def purge_expired(self): return 0
    def count(self, what, n=1):
        _allowed(what, USAGE, "count 항목")
        return False
    def save_ident(self, sha, version, data): return False
    def get_ident(self, sha, version): return None
    def record_comparison(self, program, same=0, cautious=0, danger=0): return False
    def set_demoted(self, program, demoted): return False
    def demoted_programs(self): return frozenset()
    def program_health(self): return []
    def list_jobs(self, kind=None, status=None, limit=100): return []
    def close_job(self, job_id, status, note=""):
        _allowed(status, JOB_CLOSE, "close_job 상태")
        return False
    def latest_snapshot(self, sha): return None
    def usage(self, days=14): return []
    def upsert_live(self, rows, detail_fetched=()): return 0
    def live_notices(self, open_only=True, limit=500): return []
    def live_detail_needed(self, keys): return set(keys)
    def request_analysis(self, source, external_id): return False
    def record_preview_check(self, sha, template, compared, missed, likely_ok, likely_wrong): return False
    def preview_checked(self, shas): return set()
    def preview_stopped(self): return frozenset()
    def resume_preview(self, template): return False
    def preview_health(self): return []
    def analyzed_notices(self, days=120, version=None): return []
    def merge_live_detail(self, source, external_id, data): return False
    def save_resolution(self, r): return None
    def resolutions_for(self, sha, template=""): return []
    def list_resolutions(self, status=None, limit=500): return []
    def set_resolution_status(self, rid, status):
        _allowed(status, _resolution_statuses(), "set_resolution_status 상태")
        return False
    def revoke_judge(self, judge): return 0
    def judge_partners(self, judge): return []
    def revoke_judge_cascade(self, judge, demote):
        _check_demote(demote)
        return {"demoted": 0, "revoked": 0, "rounds": 0}
    def mark_judged(self, sha, judge): return False
    def judged_by(self, sha): return frozenset()
    def judge_rounds(self): return {}

    def judge_rounds_or_none(self):
        """judge_rounds와 같되 읽기 실패면 None(빈 표와 구별) — DB 없음·시험용 가짜는 judge_rounds 그대로."""
        return self.judge_rounds()

    def resolutions_for_or_none(self, sha, template=""):
        """resolutions_for와 같되 읽기 실패면 None — API가 실패한 읽기를 기억하지 않게(변경 번호). DB 없음·가짜는 그대로."""
        return self.resolutions_for(sha, template)

    def preview_stopped_or_none(self):
        """preview_stopped와 같되 읽기 실패면 None — 빈 목록('멈춘 틀 없음' = 위험 쪽)과 구별."""
        return self.preview_stopped()

    def cache_gens(self, detail=False):
        return GENS_MISSING

    def revoked_resolutions(self): return []


def _safe(default):
    """질의 실패는 판정을 막지 않는다 — 경고만 남기고 기본값."""
    def wrap(f):
        def g(self, *a, **k):
            try:
                return f(self, *a, **k)
            except StoreMisuse:
                raise                # 프로그램 실수는 숨기지 않는다(DB 장애와 구별 — 연결도 끊지 않음)
            except Exception as e:   # noqa: BLE001 — DB 문제(접속·질의·형식)는 모두 'DB 없음'과 같게 다룬다
                log.warning("저장소 %s 실패: %s", f.__name__, e)
                self._drop(e)
                return default
        g.__name__ = f.__name__
        return g
    return wrap


class Store(NullStore):
    """PostgreSQL 저장소. 연결 하나를 잠금으로 나눠 쓴다(베타 규모). schema: 테스트가 따로 쓰는 스키마."""

    def __init__(self, url: str, schema: str = "public"):
        self.url, self.schema = url, schema
        self._conn = None
        self._lock = threading.RLock()
        self._down_until = 0.0

    @property
    def available(self) -> bool:
        return time.monotonic() >= self._down_until

    def _connect(self):
        import psycopg
        conn = psycopg.connect(self.url, connect_timeout=CONNECT_TIMEOUT, autocommit=True)
        if self.schema != "public":
            conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{self.schema}"')
        conn.execute(f'SET search_path TO "{self.schema}"')
        return conn

    def _drop(self, err):
        import psycopg
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                except Exception:   # noqa: BLE001
                    pass
            self._conn = None
            if isinstance(err, psycopg.OperationalError):
                self._down_until = time.monotonic() + RETRY_AFTER

    def _run(self, fn):
        """연결을 잡고 fn(conn) — 끊긴 연결(Neon 절전 등)이면 한 번 다시 붙는다. 장애 중이면 바로 실패."""
        import psycopg
        if not self.available:
            raise psycopg.OperationalError("저장소 잠시 사용 안 함(최근 접속 실패)")
        with self._lock:
            for attempt in (1, 2):
                if self._conn is None or self._conn.closed:
                    self._conn = self._connect()
                try:
                    return fn(self._conn)
                except psycopg.OperationalError:
                    self._conn.close()
                    self._conn = None
                    if attempt == 2:
                        raise

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    @_safe(False)
    def migrate(self):
        self._run(self._migrate_schema)
        self._run(self._migrate_gens)
        return True

    @staticmethod
    def _migrate_schema(c):
        """표·색인·칸 — 같은 advisory 잠금 아래 한 트랜잭션. 잠금 없이 동시에 돌면 CREATE INDEX IF NOT EXISTS(ShareLock) 뒤
        ALTER TABLE … ADD COLUMN IF NOT EXISTS(AccessExclusive)로 올리다 서로 기다려 교착 — 하나가 False를 돌려줬다(CI 48909227766, 12-12)."""
        with c.transaction():
            # ALTER는 매번 AccessExclusive를 잡는다 — 긴 트랜잭션 뒤에서 기다리면 live_notices 읽기까지 줄 선다. 10초 넘게 못 잡으면
            # 실패(@_safe → False)하고 지나간다 — 표는 이미 있다(검토 권고 12-12)
            c.execute("SET LOCAL lock_timeout = '10s'")
            c.execute("SELECT pg_advisory_xact_lock(%s, hashtext(current_schema()))", (GEN_LOCK,))
            c.execute(SCHEMA)

    @staticmethod
    def _migrate_gens(c):
        """변경 번호 표·함수·트리거 — 한 트랜잭션, 스키마별 advisory 잠금. 함수는 매번 새 정의로 덮고, 트리거는 지금 판(GEN_TRIGGER)이 없을
        때만 만든다(이미 있으면 표 잠금 없이 지나감). 옛 판 트리거(ccj_gen_v*)는 지운다."""
        with c.transaction():
            c.execute("SELECT pg_advisory_xact_lock(%s, hashtext(current_schema()))", (GEN_LOCK,))
            c.execute(GEN_SCHEMA)
            c.execute("INSERT INTO cache_gen (table_name) SELECT unnest(%s::text[]) ON CONFLICT (table_name) DO NOTHING", (list(GEN_TABLES),))
            for table in GEN_TABLES:
                have = {r[0] for r in c.execute(
                    """SELECT tgname FROM pg_trigger WHERE NOT tgisinternal AND starts_with(tgname::text, 'ccj_gen_v')
                       AND tgrelid = to_regclass(quote_ident(current_schema()) || '.' || %s)""", (table,)).fetchall()}
                if GEN_TRIGGER not in have:
                    c.execute(f'CREATE TRIGGER {GEN_TRIGGER} AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON "{table}" '
                              "FOR EACH STATEMENT EXECUTE FUNCTION ccj_bump_gen()")
                for old in sorted(have - {GEN_TRIGGER}):
                    c.execute(f'DROP TRIGGER "{old}" ON "{table}"')

    @_safe(None)
    def cache_gens(self, detail=False):
        """표별 변경 번호 {표: 번호} — detail이면 {표: {"gen", "changed_at"}}(/health/gens). 표가 없으면 GENS_MISSING, 읽기 실패면 None."""
        import psycopg

        def go(c):
            try:
                rows = c.execute("SELECT table_name, gen, changed_at FROM cache_gen").fetchall()
            except psycopg.errors.UndefinedTable:
                return GENS_MISSING
            return {n: {"gen": g, "changed_at": at} for n, g, at in rows} if detail else {n: g for n, g, _ in rows}
        return self._run(go)

    @_safe(False)
    def save_notice(self, sha, issuer=None, program=None, title=None, announcement_date=None, origin="upload",
                    registered_id=None, source_url=None, window_start=None, window_end=None):
        """처음 본 공고면 넣고, 이미 있으면 비어 있던 값만 채운다(first_seen 유지)."""
        self._run(lambda c: c.execute(
            """INSERT INTO notices (sha256, issuer, program, title, announcement_date, origin, registered_id, source_url,
                                    window_start, window_end)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (sha256) DO UPDATE SET
                 issuer = COALESCE(notices.issuer, EXCLUDED.issuer), program = COALESCE(notices.program, EXCLUDED.program),
                 title = COALESCE(notices.title, EXCLUDED.title),
                 announcement_date = COALESCE(notices.announcement_date, EXCLUDED.announcement_date),
                 registered_id = COALESCE(EXCLUDED.registered_id, notices.registered_id),
                 source_url = COALESCE(notices.source_url, EXCLUDED.source_url),
                 window_start = COALESCE(notices.window_start, EXCLUDED.window_start),
                 window_end = COALESCE(notices.window_end, EXCLUDED.window_end)""",
            (sha, issuer, program, title, announcement_date, origin, registered_id, source_url, window_start, window_end)))
        return True

    @_safe(None)
    def save_analysis(self, sha, version, snapshot: Dict, grade=None, by="engine") -> Optional[int]:
        row = self._run(lambda c: c.execute(
            "INSERT INTO analyses (sha256, engine_version, status, grade, snapshot, created_by) "
            "VALUES (%s, %s, %s, %s, %s::jsonb, %s) RETURNING id",
            (sha, version, snapshot["status"], grade, json.dumps(snapshot, ensure_ascii=False), by)).fetchone())
        return row[0]

    @_safe(None)
    def latest_analysis(self, sha, version) -> Optional[Dict]:
        row = self._run(lambda c: c.execute(
            "SELECT snapshot FROM analyses WHERE sha256 = %s AND engine_version = %s ORDER BY id DESC LIMIT 1",
            (sha, version)).fetchone())
        return row[0] if row else None

    @_safe(None)
    def latest_analysis_any(self, sha):
        """판과 상관없이 가장 최근의 판정 가능한(ok) 분석 → (스냅샷, 엔진 판, 만든 시각) — 직전 판 분석으로 잇기(analysis.STALE_OK)."""
        row = self._run(lambda c: c.execute(
            "SELECT snapshot, engine_version, created_at FROM analyses WHERE sha256 = %s AND status = 'ok' ORDER BY id DESC LIMIT 1",
            (sha,)).fetchone())
        return (row[0], row[1], row[2]) if row else None

    @_safe(False)
    def enqueue(self, sha, kind, priority=0) -> bool:
        """같은 공고·같은 종류의 작업이 대기·진행 중이면 넣지 않는다(False)."""
        _allowed(kind, KINDS, "enqueue 작업 종류")
        row = self._run(lambda c: c.execute(
            "INSERT INTO jobs (sha256, kind, priority) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING RETURNING id",
            (sha, kind, priority)).fetchone())
        return row is not None

    @_safe(None)
    def claim(self, kind) -> Optional[Job]:
        """대기 작업 하나를 가져간다 — 여러 작업기가 동시에 가져가도 겹치지 않게(FOR UPDATE SKIP LOCKED)."""
        row = self._run(lambda c: c.execute(
            """UPDATE jobs SET status = 'running', attempts = attempts + 1, updated_at = now()
               WHERE id = (SELECT id FROM jobs WHERE status = 'pending' AND kind = %s
                           ORDER BY priority DESC, id FOR UPDATE SKIP LOCKED LIMIT 1)
               RETURNING id, sha256, kind, attempts""", (kind,)).fetchone())
        return Job(*row) if row else None

    @_safe(False)
    def finish(self, job_id, ok, error="") -> bool:
        """성공 → done. 실패 → 시도 횟수가 남았으면 다시 pending, 아니면 failed(운영자 검토)."""
        self._run(lambda c: c.execute(
            """UPDATE jobs SET updated_at = now(), error = %s,
                 status = CASE WHEN %s THEN 'done' WHEN attempts < %s THEN 'pending' ELSE 'failed' END
               WHERE id = %s""", (error or None, ok, MAX_ATTEMPTS, job_id)))
        return True

    @_safe(False)
    def put_pdf(self, sha, data: bytes) -> bool:
        """분석 중인 공고 PDF를 잠시 둔다. 파일·합계 상한을 넘으면 넣지 않는다(False)."""
        if len(data) > MAX_PDF:
            return False

        def go(c):
            with c.transaction():
                c.execute("LOCK TABLE pdf_blobs IN SHARE ROW EXCLUSIVE MODE")
                used = c.execute("SELECT COALESCE(SUM(size), 0) FROM pdf_blobs WHERE sha256 <> %s", (sha,)).fetchone()[0]
                if used + len(data) > MAX_PDF_TOTAL:
                    return False
                c.execute("""INSERT INTO pdf_blobs (sha256, bytes, size, expires_at)
                             VALUES (%s, %s, %s, now() + make_interval(days => %s))
                             ON CONFLICT (sha256) DO UPDATE SET expires_at = EXCLUDED.expires_at""",
                          (sha, data, len(data), PDF_TTL_DAYS))
                return True
        return self._run(go)

    @_safe(None)
    def get_pdf(self, sha) -> Optional[bytes]:
        row = self._run(lambda c: c.execute("SELECT bytes FROM pdf_blobs WHERE sha256 = %s", (sha,)).fetchone())
        return bytes(row[0]) if row else None

    @_safe(False)
    def delete_pdf(self, sha) -> bool:
        return self._run(lambda c: c.execute("DELETE FROM pdf_blobs WHERE sha256 = %s", (sha,)).rowcount) > 0

    @_safe(0)
    def purge_expired(self) -> int:
        return self._run(lambda c: c.execute("DELETE FROM pdf_blobs WHERE expires_at < now()").rowcount)

    @_safe(False)
    def count(self, what, n=1) -> bool:
        """오늘(한국 날짜) 건수 더하기 — 개인정보 없는 집계."""
        _allowed(what, USAGE, "count 항목")   # 항목 이름이 SQL 글에 들어가므로 이 확인이 유일한 방어
        self._run(lambda c: c.execute(
            f"""INSERT INTO usage_daily (day, {what}) VALUES ((now() AT TIME ZONE 'Asia/Seoul')::date, %s)
                ON CONFLICT (day) DO UPDATE SET {what} = usage_daily.{what} + EXCLUDED.{what}""", (n,)))
        return True

    @_safe(False)
    def save_ident(self, sha, version, data: Dict) -> bool:
        """식별 결과(공고문 PDF에서 읽은 사업·공고일·접수기간 — 공개 정보, 개인정보 없음). version = 식별 코드·등록 공고 판."""
        self._run(lambda c: c.execute(
            "INSERT INTO identifications (sha256, version, data) VALUES (%s, %s, %s::jsonb) ON CONFLICT DO NOTHING",
            (sha, version, json.dumps(data, ensure_ascii=False))))
        return True

    @_safe(None)
    def get_ident(self, sha, version) -> Optional[Dict]:
        row = self._run(lambda c: c.execute(
            "SELECT data FROM identifications WHERE sha256 = %s AND version = %s", (sha, version)).fetchone())
        return row[0] if row else None

    @_safe(False)
    def record_comparison(self, program, same=0, cautious=0, danger=0) -> bool:
        """사업(템플릿)별 B2 비교 결과를 더한다(초안 판정 vs 등록 판정 — tools/draft_compare). **위험이 1건이라도 나오면 그 사업의
        자동 판정을 바로 멈춘다**(demoted_at) — 다시 켜는 것은 운영자(set_demoted False)만."""
        self._run(lambda c: c.execute(
            """INSERT INTO program_health (program, compared, same, cautious, danger, demoted_at)
               VALUES (%s, %s, %s, %s, %s, CASE WHEN %s > 0 THEN now() END)
               ON CONFLICT (program) DO UPDATE SET compared = program_health.compared + EXCLUDED.compared,
                 same = program_health.same + EXCLUDED.same, cautious = program_health.cautious + EXCLUDED.cautious,
                 danger = program_health.danger + EXCLUDED.danger,
                 demoted_at = COALESCE(program_health.demoted_at, EXCLUDED.demoted_at)""",
            (program, same + cautious + danger, same, cautious, danger, danger)))
        return True

    @_safe(False)
    def set_demoted(self, program, demoted: bool) -> bool:
        self._run(lambda c: c.execute(
            """INSERT INTO program_health (program, demoted_at) VALUES (%s, CASE WHEN %s THEN now() END)
               ON CONFLICT (program) DO UPDATE SET demoted_at = CASE WHEN %s THEN COALESCE(program_health.demoted_at, now())
                                                                     END""", (program, demoted, demoted)))
        return True

    @_safe(UNKNOWN_DEMOTED)
    def demoted_programs(self) -> frozenset:
        rows = self._run(lambda c: c.execute("SELECT program FROM program_health WHERE demoted_at IS NOT NULL").fetchall())
        return frozenset(r[0] for r in rows)

    @_safe([])
    def program_health(self) -> list:
        rows = self._run(lambda c: c.execute(
            "SELECT program, compared, same, cautious, danger, demoted_at FROM program_health ORDER BY program").fetchall())
        return [dict(zip(("program", "compared", "same", "cautious", "danger", "demoted_at"), r)) for r in rows]

    # ---- 운영자 검토 화면(C8 — ops/review.py) ----
    @_safe([])
    def list_jobs(self, kind=None, status=None, limit=100) -> list:
        """작업 목록 + 공고 정보 + PDF 보관 여부(최근 것부터). kind·status로 거른다."""
        rows = self._run(lambda c: c.execute(
            """SELECT j.id, j.sha256, j.kind, j.status, j.priority, j.attempts, j.error, j.updated_at,
                      n.issuer, n.program, n.title, n.announcement_date, n.first_seen, (b.sha256 IS NOT NULL)
               FROM jobs j JOIN notices n ON n.sha256 = j.sha256 LEFT JOIN pdf_blobs b ON b.sha256 = j.sha256
               WHERE (%s::text IS NULL OR j.kind = %s) AND (%s::text IS NULL OR j.status = %s)
               ORDER BY j.status = 'done', j.priority DESC, j.id DESC LIMIT %s""",
            (kind, kind, status, status, limit)).fetchall())
        keys = ("id", "sha256", "kind", "status", "priority", "attempts", "error", "updated_at", "issuer", "program", "title",
                "announcement_date", "first_seen", "has_pdf")
        return [dict(zip(keys, r)) for r in rows]

    @_safe(False)
    def close_job(self, job_id, status, note="") -> bool:
        """운영자가 작업을 끝낸다 — done(검토·등록 완료) 또는 failed(판정할 수 없음 — 사유). 작업기의 재시도와 무관."""
        _allowed(status, JOB_CLOSE, "close_job 상태")
        self._run(lambda c: c.execute("UPDATE jobs SET status = %s, error = %s, updated_at = now() WHERE id = %s",
                                      (status, note or None, job_id)))
        return True

    @_safe(None)
    def latest_snapshot(self, sha) -> Optional[Dict]:
        """그 공고의 가장 최근 분석(엔진 판과 무관 — 운영자가 무엇이 보류됐는지 보려고)."""
        row = self._run(lambda c: c.execute(
            "SELECT snapshot FROM analyses WHERE sha256 = %s ORDER BY id DESC LIMIT 1", (sha,)).fetchone())
        return row[0] if row else None

    @_safe([])
    def usage(self, days=14) -> list:
        rows = self._run(lambda c: c.execute(
            "SELECT day, uploads, judged, unjudged FROM usage_daily ORDER BY day DESC LIMIT %s", (days,)).fetchall())
        return [dict(zip(("day", "uploads", "judged", "unjudged"), r)) for r in rows]

    # ---- 지금 모집 중인 공고(docs/12 — tools/collect_live_notices.py) ----
    LIVE_COLS = ("source", "external_id", "title", "issuer", "kind", "region", "announced", "window_start", "window_end",
                 "status", "url", "program", "template", "registered_id", "route")

    @_safe(0)
    def upsert_live(self, rows, detail_fetched=()) -> int:
        """수집한 공고(LiveNotice.as_dict())를 넣거나 갱신. 상세에서 접수기간을 못 얻은 공고는 이전 접수기간을 지우지 않는다.
        detail_fetched: 이번에 상세를 조회한 (source, external_id) — 조회 시각을 남겨 다음 수집 때 다시 부르지 않게."""
        fetched = set(detail_fetched)
        cols = self.LIVE_COLS

        def go(c):
            for r in rows:
                key = (r["source"], r["external_id"])
                c.execute(
                    f"""INSERT INTO live_notices ({", ".join(cols)}, detail_key, detail_fetched_at, extra)
                        VALUES ({", ".join(["%s"] * len(cols))}, %s::jsonb, CASE WHEN %s THEN now() END, %s::jsonb)
                        ON CONFLICT (source, external_id) DO UPDATE SET
                          title = EXCLUDED.title, issuer = EXCLUDED.issuer, kind = EXCLUDED.kind, region = EXCLUDED.region,
                          announced = EXCLUDED.announced, status = EXCLUDED.status, url = EXCLUDED.url,
                          window_start = COALESCE(EXCLUDED.window_start, live_notices.window_start),
                          window_end = COALESCE(EXCLUDED.window_end, live_notices.window_end),
                          program = EXCLUDED.program, template = EXCLUDED.template,
                          registered_id = EXCLUDED.registered_id, route = EXCLUDED.route,
                          detail_key = COALESCE(live_notices.detail_key, '{{}}'::jsonb) || EXCLUDED.detail_key,   -- 주택관리번호 등은 남긴다
                          detail_fetched_at = COALESCE(EXCLUDED.detail_fetched_at, live_notices.detail_fetched_at),
                          extra = COALESCE(EXCLUDED.extra, live_notices.extra),   -- 마이홈이 실패한 수집은 지난 값 유지
                          last_seen = now()""",
                    tuple(r.get(k) for k in cols) + (json.dumps(r.get("detail_key") or {}, ensure_ascii=False), key in fetched,
                                                     json.dumps(r["extra"], ensure_ascii=False) if r.get("extra") else None))
            return len(rows)
        return self._run(go)

    @_safe([])
    def live_notices(self, open_only=True, limit=500) -> list:
        """모은 공고(마감 안 된 것 — 마감일이 오늘 이후이거나 모름, 최근 공고부터)."""
        rows = self._run(lambda c: c.execute(
            f"""SELECT {", ".join(self.LIVE_COLS)}, detail_key, request_count, extra, first_seen, last_seen FROM live_notices
                WHERE NOT %s OR window_end IS NULL OR window_end >= (now() AT TIME ZONE 'Asia/Seoul')::date
                ORDER BY announced DESC NULLS LAST, first_seen DESC LIMIT %s""", (open_only, limit)).fetchall())
        return [dict(zip(self.LIVE_COLS + ("detail_key", "request_count", "extra", "first_seen", "last_seen"), r)) for r in rows]

    # ---- 예비 판정 감시(2026-11-13) ----
    @_safe(False)
    def record_preview_check(self, sha, template, compared, missed, likely_ok, likely_wrong) -> bool:
        """분석된 공고 하나의 예비 ↔ 확정 비교(같은 골든 입력). 다시 비교하면 덮어쓴다."""
        self._run(lambda c: c.execute(
            """INSERT INTO preview_checks (sha256, template, compared, missed, likely_ok, likely_wrong)
               VALUES (%s, %s, %s, %s, %s, %s)
               ON CONFLICT (sha256) DO UPDATE SET template = EXCLUDED.template, compared = EXCLUDED.compared,
                 missed = EXCLUDED.missed, likely_ok = EXCLUDED.likely_ok, likely_wrong = EXCLUDED.likely_wrong, checked_at = now()""",
            (sha, template, compared, missed, likely_ok, likely_wrong)))
        return True

    @_safe(set())
    def preview_checked(self, shas) -> set:
        shas = list(shas)
        if not shas:
            return set()
        rows = self._run(lambda c: c.execute("SELECT sha256 FROM preview_checks WHERE sha256 = ANY(%s)", (shas,)).fetchall())
        return {r[0] for r in rows}

    def _preview_stopped(self) -> frozenset:
        rows = self._run(lambda c: c.execute(
            """SELECT DISTINCT p.template FROM preview_checks p LEFT JOIN preview_resumed r ON r.template = p.template
               WHERE p.missed > 0 AND (r.resumed_at IS NULL OR p.checked_at > r.resumed_at)""").fetchall())
        return frozenset(r[0] for r in rows)

    @_safe(frozenset())
    def preview_stopped(self) -> frozenset:
        """놓침이 기록된 판정 틀(운영자가 다시 켠 뒤의 놓침만) — 이 틀은 예비 '어려움'을 쓰지 않는다."""
        return self._preview_stopped()

    @_safe(None)
    def preview_stopped_or_none(self) -> Optional[frozenset]:
        return self._preview_stopped()

    @_safe(False)
    def resume_preview(self, template) -> bool:
        self._run(lambda c: c.execute(
            """INSERT INTO preview_resumed (template) VALUES (%s)
               ON CONFLICT (template) DO UPDATE SET resumed_at = now()""", (template,)))
        return True

    @_safe([])
    def preview_health(self) -> list:
        rows = self._run(lambda c: c.execute(
            """SELECT template, count(*), sum(compared), sum(missed), sum(likely_ok), sum(likely_wrong), max(checked_at)
               FROM preview_checks GROUP BY template ORDER BY template""").fetchall())
        return [dict(zip(("template", "notices", "compared", "missed", "likely_ok", "likely_wrong", "last_checked"), r)) for r in rows]

    @_safe(False)
    def request_analysis(self, source, external_id) -> bool:
        """흥신소 '분석 요청' — 공고별 건수와 마지막 시각만(누가 요청했는지 남기지 않는다)."""
        row = self._run(lambda c: c.execute(
            """UPDATE live_notices SET request_count = request_count + 1, last_requested_at = now()
               WHERE source = %s AND external_id = %s RETURNING request_count""", (source, external_id)).fetchone())
        return row is not None

    @_safe(False)
    def merge_live_detail(self, source, external_id, data) -> bool:
        """수집 공고의 detail_key에 값을 더한다(자동 분석 시도 기록 등 — 다음 수집에서도 남는다)."""
        row = self._run(lambda c: c.execute(
            """UPDATE live_notices SET detail_key = COALESCE(detail_key, '{}'::jsonb) || %s::jsonb
               WHERE source = %s AND external_id = %s RETURNING 1""",
            (json.dumps(data, ensure_ascii=False), source, external_id)).fetchone())
        return row is not None

    @_safe([])
    def analyzed_notices(self, days=120, version=None) -> list:
        """올려서 판정할 수 있게 분석된 공고(최근 공고일) — 수집 공고와 잇는 데 쓴다(find.match_analyzed). version을 주면 그 엔진 판의
        분석이 있는 공고만 — 흥신소는 지금 판의 분석만 읽으므로(api _draft_for) 잇기·확정 범위 집계도 같은 기준(2026-11-15)."""
        rows = self._run(lambda c: c.execute(
            """SELECT n.sha256, n.issuer, n.program, n.title, n.announcement_date, n.origin FROM notices n
               WHERE (n.origin = 'collect'          -- 수집 작업이 지금 공고에서 내려받아 분석 — 공고문에서 공고일을 못 읽어도(2026-11-15)
                      OR (n.origin = 'upload' AND n.announcement_date >= (now() - make_interval(days => %s))::date))
                 AND EXISTS (SELECT 1 FROM analyses a WHERE a.sha256 = n.sha256 AND a.status = 'ok'
                             AND (%s::text IS NULL OR a.engine_version = %s))""", (days, version, version)).fetchall())
        return [dict(zip(("sha256", "issuer", "program", "title", "announcement_date", "origin"), r)) for r in rows]

    # ---- R-③ 공고 단위 해소(src/clause_resolution.py) ----
    @_safe(None)
    def save_resolution(self, r) -> Optional[int]:
        import clause_resolution as CR
        row = self._run(lambda c: c.execute(
            """INSERT INTO clause_resolutions (sha256, sentence_id, page, sentence, template, sentence_key, verdict, tier, source,
                                               judge, reason, status, normalize_version, units_version, direction, fact)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (r.sha256, r.sentence_id, r.page, r.sentence, r.template, CR.sentence_key(r.sentence), r.verdict, r.tier, r.source,
             r.judge, r.reason, r.status, r.normalize_version, r.units_version, r.direction, r.fact)).fetchone())
        return row[0]

    _RES_COLS = ("id", "sha256", "sentence_id", "page", "sentence", "template", "verdict", "tier", "source", "judge", "reason",
                 "status", "normalize_version", "units_version", "direction", "fact", "created_at")

    def _resolutions(self, rows):
        import clause_resolution as CR
        out = []
        for r in rows:
            d = dict(zip(self._RES_COLS, r))
            d["created_at"] = d["created_at"].isoformat() if d["created_at"] else None
            out.append(CR.Resolution(**d))
        return out

    def _resolutions_for(self, sha, template) -> list:
        import clause_resolution as CR
        rows = self._run(lambda c: c.execute(
            f"""SELECT {', '.join(self._RES_COLS)} FROM clause_resolutions
                WHERE (sha256 = %s OR (%s <> '' AND template = %s)) AND status <> 'revoked' AND normalize_version = %s
                      AND units_version = %s
                ORDER BY id""", (sha, template, template, CR.NORMALIZE_VERSION, CR.UNITS_VERSION)).fetchall())
        return self._resolutions(rows)

    @_safe([])
    def resolutions_for(self, sha, template="") -> list:
        """그 공고의 기록 + 같은 사업(판정 틀)의 다른 공고 기록(문장 사전). 취소된 것과 정규화 판·장부 문장 자르기 판(ledger_units)이 다른 것은 빼고 돌려준다(다른 판 기록은 지우지 않고 남김)."""
        return self._resolutions_for(sha, template)

    @_safe(None)
    def resolutions_for_or_none(self, sha, template="") -> Optional[list]:
        return self._resolutions_for(sha, template)

    @_safe(None)
    def revoked_resolutions(self) -> Optional[list]:
        """취소된 판정 기록(노출 시간 측정 — 읽기만): [{sha256, created_at, revoked_at}] — 취소 시각은 updated_at(취소가 마지막 변경)."""
        rows = self._run(lambda c: c.execute(
            "SELECT sha256, created_at, updated_at FROM clause_resolutions WHERE status = 'revoked' ORDER BY id").fetchall())
        return [{"sha256": s, "created_at": a, "revoked_at": b} for s, a, b in rows]

    @_safe([])
    def list_resolutions(self, status=None, limit=500) -> list:
        rows = self._run(lambda c: c.execute(
            f"""SELECT {', '.join(self._RES_COLS)} FROM clause_resolutions WHERE (%s::text IS NULL OR status = %s)
                ORDER BY id DESC LIMIT %s""", (status, status, limit)).fetchall())
        return self._resolutions(rows)

    @_safe(False)
    def set_resolution_status(self, rid, status) -> bool:
        _allowed(status, _resolution_statuses(), "set_resolution_status 상태")
        self._run(lambda c: c.execute("UPDATE clause_resolutions SET status = %s, updated_at = now() WHERE id = %s", (status, rid)))
        return True

    @_safe(0)
    def revoke_judge(self, judge) -> int:
        """판정자 단위 되돌리기 — 그 판정자의 기록을 모두 취소(되돌린 문장은 다시 보류)."""
        cur = self._run(lambda c: c.execute(
            "UPDATE clause_resolutions SET status = 'revoked', updated_at = now() WHERE judge = %s AND status <> 'revoked'", (judge,)))
        return cur.rowcount

    @_safe(None)
    def judge_partners(self, judge) -> Optional[list]:
        """그 판정자의 세션 '조건 아님'과 같은 공고·같은 문장에 남은 다른 세션 판정자의 '조건 아님' 기록(판 무관) — 실패하면 None
        (빈 목록과 구별 — clause_resolution.revoke_judge가 멈춘다)."""
        cols = ', '.join('o.' + c for c in self._RES_COLS)
        rows = self._run(lambda c: c.execute(
            f"""SELECT {cols} FROM clause_resolutions o
                WHERE o.source = 'session' AND o.judge <> %s AND o.verdict = 'not_condition' AND o.status <> 'revoked'
                  AND EXISTS (SELECT 1 FROM clause_resolutions m WHERE m.judge = %s AND m.source = 'session'
                              AND m.verdict = 'not_condition' AND m.status <> 'revoked'
                              AND m.sha256 = o.sha256 AND m.sentence_id = o.sentence_id)
                ORDER BY o.id""", (judge, judge)).fetchall())
        return self._resolutions(rows)

    @_safe(None)
    def revoke_judge_cascade(self, judge, demote) -> Optional[dict]:
        """판정자 되돌리기 한 트랜잭션: 짝 기록 상태 되돌림(demote = [(id, 상태)]) → 그 판정자 기록 취소 → 판정 완료 표시 지움.
        실패하면 None(아무것도 바뀌지 않음). 짝 기록 상태가 틀리면 트랜잭션을 열기 전에 StoreMisuse(아무것도 바뀌지 않음)."""
        demote = _check_demote(demote)

        def go(c):
            with c.transaction():
                for rid, status in demote:
                    c.execute("UPDATE clause_resolutions SET status = %s, updated_at = now() WHERE id = %s", (status, rid))
                revoked = c.execute("UPDATE clause_resolutions SET status = 'revoked', updated_at = now() "
                                    "WHERE judge = %s AND status <> 'revoked'", (judge,)).rowcount
                rounds = c.execute("DELETE FROM judge_rounds WHERE judge = %s", (judge,)).rowcount
            return {"demoted": len(demote), "revoked": revoked, "rounds": rounds}
        return self._run(go)

    @_safe(False)
    def mark_judged(self, sha, judge) -> bool:
        """판정자가 그 공고의 판정(대기열 문장 + 공고 전체 훑기)을 끝냈다고 남긴다 — 다시 하면 시각만 새로."""
        self._run(lambda c: c.execute(
            """INSERT INTO judge_rounds (sha256, judge) VALUES (%s, %s)
               ON CONFLICT (sha256, judge) DO UPDATE SET done_at = now()""", (sha, judge)))
        return True

    @_safe(frozenset())
    def judged_by(self, sha) -> frozenset:
        rows = self._run(lambda c: c.execute("SELECT judge FROM judge_rounds WHERE sha256 = %s", (sha,)).fetchall())
        return frozenset(r[0] for r in rows)

    def _judge_rounds(self) -> dict:
        rows = self._run(lambda c: c.execute("SELECT sha256, judge, done_at FROM judge_rounds").fetchall())
        out = {}
        for sha, judge, at in rows:
            out.setdefault(sha, {})[judge] = at
        return out

    @_safe({})
    def judge_rounds(self) -> dict:
        """{sha256: {판정자: 완료 시각}} — 운영자 화면 '판정 대기 공고' 집계."""
        return self._judge_rounds()

    @_safe(None)
    def judge_rounds_or_none(self) -> Optional[dict]:
        """judge_rounds와 같되 읽기 실패면 None — API 공용 표(api/main._shared_rounds)가 실패를 '빈 표'로 믿지 않고 직전 표를 지키게."""
        return self._judge_rounds()

    @_safe(None)
    def live_detail_needed(self, keys) -> set:
        """상세를 다시 불러야 하는 공고 — 처음 보거나, 상세를 한 번도 못 불렀거나, 하루가 지났거나(접수기간 정정)."""
        keys = list(keys)
        if not keys:
            return set()
        rows = self._run(lambda c: c.execute(
            """SELECT source, external_id FROM live_notices
               WHERE (source, external_id) IN (SELECT * FROM unnest(%s::text[], %s::text[]))
                 AND detail_fetched_at > now() - interval '1 day'""",
            ([k[0] for k in keys], [k[1] for k in keys])).fetchall())
        return set(keys) - {tuple(r) for r in rows}


_store = None
_store_lock = threading.Lock()


def get_store():
    """프로세스에 하나. 처음 부를 때 테이블을 만든다(이미 있으면 그대로). psycopg가 없거나 주소가 없으면 NullStore."""
    global _store
    with _store_lock:
        if _store is None:
            url = database_url()
            try:
                import psycopg  # noqa: F401
            except ImportError:
                url = None
            _store = Store(url) if url else NullStore()
            if url:
                _store.migrate()
        return _store


def reset_store(store=None):
    """테스트용 — 다음 get_store()가 새로 만들거나 주어진 저장소를 쓰게."""
    global _store
    with _store_lock:
        _store = store
