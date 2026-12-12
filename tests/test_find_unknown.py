# -*- coding: utf-8 -*-
"""흥신소 '키 없음 = 모름'(2026-12-12 사용자 승인 B안) — find.unknown_if_missing.

흥신소는 첫 입력을 줄여 받는다. 가구원수·청약통장 키가 빠지면 엔진 기본값(1인·통장 없음)으로 판정해 공공분양 특별공급이
묻지도 않고 '지원 어려움'이 됐다. /find(find_open)에서만 빠진 키를 None(모름)으로 — 값을 준 항목은 그대로, 저장 형식도 그대로."""

import test_find as T  # noqa: E402 — 경로 설정 포함
import find as F  # noqa: E402
import live_notices as L  # noqa: E402
from notices_data import ALL_NOTICES  # noqa: E402
from profile_io import master_from_dict  # noqa: E402

CORE = {"schema": "ccj-profile/1",                       # 흥신소 첫 입력 4개만(생년월일·결혼·소득·사는 곳과 집 소유)
        "master": {"birth_date": "1992-05-01", "home_self": "무주택", "home_household": "무주택",
                   "income_household_min": 4_000_000, "income_household_max": 5_500_000},
        "common": {"marital_status": "혼인중", "residence_area": "서울특별시"}}
NULLS = {k: None for k in F.FIND_UNKNOWN_IF_MISSING}


def _with(common):
    return {**CORE, "common": {**CORE["common"], **common}}


def test_fills_only_missing_keys():
    m = master_from_dict(CORE)
    got = F.unknown_if_missing(m)
    assert all(got.common[k] is None for k in F.FIND_UNKNOWN_IF_MISSING)
    assert "household_size" not in m.common                                  # 받은 프로필은 바꾸지 않는다
    given = master_from_dict(_with({"household_size": 3, "has_subscription_account": True}))
    assert F.unknown_if_missing(given) is given                              # 다 있으면 그대로
    part = F.unknown_if_missing(master_from_dict(_with({"household_size": 2})))
    assert part.common["household_size"] == 2 and part.common["has_subscription_account"] is None


def _registered_rows():
    for nid, n in ALL_NOTICES.items():
        yield {"source": "registered", "external_id": nid, "title": n.title, "issuer": n.meta.get("issuer"), "kind": "",
               "region": "", "announced": n.announcement_date.isoformat(), "window_start": None, "window_end": None,
               "status": "", "url": "", "program": n.meta.get("program"), "template": None, "registered_id": nid,
               "route": L.REGISTERED, "related": []}


def test_missing_keys_no_longer_give_wrong_unlikely():
    """키를 빼면(옛 동작) '지원 어려움'이던 공고가 모름으로 판정하면 확인 필요 — 공공분양 특별공급의 청약통장 조건 등."""
    m = master_from_dict(CORE)
    old = {r["external_id"]: F.judge_row(m, r, T.AT.date())[0] for r in _registered_rows()}
    new = {r["external_id"]: F.judge_row(F.unknown_if_missing(m), r, T.AT.date())[0] for r in _registered_rows()}
    fixed = [k for k in old if old[k]["status3"] == F.S_UNLIKELY and new[k]["status3"] == F.S_CHECK]
    assert fixed, "고칠 대상이 없으면 이 시험이 뜻이 없다"
    assert not [k for k in old if old[k]["status3"] != F.S_UNLIKELY and new[k]["status3"] == F.S_UNLIKELY]   # 새 '어려움' 없음
    assert not [k for k in new if new[k]["status3"] == F.S_ELIGIBLE and old[k]["status3"] != F.S_ELIGIBLE]   # 새 '지원 가능' 없음


def _cards(profile):
    out = F.find_open(master_from_dict(profile), F.relink(T.ROWS), T.AT)
    return {c["key"]: (c["status3"], c["result"], c.get("met")) for c in out["items"]}, out["questions"]


def test_find_open_missing_equals_explicit_null():
    assert _cards(CORE) == _cards(_with(NULLS))


def test_api_find_missing_equals_null():
    c = T._client()
    a = c.post("/find", json={"profile": CORE, "at": T.AT.isoformat()})
    b = c.post("/find", json={"profile": _with(NULLS), "at": T.AT.isoformat()})
    assert a.status_code == b.status_code == 200
    key = lambda r: [(x["key"], x["status3"], x["result"]) for x in r.json()["items"]]   # noqa: E731
    assert key(a) == key(b) and a.json()["questions"] == b.json()["questions"]
