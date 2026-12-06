"""저장소 값 확인(12-06 assert 정리) — store.py의 assert 5곳을 DB에 손대기 전의 명시적 확인으로 바꿨다.

- assert는 `python -O`면 사라져 틀린 값이 그대로 저장된다(DB 표에 허용 값 제약이 없고, count는 항목 이름을 SQL 글에 넣는다).
- 살아 있어도 _safe가 'DB 실패'로 삼켜 enqueue는 '이미 대기 중'(False), 판정자 되돌리기는 '저장소에서 실패'처럼 보였다.
이제 틀린 값은 StoreMisuse(프로그램 실수)로 드러나고, DB 없는 시험(NullStore)에서도 같은 확인을 한다.
"""
import os
import subprocess
import sys
import uuid
from pathlib import Path

import clause_resolution as CR
import pytest
import store as S

SRC = Path(__file__).resolve().parent.parent / "src"
TEST_URL = os.environ.get("TEST_DATABASE_URL", "").strip()

BAD_CALLS = [
    ("enqueue", ("a" * 64, "enhanse")),
    ("count", ("uplods",)),
    ("close_job", (1, "closed")),
    ("set_resolution_status", (1, "approved")),
    ("revoke_judge_cascade", ("j", [(1, CR.PROPOSED), (2, CR.ACTIVE)])),   # 짝 기록은 처음 상태(제안·잠정)로만 되돌린다
]


@pytest.mark.parametrize("name,args", BAD_CALLS, ids=[c[0] for c in BAD_CALLS])
def test_null_store_rejects_wrong_values(name, args):
    """DB 없는 시험에서도 오타가 드러난다 — 예전에는 NullStore가 아무 값이나 받아 API 시험이 오타를 못 잡았다."""
    with pytest.raises(S.StoreMisuse, match="허용하지 않는 값"):
        getattr(S.NullStore(), name)(*args)


def test_null_store_accepts_allowed_values():
    s = S.NullStore()
    assert s.enqueue("a" * 64, "enhance") is False
    assert all(s.count(w) is False for w in S.USAGE)
    assert all(s.close_job(1, st) is False for st in S.JOB_CLOSE)
    assert all(s.set_resolution_status(1, st) is False for st in (CR.PROPOSED, CR.PROVISIONAL, CR.ACTIVE, CR.REVOKED))
    assert s.revoke_judge_cascade("j", [(1, CR.PROPOSED), (2, CR.PROVISIONAL)]) == {"demoted": 0, "revoked": 0, "rounds": 0}


def test_misuse_is_a_value_error():
    assert issubclass(S.StoreMisuse, ValueError)


def test_check_survives_python_optimize():
    """`python -O`(assert 제거)에서도 확인이 남는다 — assert였다면 이 호출은 조용히 통과했다."""
    code = ("import store as S\n"
            "try:\n    S.NullStore().count('uplods')\nexcept S.StoreMisuse:\n    print('rejected')\n"
            "else:\n    print('accepted')\n")
    env = dict(os.environ, PYTHONPATH=str(SRC) + os.pathsep + os.environ.get("PYTHONPATH", ""), PYTHONIOENCODING="utf-8")
    out = subprocess.run([sys.executable, "-O", "-c", code], capture_output=True, text=True, env=env, timeout=120)
    assert out.stdout.strip() == "rejected", out.stderr


@pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL 없음 — 실제 DB 시험은 CI(postgres 서비스)에서")
def test_db_store_raises_instead_of_default_and_writes_nothing():
    """실제 DB: 틀린 값은 기본값(False·None)으로 숨지 않고 StoreMisuse — DB에 아무것도 쓰지 않고, 연결도 장애로 끊지 않는다."""
    schema = "t_" + uuid.uuid4().hex[:10]
    s = S.Store(TEST_URL, schema=schema)
    try:
        assert s.migrate()
        conn = s._conn
        for name, args in BAD_CALLS:
            with pytest.raises(S.StoreMisuse):
                getattr(s, name)(*args)
        assert s._conn is conn and s.available                       # DB 장애로 다루지 않음(연결 유지, 쉬는 시간 없음)
        assert s.usage() == []                                        # count('uplods')가 아무것도 더하지 않음
        assert s._run(lambda c: c.execute("SELECT count(*) FROM jobs").fetchone()[0]) == 0
        assert s.count("uploads") and s.usage()[0]["uploads"] == 1    # 허용 값은 그대로 동작
    finally:
        s._run(lambda c: c.execute(f'DROP SCHEMA "{schema}" CASCADE'))
        s.close()
