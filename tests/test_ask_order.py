"""추가 질문 순서가 프로세스마다 같아야 한다 — 건수가 같은 항목을 set 순회 순서(문자열 해시 시드)로 두면
같은 입력에도 서버마다 다른 질문이 나온다(화면 세션 발견, 2026-12-12)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import matcher

ROOT = Path(__file__).resolve().parents[1]

# 화면 세션이 본 입력: 소득 '잘 모르겠어요', 집 '모름', 첫 입력에서 뺀 항목은 null
PROBE = r"""
import json, sys
sys.path.insert(0, "src")
import matcher, notices_data, profile_io
d = {"schema": "ccj-profile/1", "master": {"birth_date": "1995-03-01"},
     "common": {"marital_status": "미혼", "residence_area": "서울특별시",
                "household_size": None, "has_subscription_account": None, "children_birth_dates": None}}
ms = matcher.match_all(profile_io.master_from_dict(d), notices_data.ALL_NOTICES)
print(json.dumps(list(matcher.missing_fields(ms).items())))
"""


def _order(seed: str):
    env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run([sys.executable, "-c", PROBE], cwd=ROOT, env=env, capture_output=True,
                         text=True, encoding="utf-8", check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_question_order_same_across_hash_seeds():
    a, b = _order("1"), _order("4")      # 고치기 전 코드에서 이 두 시드는 순서가 달랐다
    assert a == b
    counts = [n for _, n in a]
    assert any(x == y for x, y in zip(counts, counts[1:])), "동점이 없으면 이 시험이 순서 흔들림을 못 잡는다"


def test_ties_follow_field_labels_order():
    order = list(matcher.FIELD_LABELS)
    ranks = [matcher._ask_rank(f) for f in ("total_assets", "monthly_income", "zzz_unknown", "household_size")]
    assert sorted(ranks) == [matcher._ask_rank(f) for f in ("monthly_income", "total_assets", "household_size", "zzz_unknown")]
    assert order.index("monthly_income") < order.index("household_size")
