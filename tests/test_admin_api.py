# -*- coding: utf-8 -*-
"""test_admin_api.py — 서비스 관리(관리자) API(api/admin_api.py, 2026-12-08 사용자 결정).

- 관리자 = 회원 로그인 + 이메일이 CCJ_ADMIN_EMAILS에 있음. 메일 단계 인증이 없으므로 **비관리자(로그인 안 함·잘못된 토큰·일반 회원)는
  앱의 모든 /admin 경로에서 같은 404**인지 경로를 전수로 확인한다(새 경로를 더해도 이 시험이 잡는다).
- 쓰는 것은 사업 자동 판정 멈춤·켜기(store.set_demoted) 하나. 회원 목록은 이메일·가입일·마지막 로그인·저장한 조건 수만(조건 내용·비밀번호 해시 없음).
- 운영 DB는 쓰지 않는다 — 저장소는 가짜(FakeStore), 회원은 MemoryRepo.
"""
import logging
import re
from datetime import date, datetime, timedelta, timezone

import accounts as A
import pytest
import store as S
from fastapi.testclient import TestClient
from mailer import MemoryMailer
from test_accounts import CONSENTS, KEY, PROFILE, Clock, signup

import api.accounts_api as AA
import api.admin_api as AD
import api.main as api

ADMIN, OTHER = "boss@example.com", "user@example.com"


class FakeStore:
    available = True
    url = "fake"

    def __init__(self):
        self.demoted = {}

    def program_health(self):
        return [{"program": t, "compared": 5, "same": 4, "cautious": 1, "danger": 0, "demoted_at": at}
                for t, at in self.demoted.items()]

    def set_demoted(self, t, on):
        self.demoted[t] = datetime(2026, 12, 8, tzinfo=timezone.utc) if on else None

    def usage(self, days):
        return [{"day": date(2026, 12, 8), "uploads": 3, "judged": 2, "unjudged": 1}]


@pytest.fixture
def env(monkeypatch):
    clock, mail = Clock(), MemoryMailer()
    acc = A.Accounts(A.MemoryRepo(), mail, A.Cipher(KEY), clock)
    AA.reset_accounts(acc)
    fake = FakeStore()
    monkeypatch.setattr(S, "get_store", lambda *a, **k: fake)
    monkeypatch.setenv(A.ADMIN_ENV, f" Boss@Example.com ,someone@x.kr")
    c = TestClient(api.app)
    boss = signup(c, mail, clock, email=ADMIN)
    user = signup(c, mail, clock, email=OTHER)
    yield c, boss, user, fake, clock
    AA.reset_accounts(None)


def _walk(routes):
    """앱의 모든 경로 — 판에 따라 포함한 라우터를 펼쳐 두거나(APIRoute) 묶어 둔다(FastAPI 0.159: original_router)."""
    for r in routes:
        inner = getattr(r, "original_router", None) or getattr(r, "router", None)
        if inner is not None and hasattr(inner, "routes") and not hasattr(r, "methods"):
            yield from _walk(inner.routes)
        else:
            yield r


def admin_routes():
    out = set()
    for r in _walk(api.app.routes):
        if getattr(r, "path", "").startswith("/admin"):
            for m in r.methods - {"HEAD", "OPTIONS"}:
                out.add((m, r.path.replace("{template}", "lh.permanent_rental")))
    schema = {(m.upper(), p.replace("{template}", "lh.permanent_rental"))
              for p, ops in api.app.openapi()["paths"].items() if p.startswith("/admin") for m in ops}
    assert schema <= out                     # 경로 목록을 놓치지 않았는지(문서에 나온 /admin 경로는 모두 포함)
    return sorted(out)


def test_every_admin_route_is_404_for_non_admins(env):
    c, boss, user, fake, clock = env
    routes = admin_routes()
    assert {p for _m, p in routes} >= {"/admin/programs", "/admin/notices", "/admin/usage", "/admin/members",
                                       "/admin/programs/lh.permanent_rental/pause", "/admin/programs/lh.permanent_rental/resume"}
    for m, p in routes:
        for h in ({}, {"Authorization": "Bearer nope"}, {"Authorization": "Basic x"}, user):
            r = c.request(m, p, headers=h)
            assert r.status_code == 404 and r.json()["detail"] == AD.NOT_FOUND, (m, p, h, r.text)
    assert fake.demoted == {}                       # 막힌 요청은 아무것도 바꾸지 않음


