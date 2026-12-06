"""API 공용 판정 완료 표(12-06 판정 기록 정리 ②, 사용자 결정 최종안 — api/main._shared_rounds).

공고마다 판정 완료 표 전체와 완료 판정자를 따로 읽던 것을 프로세스 공용 표(1분에 한 번)로 바꿨다. 확인하는 것:
- 판정 결과가 '공고마다 모두 다시 읽기'와 같다(두 판정자 규칙·문장 사전·판정 완료 전).
- 공고마다 DB 질의 1번(해소 기록), 표는 한 번만.
- 표가 바뀌면(다른 공고의 판정 완료·되돌리기) 모든 공고가 다음 요청에 새 기록으로 — 표와 기록이 어긋난 채 쓰이지 않음.
- 읽기 실패면 직전 표를 지키고 곧 다시 시도, 저장소가 바뀌면 다시 읽음, 동시 갱신은 한 번만 읽음.
"""
import logging
import sys
import threading
import time
import uuid
from pathlib import Path

import clause_resolution as CR
import pytest
import store as S
from test_r3_dual import A, B, OTHER, SHA, TEST_URL, THIRD, DualStore, IN_AREA, OUTSIDE, _vote, _vote_at, base, d  # noqa: F401

pytest.importorskip("fastapi")
ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import api.main as api  # noqa: E402


class Counting(DualStore):
    """질의 횟수를 세는 저장소 — fail이면 표 읽기 실패(None), slow면 표 읽기에 시간이 걸림."""

    def __init__(self, fail=False, slow=0.0):
        super().__init__()
        self.calls = {"resolutions_for": 0, "judge_rounds_or_none": 0, "judged_by": 0, "judge_rounds": 0}
        self.fail, self.slow = fail, slow

    def resolutions_for(self, sha, template=""):
        self.calls["resolutions_for"] += 1
        return super().resolutions_for(sha, template)

    def judged_by(self, sha):
        self.calls["judged_by"] += 1
        return super().judged_by(sha)

    def judge_rounds(self):
        self.calls["judge_rounds"] += 1
        return super().judge_rounds()

    def judge_rounds_or_none(self):
        self.calls["judge_rounds_or_none"] += 1
        if self.slow:
            time.sleep(self.slow)
        return None if self.fail else super().judge_rounds()


@pytest.fixture(autouse=True)
def fresh_caches():
    def reset():
        api._resolutions.clear()
        api._rounds.update(store=None, at=None, ttl=api.ROUNDS_TTL, data=None)
    reset()
    yield
    reset()


def _use(monkeypatch, s):
    monkeypatch.setattr(api, "get_store", lambda: s)
    return s


def _expire_table(seconds=None):
    api._rounds["at"] -= (api._rounds["ttl"] if seconds is None else seconds) + 1


def _old_way(s, d, sha=SHA):
    """바꾸기 전 계산 — 공고마다 해소 기록·완료 판정자·표 전체를 모두 새로 읽음."""
    return CR.apply(d, sha, DualStore.resolutions_for(s, sha, d.template or ""), done=DualStore.judged_by(s, sha),
                    rounds=DualStore.judge_rounds(s))


def _view(d, sha=SHA):
    return api._with_resolutions(d, sha)


def _same(a, b):
    return (a.unclassified, a.resolved, getattr(a, "widening", None)) == (b.unclassified, b.resolved, getattr(b, "widening", None))


