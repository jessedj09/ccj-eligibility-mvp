# -*- coding: utf-8 -*-
"""첫 화면 '지금 모집 중' 요약 — src/live_summary.py, GET /live/summary(베타 UX v5 B3, 2026-12-12)."""
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "tools")]
os.environ.setdefault("CCJ_STORE", "off")

import find as F  # noqa: E402
import live_notices as L  # noqa: E402
import live_summary as S  # noqa: E402
from profile_io import master_from_dict  # noqa: E402
from schedule import KST  # noqa: E402

AT = datetime(2026, 11, 10, 12, 0, tzinfo=KST)
YOUTH = {"schema": "ccj-profile/1",
         "master": {"birth_date": "1998-03-01", "home_self": "무주택", "home_household": "무주택",
                    "income_household": 3_000_000, "assets_household": 50_000_000, "car_household": 0},
         "common": {"marital_status": "미혼", "household_size": 1, "house_head_status": "세대주", "residence_area": "서울특별시"}}


def row(title, kind, ext, announced="2026-11-05", start="2026-11-09", end="2026-11-20", issuer="LH", region="경기도",
        status="공고중"):
    return {"source": "lh", "external_id": ext, "title": title, "issuer": issuer, "kind": kind, "region": region,
            "announced": date.fromisoformat(announced), "window_start": start and date.fromisoformat(start),
            "window_end": end and date.fromisoformat(end), "status": status, "url": f"https://example.test/{ext}",
            "program": None, "template": None, "registered_id": None, "route": None, "detail_key": {},
            "last_seen": AT - timedelta(hours=2)}


ROWS = [
    row("인천논현2단지 국민임대주택 예비입주자 모집 공고", "국민임대", "A1", region="인천광역시", end="2026-11-12"),
    row("남양주별내 국민임대주택 예비입주자 모집 공고", "국민임대", "A2", end="2026-11-11"),
    row("화성동탄 국민임대주택 예비입주자 모집 공고", "국민임대", "A3", end="2026-11-10"),
    row("과천지식정보타운 S12블록 행복주택 입주자 모집공고", "행복주택", "A4", announced="2026-10-28", start="2026-11-09",
        end="2026-11-11"),                                                      # 등록 공고 N27
    row("○○ 공공지원 민간임대 입주자 모집", "민간임대", "A5", end="2026-11-30"),     # 판정하지 않는 사업
    row("△△ 영구임대주택 예비입주자 모집", "영구임대", "A6", start="2026-11-14", end="2026-11-18"),   # 접수 예정
    row("□□ 공공분양주택 입주자 모집", "공공분양", "A7", end="2026-11-01"),         # 마감 — 빠짐
    row("◇◇ 통합공공임대 입주자 모집", "통합공공임대", "A8", start=None, end=None, status="공고중"),   # 일정 못 읽음
]


def summary(rows=ROWS, **kw):
    return S.summarize(F.relink(rows), AT, **kw)


def test_count_is_the_same_list_as_find():
    """공고 수 = 흥신소가 보는 목록(지역·유형 거르기 없이)과 같다."""
    out = summary()
    found = F.find_open(master_from_dict(YOUTH), F.relink(ROWS), AT)
    assert out["count"] == len(found["items"]) and out["count"] >= 7       # 마감한 A7만 빠짐(+ 접수 중 등록 공고)
    assert out["at"] == AT.isoformat() and out["live_ok"] is True