def test_admin_flag_in_me_follows_the_email_list(env, monkeypatch):
    c, boss, user, fake, clock = env
    assert c.get("/me", headers=boss).json()["admin"] is True          # 대소문자·공백 무시
    assert c.get("/me", headers=user).json()["admin"] is False
    monkeypatch.setenv(A.ADMIN_ENV, "")                                   # 목록에서 빼면 바로 일반 회원
    assert c.get("/me", headers=boss).json()["admin"] is False
    assert c.get("/admin/programs", headers=boss).status_code == 404


def test_pause_and_resume_a_program(env, caplog):
    import draft
    c, boss, user, fake, clock = env
    items = c.get("/admin/programs", headers=boss).json()["items"]
    assert [i["template"] for i in items] == list(draft.PASSING) and not any(i["paused"] for i in items)
    t = draft.PASSING[0]
    with caplog.at_level(logging.WARNING, logger="ccj.admin"):
        r = c.post(f"/admin/programs/{t}/pause", headers=boss)
    assert r.status_code == 200 and r.json()["paused"] is True and fake.demoted[t] is not None
    assert next(i for i in r.json()["items"] if i["template"] == t)["paused"] is True
    log = " ".join(m.getMessage() for m in caplog.records)
    assert t in log and "멈춤" in log and "@" not in log                  # 감사 기록: 회원 id만(이메일 없음)
    r = c.post(f"/admin/programs/{t}/resume", headers=boss)
    assert r.json()["paused"] is False and fake.demoted[t] is None
    assert c.post("/admin/programs/no.such/pause", headers=boss).status_code == 404


def test_usage_and_members(env):
    c, boss, user, fake, clock = env
    assert c.get("/admin/usage", headers=boss).json()["items"] == [{"day": "2026-12-08", "uploads": 3, "judged": 2, "unjudged": 1}]
    assert c.post("/me/profiles", headers=user, json={"alias": "내 조건", "profile": PROFILE}).status_code == 200
    m = c.get("/admin/members?days=3", headers=boss).json()
    assert m["total"] == 2 and m["active_30d"] == 2 and len(m["signups"]) == 3 and sum(s["count"] for s in m["signups"]) == 2
    assert [i["email"] for i in m["items"]] == [OTHER, ADMIN]               # 최근 가입 순
    assert m["items"][0]["profiles"] == 1 and m["items"][1]["profiles"] == 0
    assert set(m["items"][0]) == {"email", "created_at", "last_login", "profiles"}   # 조건 내용·비밀번호 해시·동의 없음
    assert "1995" not in str(m) and "pw_hash" not in str(m)


