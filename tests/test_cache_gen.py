"""안전 스위치 변경 번호(12-08 사용자 결정, docs/14 '변경 번호') — "위험을 줄이는 운영자 조치(되돌리기·사업 멈춤·예비 판정 멈춤)는 다음
요청부터 반영하고, 확인하지 못하면 보수적으로 판정한다."

확인하는 것(대기 시간·시계 조작 없이):
- DB: 쓰는 경로마다 그 표 번호만 오른다(저장소 함수·손 SQL UPDATE/DELETE/TRUNCATE), 구조 만들기는 여러 번·동시에 해도 하나, 옛 판 트리거는
  바뀐다, 커밋 전에는 옛 번호·옛 기록, 되돌리기 순서(트리거 → 함수 → 표)대로 지워도 쓰기는 그대로.
- API: 되돌린 바로 다음 요청에 반영, 번호가 같으면 기억(안전망 10분), 번호를 못 읽으면 보수적으로(STORE_DOWN·예비 '어려움' 없음·해소 기록
  없이) 그리고 실패를 기억하지 않음, 번호 표가 없으면 예전 시간 기준, 요청 하나에 번호 질의 1번·멈춘 사업 질의 0~1번.
- 판정자 실행 보고의 노출 시간 줄.
"""
import dataclasses
import sys
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import clause_resolution as CR
import pytest
import store as S
from test_r3_dual import A, B, OTHER, SHA, TEST_URL, THIRD, DualStore, IN_AREA, OUTSIDE, _vote_at, base, d  # noqa: F401

pytest.importorskip("fastapi")
ROOT = Path(__file__).resolve().parent.parent
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)
import api.main as api  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

needs_db = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL 없음 — 실제 DB 시험은 CI(postgres 서비스)에서")
TEMPLATE = "lh.youth_purchase"


class GenStore(DualStore):
    """변경 번호를 흉내 내는 저장소 — 시험이 bump로 번호를 올린다(실제 DB에서는 트리거가). fail_*이면 그 읽기가 실패(None·UNKNOWN)."""

    def __init__(self):
        super().__init__()
        self.gens = {t: 0 for t in S.GEN_TABLES}
        self.demoted, self.stopped = set(), set()
        self.fail_gens = self.fail_res = self.fail_demoted = self.fail_stopped = False
        self.calls = {"cache_gens": 0, "resolutions_for": 0, "judge_rounds_or_none": 0, "demoted_programs": 0, "preview_stopped": 0}

    def bump(self, *tables):
        for t in tables:
            self.gens[t] += 1

    def cache_gens(self, detail=False):
        self.calls["cache_gens"] += 1
        if self.fail_gens:
            return None
        if self.gens is S.GENS_MISSING:
            return S.GENS_MISSING
        return {k: {"gen": v, "changed_at": None} for k, v in self.gens.items()} if detail else dict(self.gens)

    def resolutions_for(self, sha, template=""):
        self.calls["resolutions_for"] += 1
        return super().resolutions_for(sha, template)

    def resolutions_for_or_none(self, sha, template=""):
        return None if self.fail_res else self.resolutions_for(sha, template)

    def judge_rounds_or_none(self):
        self.calls["judge_rounds_or_none"] += 1
        return self.judge_rounds()

    def demoted_programs(self):
        self.calls["demoted_programs"] += 1
        return S.UNKNOWN_DEMOTED if self.fail_demoted else frozenset(self.demoted)

    def preview_stopped_or_none(self):
        self.calls["preview_stopped"] += 1
        return None if self.fail_stopped else frozenset(self.stopped)


@pytest.fixture(autouse=True)
def fresh_caches():
    def reset():
        api._resolutions.clear()
        api._rounds.update(store=None, at=None, ttl=api.ROUNDS_TTL, data=None, tok=None)
        api._demoted_cache.update(store=None, at=None, tok=None, data=None)
        api._stopped_cache.update(store=None, at=None, tok=None, data=None)
    reset()
    yield
    reset()