def test_four_cards_nearest_deadline_mixed_programs():
    out = summary()
    cards = out["cards"]
    assert len(cards) == S.CARDS
    titles = [c["title"] for c in cards]
    # 마감이 가장 가까운 국민임대 셋이 다 들어오지 않고 사업마다 하나씩 먼저
    assert sum("국민임대" in t for t in titles) == 1 and titles[0].startswith("화성동탄")
    assert any("행복주택" in t for t in titles)
    deadlines = [c["deadline"] or "9999" for c in cards]
    assert deadlines == sorted(deadlines)                                   # 마감 순서
    keys = [S._program(r) for r in S.pick(S.open_rows(F.relink(ROWS), AT), AT.date())]
    assert len(set(keys)) == len(keys)                                      # 사업이 넉넉하면 모두 다른 사업
    assert S._program({"program": "행복주택"}) == S._program({"program": "행복주택(신혼희망타운)"})
    for c in cards:
        assert set(c) == {"org", "region", "type", "title", "badge", "urgent", "deadline", "url", "sha", "notice_id"}


def test_fills_with_same_program_when_few_programs():
    rows = [row(f"단지{i} 국민임대주택 예비입주자 모집 공고", "국민임대", f"B{i}", end=f"2026-11-{12 + i}") for i in range(5)]
    picked = S.pick(F.relink(rows), AT.date())                 # 사업이 하나뿐이면 남은 것을 마감 순서로 채운다
    assert [r["external_id"] for r in picked] == ["B0", "B1", "B2", "B3"]


def test_badges():
    sch = lambda code, days=None, start=None, end=None: {"code": code, "days": days, "start": start, "end": end}  # noqa: E731
    assert S.badge(sch("open", 2, end="2026-11-12")) == {"badge": "마감 D-2", "urgent": True}
    assert S.badge(sch("open", 0, end="2026-11-10")) == {"badge": "오늘 마감", "urgent": True}
    assert S.badge(sch("open", 3, end="2026-11-13")) == {"badge": "마감 D-3", "urgent": True}
    assert S.badge(sch("open", 4, end="2026-11-14")) == {"badge": "11.14 마감", "urgent": False}
    assert S.badge(sch("upcoming", 4, start="2026-12-14", end="2026-12-18")) == {"badge": "12.14 접수", "urgent": False}
    assert S.badge(sch("unknown")) == {"badge": "일정은 공고문 확인", "urgent": False}


def test_registered_gets_notice_id_and_sha_only_for_judgeable_template_rows():
    asked = []

    def sha_of(r):
        asked.append(r["external_id"])
        return "f" * 64
    out = summary(sha_of=sha_of)
    by = {c["title"][:4]: c for c in out["cards"]}
    happy = next(c for c in out["cards"] if "행복주택" in c["title"])
    assert happy["notice_id"] == "N27" and happy["sha"] is None             # 등록 공고 — 지문을 묻지 않는다
    assert "A4" not in asked and "A5" not in asked                          # 판정 틀이 없는 사업도 묻지 않는다
    assert any(c["sha"] == "f" * 64 for c in out["cards"])                   # 판정 틀이 있는 수집 공고만
    assert by


def test_first_come_and_relaxed_rows_get_no_sha():
    r = F.relink([row("화성동탄 국민임대주택 예비입주자 모집 공고", "국민임대", "C1", end="2026-11-12")])[0]
    assert r.get("template")
    r["route"] = L.FIRST_COME_ROUTE
    out = S.summarize([r], AT, sha_of=lambda _r: "f" * 64)
    card = next(c for c in out["cards"] if c["title"].startswith("화성동탄"))
    assert card["sha"] is None


def test_store_down_lists_registered_only():
    out = S.summarize(F.relink(ROWS), AT, live_ok=False)
    assert out["live_ok"] is False
    assert all(c["notice_id"] for c in out["cards"])                        # 등록 공고만(수집 목록을 못 읽음)


# ------------------------------------------------------------------ API
def _client():
    from fastapi.testclient import TestClient
    from api.main import app
    return TestClient(app)


def test_api_without_store(monkeypatch):
    import api.main as M
    monkeypatch.setattr(M, "_live", dict(M._live, t=0.0))       # 앞 시험이 남긴 목록 기억을 쓰지 않게
    j = _client().get("/live/summary", params={"at": AT.isoformat()}).json()
    assert j["live_ok"] is False and isinstance(j["count"], int) and len(j["cards"]) <= S.CARDS