def test_notice_status_table(env, monkeypatch):
    import clause_resolution as CR
    import find
    c, boss, user, fake, clock = env
    end = (datetime.now(timezone.utc) + timedelta(days=5)).date().isoformat()
    base = {"source": "lh", "issuer": "LH", "program": "영구임대주택", "region": "충청북도", "window_start": "2026-12-01",
            "window_end": end, "status": "접수중", "url": "https://example.com"}
    ver = __import__("analysis").analysis_version()
    rows = [
        {**base, "external_id": "1", "title": "가 영구임대", "route": "template",
         "detail_key": {"pdf": "p1", "auto": {"pdf": "p1", "ver": ver, "result": "ok", "grade": "auto", "sha": "s1"}}},
        {**base, "external_id": "2", "title": "나 영구임대", "route": "template", "detail_key": {"pdf": "p2"}},
        {**base, "external_id": "3", "title": "다 공공분양", "route": "template",
         "detail_key": {"pdf": "p3", "auto": {"pdf": "p3", "ver": ver, "result": "blocked", "reason": "핵심 빈칸 보류", "sha": "s3"}}},
        {**base, "external_id": "4", "title": "라 행복주택", "route": "registered", "detail_key": {}},
        {**base, "external_id": "5", "title": "마 마감", "route": "template", "status": "접수마감", "detail_key": {}},
    ]
    monkeypatch.setattr(api, "_live_rows", lambda: (rows, [{"sha256": "s1"}], True))
    monkeypatch.setitem(api._live, "peers", [])
    monkeypatch.setattr(find, "match_analyzed", lambda r, a, p=None: "s1" if r["external_id"] == "1" else None)
    monkeypatch.setattr(api, "_draft_for", lambda sha: object())
    monkeypatch.setattr(api, "_paused", lambda d, s: None)
    monkeypatch.setattr(CR, "pending_rounds", lambda s: [({"sha256": "s3"}, 4, {})])
    out = c.get("/admin/notices", headers=boss).json()
    got = {i["title"]: (i["state"], i["grade"], i["reason"], i["judge_waiting"]) for i in out["items"]}
    assert got == {"가 영구임대": ("confirmed", "auto", None, 0), "나 영구임대": ("queued", None, None, 0),
                   "다 공공분양": ("blocked", None, "핵심 빈칸 보류", 4), "라 행복주택": ("registered", None, None, 0)}
    assert out["counts"] == {"confirmed": 1, "queued": 1, "blocked": 1, "registered": 1}
    monkeypatch.setattr(api, "_paused", lambda d, s: "점검 중")              # 사업을 멈추면 확정 대신 '사업 멈춤'
    first = c.get("/admin/notices", headers=boss).json()["items"][0]
    assert first["state"] == "paused" and first["reason"] == "점검 중" and first["state_label"] == AD.STATE_LABEL["paused"]


def test_without_store_reads_are_empty_and_writes_refused(env, monkeypatch):
    """저장소가 없으면(시험·화면 점검·DB 장애) 읽기는 빈 결과 + store=false(화면이 그릴 수 있게), 멈춤·켜기는 503."""
    import draft
    c, boss, user, fake, clock = env
    monkeypatch.setattr(S, "get_store", lambda *a, **k: S.NullStore())
    monkeypatch.setattr(api, "_live_rows", lambda: ([], [], False))
    for path in ("/admin/programs", "/admin/notices", "/admin/usage"):
        r = c.get(path, headers=boss)
        assert r.status_code == 200 and r.json()["store"] is False, path
    assert c.get("/admin/notices", headers=boss).json()["items"] == []
    assert c.post(f"/admin/programs/{draft.PASSING[0]}/pause", headers=boss).status_code == 503
    assert c.get("/admin/members", headers=boss).json()["total"] == 2          # 회원은 회원 저장소(여기선 메모리)


TEST_URL = __import__("os").environ.get("TEST_DATABASE_URL", "").strip()


@pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL 없음(실제 PostgreSQL 시험은 CI에서)")
def test_postgres_member_list():
    import uuid

    import psycopg
    from test_accounts import code_of
    schema = f"acct_admin_{uuid.uuid4().hex[:8]}"
    try:
        clock, mail = Clock(), MemoryMailer()
        acc = A.Accounts(A.PgRepo(TEST_URL, schema=schema), mail, A.Cipher(KEY), clock)
        for email in ("pg1@example.com", "pg2@example.com"):
            acc.signup_start(email, "abcd1234", CONSENTS)
            acc.signup_verify(email, code_of(mail))
            clock.t += timedelta(minutes=2)
        uid = acc.user_of(acc.login("pg1@example.com", "abcd1234").token)
        acc.save_profile(uid, "나", PROFILE)
        acc.save_profile(uid, "둘", PROFILE)
        m = acc.members(days=1)
        assert m["total"] == 2 and [(i["email"], i["profiles"]) for i in m["items"]] == [("pg2@example.com", 0), ("pg1@example.com", 2)]
        assert m["signups"][-1]["count"] == 2
    finally:
        with psycopg.connect(TEST_URL, autocommit=True) as c:
            c.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