def _use(monkeypatch, s):
    monkeypatch.setattr(api, "get_store", lambda: s)
    return s


def _dictionary(s, d):
    """다른 두 공고에서 두 판정자가 같은 '조건 아님'(참고 문장) — 이 공고의 OUTSIDE가 문장 사전으로 풀린다."""
    for sha in (OTHER, THIRD):
        for j in (A, B):
            _vote_at(s, d, sha, OUTSIDE, CR.NOT_CONDITION, j)


def _age(seconds):
    """기억을 seconds만큼 오래된 것으로(시계는 그대로)."""
    for k, (at, rows, gen, tok) in list(api._resolutions.items()):
        api._resolutions[k] = (at - seconds, rows, gen, tok)
    if api._rounds["at"] is not None:
        api._rounds["at"] -= seconds


# ------------------------------------------------------------------ API — 가짜 저장소
def test_revoke_shows_on_the_very_next_request(d, monkeypatch):
    s = _use(monkeypatch, GenStore())
    _dictionary(s, d)
    s.bump("clause_resolutions", "judge_rounds")
    assert api._with_resolutions(d, SHA).unclassified == [IN_AREA]
    CR.revoke_judge(s, B)
    assert api._with_resolutions(d, SHA).unclassified == [IN_AREA]           # 번호가 그대로면(트리거가 없다면) 기억을 쓴다
    s.bump("clause_resolutions", "judge_rounds")                              # 실제 DB에서는 되돌리기 트랜잭션의 트리거가 올림
    assert api._with_resolutions(d, SHA).unclassified == d.unclassified       # 바로 다음 요청 — 1분 기다리지 않음


def test_same_numbers_keep_memory_past_the_old_minute_until_the_safety_net(d, monkeypatch):
    s = _use(monkeypatch, GenStore())
    _dictionary(s, d)
    api._with_resolutions(d, SHA)
    reads = (s.calls["resolutions_for"], s.calls["judge_rounds_or_none"])
    _age(api.RESOLUTION_TTL + api.ROUNDS_TTL + 1)                             # 예전 1분 제한은 지남 — 번호가 같으니 그대로
    api._with_resolutions(d, SHA)
    assert (s.calls["resolutions_for"], s.calls["judge_rounds_or_none"]) == reads
    _age(api.SAFETY_TTL)                                                      # 안전망 10분 — 번호와 상관없이 다시 읽음
    api._with_resolutions(d, SHA)
    assert (s.calls["resolutions_for"], s.calls["judge_rounds_or_none"]) == (reads[0] + 1, reads[1] + 1)


def test_only_the_changed_table_is_reread(d, monkeypatch):
    s = _use(monkeypatch, GenStore())
    _dictionary(s, d)
    api._with_resolutions(d, SHA)
    api._paused(d, s)
    before = dict(s.calls)
    s.bump("program_health")
    api._with_resolutions(d, SHA)
    api._paused(d, s)
    assert s.calls["resolutions_for"] == before["resolutions_for"] and s.calls["judge_rounds_or_none"] == before["judge_rounds_or_none"]
    assert s.calls["demoted_programs"] == before["demoted_programs"] + 1


def test_number_read_failure_is_conservative_and_not_remembered(d, monkeypatch):
    s = _use(monkeypatch, GenStore())
    _dictionary(s, d)
    s.stopped = set()
    s.fail_gens = True
    assert api._with_resolutions(d, SHA) is d                                 # 해소 기록 없이(보류 쪽)
    assert api._paused(d, s) == api.STORE_DOWN                                # 새 공고 자동 판정 멈춤
    stopped = api._stopped(s)
    assert TEMPLATE in stopped and "any.template" in stopped                  # 예비 '어려움'을 쓰지 않음(모든 틀 멈춤)
    s.fail_gens = False                                                       # 다음 요청은 새로 — 실패를 기억하지 않음
    assert api._with_resolutions(d, SHA).unclassified == [IN_AREA]
    assert api._paused(d, s) is None and api._stopped(s) == frozenset()