def test_same_result_as_reading_everything_each_time(d, monkeypatch):
    """두 판정자 규칙·문장 사전·판정 완료 전·갈림·되돌리기 — 단계마다 공용 표 계산이 '모두 다시 읽기'와 같다."""
    s = _use(monkeypatch, Counting())
    steps = [
        lambda: _vote(s, d, IN_AREA, CR.NOT_CONDITION, A),                    # 판정 완료 전(기록만)
        lambda: s.mark_judged(SHA, A),                                         # 한 판정자 완료
        lambda: (_vote(s, d, IN_AREA, CR.NEW_CONDITION, B), s.mark_judged(SHA, B)),   # 갈림
        lambda: _vote_at(s, d, OTHER, OUTSIDE, CR.NOT_CONDITION, A),           # 다른 공고 — 사전 재료
        lambda: _vote_at(s, d, OTHER, OUTSIDE, CR.NOT_CONDITION, B),
        lambda: _vote_at(s, d, THIRD, OUTSIDE, CR.NOT_CONDITION, A),
        lambda: _vote_at(s, d, THIRD, OUTSIDE, CR.NOT_CONDITION, B, done=False),   # 끊긴 실행 — 사전에 안 셈
        lambda: s.mark_judged(THIRD, B),                                       # 이제 사전으로 풀림
        lambda: CR.revoke_judge(s, B),                                         # 되돌리기
    ]
    seen = set()
    for step in steps:
        step()
        api._rounds["at"] = None                                               # 단계마다 새로 읽게(캐시 효과는 아래 시험들이 따로)
        got, want = _view(d), _old_way(s, d)
        assert _same(got, want)
        seen.add((tuple(got.unclassified), tuple((r.via, r.status) for r in got.resolved)))
    assert len(seen) >= 3                                                      # 결과가 실제로 여러 갈래였다(보류·갈림·사전 — 시험이 의미 있게)


def test_one_query_per_notice_and_the_table_once(d, monkeypatch):
    s = _use(monkeypatch, Counting())
    for sha in (SHA, OTHER, THIRD):
        _view(d, sha)
    assert s.calls == {"resolutions_for": 3, "judge_rounds_or_none": 1, "judged_by": 0, "judge_rounds": 0}
    for sha in (SHA, OTHER, THIRD):
        _view(d, sha)
    assert s.calls["resolutions_for"] == 3 and s.calls["judge_rounds_or_none"] == 1      # 1분 안 — 다시 읽지 않음


def test_unchanged_table_keeps_each_notice_cache(d, monkeypatch):
    s = _use(monkeypatch, Counting())
    _view(d)
    gen = api._rounds["gen"]
    _expire_table()
    _view(d)
    assert s.calls["judge_rounds_or_none"] == 2 and api._rounds["gen"] == gen and s.calls["resolutions_for"] == 1


def test_another_notice_finishing_refreshes_this_notice_at_once(d, monkeypatch):
    """다른 공고의 판정 완료로 문장 사전이 바뀌는 경우 — 이 공고의 기록 묶음(1분 캐시)이 아직 새것이어도 표가 바뀌면 다시 읽는다."""
    s = _use(monkeypatch, Counting())
    for j in (A, B):
        _vote_at(s, d, OTHER, OUTSIDE, CR.NOT_CONDITION, j)
    assert _view(d).unclassified == d.unclassified                            # 사전 재료 1건 — 아직
    for j in (A, B):
        _vote_at(s, d, THIRD, OUTSIDE, CR.NOT_CONDITION, j)                    # 새 기록 + 판정 완료(이 공고 캐시엔 없음)
    reads = s.calls["resolutions_for"]                                         # (기록 저장도 내부에서 해소 기록을 읽으므로 여기서 다시 셈)
    _expire_table()                                                            # 공용 표만 1분 지남 — 이 공고 묶음은 아직 새것
    assert _view(d).unclassified == [IN_AREA]                                  # 표가 바뀜 → 묶음도 새로 → 사전으로 풀림
    assert s.calls["resolutions_for"] == reads + 1


def test_revoke_brings_the_hold_back_on_next_table_read(d, monkeypatch):
    s = _use(monkeypatch, Counting())
    for sha in (OTHER, THIRD):
        for j in (A, B):
            _vote_at(s, d, sha, OUTSIDE, CR.NOT_CONDITION, j)
    assert _view(d).unclassified == [IN_AREA]
    CR.revoke_judge(s, B)
    _expire_table()
    assert _view(d).unclassified == d.unclassified