class _Reader:
    """저장소 대역 — 읽기만 하는지 본다."""
    available = True

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def f(*a, **k):
            self.calls.append(name)
            if name == "live_notices":
                return list(ROWS)
            if name in ("demoted_programs", "preview_stopped", "preview_stopped_or_none"):
                return frozenset()
            if name == "cache_gens":
                return {}
            return [] if name in ("analyzed_notices",) else None
        return f


def test_api_reads_only_and_matches_find(monkeypatch):
    import api.main as M
    spy = _Reader()
    monkeypatch.setattr(M, "get_store", lambda: spy)
    monkeypatch.setattr(M, "_live", dict(M._live, t=0.0))       # 목록 기억 전체를 시험 동안만 — 다른 시험에 남기지 않게
    c = _client()
    j = c.get("/live/summary", params={"at": AT.isoformat()}).json()
    found = c.post("/find", json={"profile": YOUTH, "at": AT.isoformat()}).json()
    assert j["live_ok"] is True and j["count"] == len(found["items"])
    assert len(j["cards"]) == S.CARDS
    assert set(spy.calls) <= {"live_notices", "analyzed_notices", "demoted_programs", "preview_stopped",
                              "preview_stopped_or_none", "cache_gens"}


def test_api_sha_only_when_analysis_is_judgeable(monkeypatch):
    """분석으로 이어져도 판정할 수 없으면(분석 없음·초안 판정 없음·사업 멈춤) sha를 주지 않는다 — 흥신소와 같은 조건."""
    import api.main as M
    import find
    spy = _Reader()
    monkeypatch.setattr(M, "get_store", lambda: spy)
    monkeypatch.setattr(M, "_live", dict(M._live, t=0.0))       # 목록 기억 전체를 시험 동안만 — 다른 시험에 남기지 않게
    monkeypatch.setattr(find, "match_analyzed", lambda row, cands, peers=None: "a" * 64)

    class D:
        notice, template, program = object(), "lh.national_rental", "국민임대"
    monkeypatch.setattr(find, "region_clash", lambda d, row: None)
    monkeypatch.setattr(M, "_draft_for", lambda sha: D())
    monkeypatch.setattr(M, "_paused", lambda d, store: None)
    monkeypatch.setenv(M.PUBLIC_ENV, "1")
    shas = {c["sha"] for c in _client().get("/live/summary", params={"at": AT.isoformat()}).json()["cards"]}
    assert "a" * 64 in shas
    monkeypatch.delenv(M.PUBLIC_ENV)               # 자동 판정 공개 전 — /target이 열지 못하므로 카드도 sha 없이(공식 공고로)
    shas = {c["sha"] for c in _client().get("/live/summary", params={"at": AT.isoformat()}).json()["cards"]}
    assert shas == {None}
    monkeypatch.setenv(M.PUBLIC_ENV, "1")
    monkeypatch.setattr(M, "_paused", lambda d, store: "멈춤")
    shas = {c["sha"] for c in _client().get("/live/summary", params={"at": AT.isoformat()}).json()["cards"]}
    assert shas == {None}
    monkeypatch.setattr(M, "_paused", lambda d, store: None)
    monkeypatch.setattr(M, "_draft_for", lambda sha: None)
    shas = {c["sha"] for c in _client().get("/live/summary", params={"at": AT.isoformat()}).json()["cards"]}
    assert shas == {None}


def test_api_cache_control(monkeypatch):
    """첫 화면을 열 때마다 불린다 — 1분 다시 쓰기(검토 권고 12-12)."""
    import api.main as M
    monkeypatch.setattr(M, "_live", dict(M._live, t=0.0))
    r = _client().get("/live/summary", params={"at": AT.isoformat()})
    assert r.status_code == 200 and r.headers["cache-control"] == "public, max-age=60"