def test_data_read_failures_are_not_remembered(d, monkeypatch):
    s = _use(monkeypatch, GenStore())
    _dictionary(s, d)
    s.fail_res = s.fail_demoted = s.fail_stopped = True
    assert api._with_resolutions(d, SHA) is d
    assert api._paused(d, s) == api.STORE_DOWN
    assert TEMPLATE in api._stopped(s)
    s.fail_res = s.fail_demoted = s.fail_stopped = False                      # 번호는 그대로 — 그래도 다시 읽는다
    assert api._with_resolutions(d, SHA).unclassified == [IN_AREA]
    assert api._paused(d, s) is None and api._stopped(s) == frozenset()


def test_stop_and_resume_apply_on_next_request(d, monkeypatch):
    s = _use(monkeypatch, GenStore())
    assert api._paused(d, s) is None and TEMPLATE not in api._stopped(s)
    s.demoted.add(d.template)
    s.stopped.add(TEMPLATE)
    s.bump("program_health", "preview_checks")
    assert api._paused(d, s) == api.PAUSED.format(d.program)
    assert TEMPLATE in api._stopped(s)
    s.stopped.clear()
    s.bump("preview_resumed")                                                 # 운영자가 '어려움'을 다시 켬
    assert TEMPLATE not in api._stopped(s)


def test_missing_number_table_falls_back_to_the_old_time_limits(d, monkeypatch):
    """cache_gen 표가 없으면(되돌린 상태) 예전 방식 — 해소 기록·판정 완료 표 1분, 예비 멈춤 5분, 멈춘 사업은 매번 읽기."""
    s = _use(monkeypatch, GenStore())
    s.gens = S.GENS_MISSING
    _dictionary(s, d)
    assert api._with_resolutions(d, SHA).unclassified == [IN_AREA]
    CR.revoke_judge(s, B)
    assert api._with_resolutions(d, SHA).unclassified == [IN_AREA]           # 1분 안 — 예전처럼 늦음
    _age(api.ROUNDS_TTL + 1)
    assert api._with_resolutions(d, SHA).unclassified == d.unclassified
    n = s.calls["demoted_programs"]
    api._paused(d, s), api._paused(d, s)
    assert s.calls["demoted_programs"] == n + 2
    api._stopped(s), api._stopped(s)
    assert s.calls["preview_stopped"] == 1


def test_null_store_judges_the_same_without_numbers(d, monkeypatch):
    s = _use(monkeypatch, S.NullStore())
    assert s.cache_gens() is S.GENS_MISSING
    assert api._with_resolutions(d, SHA).unclassified == d.unclassified
    assert api._paused(d, s) is None and api._stopped(s) == frozenset()


@pytest.fixture
def probe(d):
    """요청 하나 안에서 카드 여러 장(멈춘 사업 확인 5번 + 예비 멈춤 틀) — /find의 카드별 _paused와 같은 모양."""
    def run():
        s = api.get_store()
        return {"paused": [api._paused(d, s) for _ in range(5)], "stopped": sorted(api._stopped(s))}
    api.app.add_api_route("/__probe_gens", run, methods=["GET"])
    yield TestClient(api.app)
    api.app.router.routes[:] = [r for r in api.app.router.routes if getattr(r, "path", "") != "/__probe_gens"]


def test_one_number_query_per_request_and_at_most_one_demoted_query(d, monkeypatch, probe):
    s = _use(monkeypatch, GenStore())
    assert probe.get("/__probe_gens").json()["paused"] == [None] * 5
    assert (s.calls["cache_gens"], s.calls["demoted_programs"], s.calls["preview_stopped"]) == (1, 1, 1)
    probe.get("/__probe_gens")
    assert (s.calls["cache_gens"], s.calls["demoted_programs"], s.calls["preview_stopped"]) == (2, 1, 1)   # 번호 같음 — 질의는 번호 1번
    s.demoted.add(d.template)
    s.bump("program_health")
    assert probe.get("/__probe_gens").json()["paused"] == [api.PAUSED.format(d.program)] * 5
    assert (s.calls["cache_gens"], s.calls["demoted_programs"]) == (3, 2)