def test_read_failure_keeps_previous_table_and_retries_soon(d, monkeypatch):
    s = _use(monkeypatch, Counting())
    for j in (A, B):
        _vote(s, d, IN_AREA, CR.NOT_CONDITION, j)
        s.mark_judged(SHA, j)
    before = _view(d)
    assert before.unclassified == [OUTSIDE]
    gen = api._rounds["gen"]
    s.fail = True
    _expire_table()
    assert _same(_view(d), before) and api._rounds["gen"] == gen               # 빈 표로 믿지 않음 — 직전 표
    assert api._rounds["ttl"] == api.ROUNDS_RETRY
    _view(d)
    assert s.calls["judge_rounds_or_none"] == 2                                # 10초 안 — 다시 두드리지 않음
    s.fail = False
    _expire_table(api.ROUNDS_RETRY)
    assert _same(_view(d), before) and s.calls["judge_rounds_or_none"] == 3 and api._rounds["ttl"] == api.ROUNDS_TTL


def test_read_failure_without_previous_table_judges_without_records(d, monkeypatch):
    s = _use(monkeypatch, Counting(fail=True))
    for j in (A, B):
        _vote(s, d, IN_AREA, CR.NOT_CONDITION, j)
        s.mark_judged(SHA, j)
    got = _view(d)
    want = CR.apply(d, SHA, DualStore.resolutions_for(s, SHA, d.template), done=frozenset(), rounds={})
    assert _same(got, want)                                                    # 완료 정보 없이 — 바꾸기 전 코드가 표 읽기 실패 때 하던 계산과 같음


def test_store_change_rereads_and_drops_old_notice_cache(d, monkeypatch):
    s1 = Counting()
    for j in (A, B):
        _vote(s1, d, IN_AREA, CR.NOT_CONDITION, j)
        s1.mark_judged(SHA, j)
    _use(monkeypatch, s1)
    assert _view(d).unclassified == [OUTSIDE]
    s2 = _use(monkeypatch, Counting())
    assert _view(d).unclassified == d.unclassified                            # 옛 저장소의 표·기록이 남지 않음
    assert s2.calls["judge_rounds_or_none"] == 1 and s2.calls["resolutions_for"] == 1
    _use(monkeypatch, S.NullStore())
    assert _view(d) is d


def test_concurrent_refresh_reads_once(monkeypatch):
    s = Counting(slow=0.2)
    out = []
    threads = [threading.Thread(target=lambda: out.append(api._shared_rounds(s))) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert s.calls["judge_rounds_or_none"] == 1 and len({gen for _, gen in out}) == 1


def test_large_table_warns(monkeypatch, caplog):
    s = Counting()
    s.mark_judged(SHA, A)
    monkeypatch.setattr(api, "ROUNDS_WARN", 0)
    with caplog.at_level(logging.WARNING, logger="ccj.api"):
        api._shared_rounds(s)
    assert "좁혀 읽기" in caplog.text


def test_null_store_rounds_or_none_follows_judge_rounds():
    assert S.NullStore().judge_rounds_or_none() == {}
    s = DualStore()
    s.mark_judged(SHA, A)
    assert s.judge_rounds_or_none() == s.judge_rounds() == {SHA: {A: None}}  # 시험용 가짜는 judge_rounds만 고쳐도 따라옴


@pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL 없음 — 실제 DB 시험은 CI(postgres 서비스)에서")
def test_db_rounds_or_none_tells_failure_from_empty():
    schema = "t_" + uuid.uuid4().hex[:10]
    s = S.Store(TEST_URL, schema=schema)
    try:
        assert s.judge_rounds_or_none() is None and s.judge_rounds() == {}   # 표가 없음(읽기 실패) — 빈 표와 구별
        assert s.migrate()
        assert s.judge_rounds_or_none() == {}                                 # 진짜 빈 표
        s.mark_judged(SHA, A)
        got = s.judge_rounds_or_none()
        assert got == s.judge_rounds() and set(got) == {SHA} and set(got[SHA]) == {A}
    finally:
        s._run(lambda c: c.execute(f'DROP SCHEMA "{schema}" CASCADE'))
        s.close()