def test_health_gens_reports_state_and_health_does_not_touch_the_db(monkeypatch):
    s = _use(monkeypatch, GenStore())
    c = TestClient(api.app)
    assert c.get("/health").json()["status"] == "ok" and s.calls["cache_gens"] == 0
    got = c.get("/health/gens").json()
    assert got["state"] == "ok" and set(got["gens"]) == set(S.GEN_TABLES) and got["ms"] >= 0 and "p95" in got["query_ms"]
    s.fail_gens = True
    assert c.get("/health/gens").json()["state"] == "failed"
    s.fail_gens, s.gens = False, S.GENS_MISSING
    assert c.get("/health/gens").json()["state"] == "missing"


def test_web_does_not_call_health_gens():
    web = ROOT / "web" / "src"
    hits = [p for p in web.rglob("*.ts*") if "health/gens" in p.read_text(encoding="utf-8")]
    assert hits == []


# ------------------------------------------------------------------ 노출 시간 줄(판정자 실행 보고)
class ExposureStore(S.NullStore):
    def __init__(self, revoked, live):
        self._revoked, self._live = revoked, live

    def revoked_resolutions(self):
        return self._revoked

    def live_notices(self, open_only=True, limit=500):
        return self._live


def test_exposure_line_counts_open_time_and_unlinked(monkeypatch):
    import api_judge
    import find
    t0 = datetime(2026, 12, 10, 3, 0, tzinfo=timezone.utc)
    revoked = [{"sha256": SHA, "created_at": t0, "revoked_at": t0 + timedelta(hours=5)},          # 접수 중 — 5시간
               {"sha256": OTHER, "created_at": t0, "revoked_at": t0 + timedelta(hours=2)},        # 마감 뒤 기록 — 노출 아님
               {"sha256": THIRD, "created_at": t0, "revoked_at": t0 + timedelta(hours=1)}]        # 수집 공고에 안 이어짐
    live = [{"sha": SHA, "window_end": "2026-12-20"}, {"sha": OTHER, "window_end": date(2026, 12, 1)}]
    monkeypatch.setattr(find, "relink", lambda rows: rows)
    monkeypatch.setattr(find, "match_analyzed", lambda row, analyzed, peers: row["sha"])
    monkeypatch.setattr("live_notices.merge_duplicates", lambda rows: rows)
    e = api_judge.exposure(ExposureStore(revoked, live))
    assert e == {"n": 3, "open": 1, "unlinked": 1, "max_h": 5.0, "sum_h": 5.0}
    assert "3건" in api_judge.exposure_line(ExposureStore(revoked, live)) and "최장 5.0시간" in api_judge.exposure_line(ExposureStore(revoked, live))
    assert api_judge.exposure_line(ExposureStore([], [])) == "노출 시간(취소된 판정 기록): 0건"
    assert api_judge.exposure_line(ExposureStore(None, [])) == "노출 시간(취소된 판정 기록): 읽지 못함"


# ------------------------------------------------------------------ 실제 DB
@pytest.fixture
def db():
    schema = "t_" + uuid.uuid4().hex[:10]
    s = S.Store(TEST_URL, schema=schema)
    assert s.migrate()
    yield s
    s._run(lambda c: c.execute(f'DROP SCHEMA "{schema}" CASCADE'))
    s.close()


def _triggers(s):
    return sorted(s._run(lambda c: c.execute(
        """SELECT c.relname, t.tgname FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
           WHERE NOT t.tgisinternal AND starts_with(t.tgname::text, 'ccj_gen') AND c.relnamespace = current_schema()::regnamespace""").fetchall()))


def _changed(s, before):
    now = s.cache_gens()
    return {k for k in now if now[k] != before.get(k)}, now


@needs_db
def test_db_migrate_builds_once_and_again_changes_nothing(db):
    assert _triggers(db) == sorted((t, S.GEN_TRIGGER) for t in S.GEN_TABLES)
    assert db.cache_gens() == {t: 0 for t in S.GEN_TABLES}
    assert db.migrate() and db.migrate()
    assert _triggers(db) == sorted((t, S.GEN_TRIGGER) for t in S.GEN_TABLES) and db.cache_gens() == {t: 0 for t in S.GEN_TABLES}
    in_public = db._run(lambda c: c.execute("SELECT to_regclass('public.cache_gen') IS NOT NULL").fetchone()[0])
    fn_here = db._run(lambda c: c.execute(
        "SELECT count(*) FROM pg_proc WHERE proname = 'ccj_bump_gen' AND pronamespace = current_schema()::regnamespace").fetchone()[0])
    assert fn_here == 1 and (in_public is False or db.schema == "public")   # 시험 스키마 안에 만듦(공용 스키마를 건드리지 않음)


@needs_db
def test_db_each_write_path_bumps_only_its_own_number(db, d):
    seen = db.cache_gens()
    steps = [
        (lambda: CR.record(db, d, SHA, *IN_AREA, CR.NOT_CONDITION, "session", A), {"clause_resolutions"}),
        (lambda: db.set_resolution_status(db.resolutions_for(SHA)[0].id, CR.PROPOSED), {"clause_resolutions"}),
        (lambda: CR.record(db, d, SHA, *IN_AREA, CR.NOT_CONDITION, "session", B), {"clause_resolutions"}),
        (lambda: db.mark_judged(SHA, A), {"judge_rounds"}),
        (lambda: db.mark_judged(SHA, B), {"judge_rounds"}),
        (lambda: CR.revoke_judge(db, A), {"clause_resolutions", "judge_rounds"}),
        (lambda: db.set_demoted("lh.youth_purchase", True), {"program_health"}),
        (lambda: db.record_comparison("lh.youth_purchase", same=1), {"program_health"}),
        (lambda: db.record_preview_check(SHA, TEMPLATE, 3, 1, 1, 0), {"preview_checks"}),
        (lambda: db.resume_preview(TEMPLATE), {"preview_resumed"}),
        (lambda: db._run(lambda c: c.execute("UPDATE clause_resolutions SET reason = 'x'")), {"clause_resolutions"}),
        (lambda: db._run(lambda c: c.execute("DELETE FROM judge_rounds")), {"judge_rounds"}),
        (lambda: db._run(lambda c: c.execute("TRUNCATE preview_checks")), {"preview_checks"}),
        (lambda: db.save_notice("e" * 64, title="t"), set()),                                     # 대상 밖 표 — 번호 그대로
        (lambda: db.count("uploads"), set()),
    ]
    for i, (step, want) in enumerate(steps):
        step()
        got, seen = _changed(db, seen)
        assert got == want, f"단계 {i}: {got} != {want}"


@needs_db
def test_db_old_trigger_version_is_swapped_on_migrate(db):
    db._run(lambda c: c.execute(f"DROP TRIGGER {S.GEN_TRIGGER} ON judge_rounds"))
    db._run(lambda c: c.execute("CREATE TRIGGER ccj_gen_v0 AFTER INSERT ON judge_rounds FOR EACH STATEMENT EXECUTE FUNCTION ccj_bump_gen()"))
    assert ("judge_rounds", "ccj_gen_v0") in _triggers(db)
    assert db.migrate()
    assert _triggers(db) == sorted((t, S.GEN_TRIGGER) for t in S.GEN_TABLES)


def _drop_gens(s, table=True):
    """되돌리기 순서 — 트리거 → 함수 → 표(docs/14)."""
    def go(c):
        for t in S.GEN_TABLES:
            c.execute(f"DROP TRIGGER IF EXISTS {S.GEN_TRIGGER} ON {t}")
        c.execute("DROP FUNCTION IF EXISTS ccj_bump_gen()")
        if table:
            c.execute("DROP TABLE IF EXISTS cache_gen")
    s._run(go)


@needs_db
def test_db_concurrent_migrate_builds_one_set(db):
    _drop_gens(db)
    stores = [S.Store(TEST_URL, schema=db.schema) for _ in range(4)]
    out, gate = [], threading.Barrier(len(stores))

    def go(s):
        gate.wait()
        out.append(s.migrate())
    threads = [threading.Thread(target=go, args=(s,)) for s in stores]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for s in stores:
        s.close()
    assert out == [True] * 4
    assert _triggers(db) == sorted((t, S.GEN_TRIGGER) for t in S.GEN_TABLES)
    db.mark_judged(SHA, A)
    assert db.cache_gens()["judge_rounds"] > 0


@needs_db
def test_db_reader_sees_old_number_and_records_until_commit(db, d):
    import psycopg
    for j in (A, B):
        CR.record(db, d, SHA, *OUTSIDE, CR.NOT_CONDITION, "session", j)
    before = db.cache_gens()
    with psycopg.connect(TEST_URL) as w:                                         # 쓰는 쪽 연결(트랜잭션 — 아직 커밋 안 함)
        w.execute(f'SET search_path TO "{db.schema}"')
        w.execute("UPDATE clause_resolutions SET status = 'revoked' WHERE judge = %s", (B,))
        assert db.cache_gens() == before                                         # 커밋 전 — 옛 번호
        assert {r.judge for r in db.resolutions_for(SHA)} == {A, B}             # 옛 기록(옛 번호로 기억해도 맞음)
        w.commit()
    assert db.cache_gens()["clause_resolutions"] > before["clause_resolutions"]  # 커밋 뒤 — 새 번호, 다음 요청이 다시 읽음
    assert {r.judge for r in db.resolutions_for(SHA)} == {A}


@needs_db
def test_db_rollback_order_keeps_writes_working_and_api_falls_back(db, d):
    _drop_gens(db)
    assert db.cache_gens() is S.GENS_MISSING and _triggers(db) == []
    assert db.mark_judged(SHA, A) and CR.record(db, d, SHA, *IN_AREA, CR.NOT_CONDITION, "session", A) is not None
    assert db.migrate() and db.cache_gens() == {t: 0 for t in S.GEN_TABLES}   # 다시 켜면 처음부터
    db._run(lambda c: c.execute("DROP TABLE cache_gen"))                       # 순서를 어겨 표만 지워도 — 쓰기는 막지 않음
    assert db.mark_judged(SHA, B) and db.cache_gens() is S.GENS_MISSING


@needs_db
def test_db_api_shows_revoke_on_next_request(db, d, monkeypatch):
    _use(monkeypatch, db)
    _dictionary(db, d)
    assert api._with_resolutions(d, SHA).unclassified == [IN_AREA]
    assert api._with_resolutions(d, SHA).unclassified == [IN_AREA]
    CR.revoke_judge(db, B)                                                      # 트리거가 번호를 올림 — 시계는 그대로
    assert api._with_resolutions(d, SHA).unclassified == d.unclassified


@needs_db
def test_db_revoked_resolutions_for_exposure(db, d):
    assert db.revoked_resolutions() == []
    for j in (A, B):
        CR.record(db, d, SHA, *IN_AREA, CR.NOT_CONDITION, "session", j)
    db.revoke_judge(A)
    got = db.revoked_resolutions()
    assert [r["sha256"] for r in got] == [SHA] and got[0]["revoked_at"] >= got[0]["created_at"]


def test_migrate_schema_sets_lock_timeout_first():
    """표 만들기는 lock_timeout을 먼저 — 긴 트랜잭션 뒤에서 AccessExclusive를 기다리며 읽기까지 막지 않게(검토 권고 12-12, DB 없이 확인)."""
    seen = []

    class Conn:
        def transaction(self):
            import contextlib
            return contextlib.nullcontext()

        def execute(self, sql, params=None):
            seen.append(sql)
    S.Store._migrate_schema(Conn())
    assert seen[0] == "SET LOCAL lock_timeout = '10s'" and "pg_advisory_xact_lock" in seen[1] and seen[2] == S.SCHEMA
