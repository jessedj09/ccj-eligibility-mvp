# -*- coding: utf-8 -*-
"""소득 '대략 고르기' 판정(베타 UX v5 B2, 2026-12-12 사용자 승인) — src/income_range.py.

지킬 것: 범위로 '지원 가능'이면 범위 안 어떤 금액이어도 '지원 가능', '지원 불가'면 어떤 금액이어도 '지원 불가'.
두 끝의 결과가 다르면(기준선에 걸침) 확인 필요 — 정보 부족이면 '정확한 소득'을 묻는다. 정확한 금액이 있으면 범위는 쓰지 않는다.
흥신소(/find — 등록·예비·올린 공고 초안)와 내 조건(/match — matcher)이 같은 계산을 쓴다."""
import glob
import json
from pathlib import Path

import pytest

import test_find as T  # noqa: E402 — 고정 행·프로필(경로 설정 포함)
import find as F  # noqa: E402
import income_range as IR  # noqa: E402
import whatif  # noqa: E402
from matcher import MasterProfile, match_all, missing_fields  # noqa: E402
from notices_data import ALL_NOTICES  # noqa: E402
from profile_io import ProfileFormatError, master_from_dict, master_to_dict  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# 시안 v5 고르기 칸(세대 전체 월소득, 세전 — 원, min 포함·max 미포함)
BUCKETS = [(None, 2_500_000), (2_500_000, 4_000_000), (4_000_000, 5_500_000), (5_500_000, 7_000_000), (7_000_000, None)]
SINGLE = T.YOUTH
FAMILY = {"schema": "ccj-profile/1",
          "master": {"birth_date": "1990-05-01", "home_self": "무주택", "home_household": "무주택",
                     "assets_household": 150_000_000, "car_household": 20_000_000},
          "common": {"marital_status": "혼인중", "marriage_date": "2022-04-01", "household_size": 3, "dual_income": True,
                     "children_birth_dates": ["2024-01-10"], "house_head_status": "세대주", "residence_area": "경기도"}}
ELDER = {"schema": "ccj-profile/1",
         "master": {"birth_date": "1958-02-01", "home_self": "무주택", "home_household": "무주택",
                    "assets_household": 90_000_000, "car_household": 0},
         "common": {"marital_status": "혼인중", "household_size": 2, "house_head_status": "세대주", "residence_area": "서울특별시"}}
PROFILES = {"single": SINGLE, "family": FAMILY, "elder": ELDER}


def with_income(profile, **income):
    master = {k: v for k, v in profile["master"].items() if not k.startswith("income_household")}
    return {**profile, "master": {**master, **{k: v for k, v in income.items() if v is not None}}}


def ranged(profile, lo, hi):
    return with_income(profile, income_household_min=lo, income_household_max=hi)


def exact(profile, won):
    return with_income(profile, income_household=won)


def samples(lo, hi):
    a = lo if lo is not None else 0
    b = hi - 1 if hi is not None else 50_000_000
    return sorted({a, (a + b) // 2, b})


# ------------------------------------------------------------------ 두 끝만 보면 되는 근거
def test_income_conditions_are_all_upper_bounds():
    """등록 규칙의 소득 조건은 모두 '소득 ≤ 기준' — 그래서 범위의 두 끝 판정이 같으면 사이도 같다(바뀌면 이 계산을 다시 볼 것)."""
    bad = []

    def walk(x, path):
        if isinstance(x, dict):
            if x.get("var") == "monthly_income":
                ok = False
                for parent, key, idx in reversed(path):
                    if key == "lte" and idx == 0:
                        ok = True
                        break
                    if not (key == "args" and parent.get("fn") == "add"):
                        break
                if not ok:
                    bad.append(path[-1][0] if path else x)
            for k, v in x.items():
                if isinstance(v, list):
                    for i, y in enumerate(v):
                        walk(y, path + [(x, k, i)])
                else:
                    walk(v, path + [(x, k, None)])
    for f in glob.glob(str(ROOT / "rules" / "notices" / "*.json")):
        walk(json.loads(Path(f).read_text(encoding="utf-8")), [])
    assert not bad, bad[:3]


# ------------------------------------------------------------------ 값·형식
def test_ends_and_validation():
    m = master_from_dict(ranged(SINGLE, 2_500_000, 4_000_000))
    lo, hi = IR.ends(m)
    assert (lo.income_household, hi.income_household) == (2_500_000, 3_999_999)          # max 미포함
    assert lo.income_household_min is lo.income_household_max is None
    assert IR.ends(master_from_dict(ranged(SINGLE, None, 2_500_000)))[0].income_household == 0
    assert IR.ends(master_from_dict(ranged(SINGLE, 7_000_000, None)))[1].income_household == IR.OPEN_TOP
    both = master_from_dict(with_income(SINGLE, income_household=3_000_000, income_household_min=7_000_000))
    assert IR.ends(both) is None and not IR.has_range(both)                               # 정확한 금액이 우선
    assert IR.ends(master_from_dict(SINGLE)) is None
    for lo_, hi_ in ((-1, None), (4_000_000, 4_000_000), (5_000_000, 4_000_000), (True, None), (None, "400")):
        with pytest.raises(ProfileFormatError):
            master_from_dict(ranged(SINGLE, lo_, hi_))
    back = master_from_dict(master_to_dict(m))                                            # 내 조건 저장·불러오기
    assert (back.income_household_min, back.income_household_max) == (2_500_000, 4_000_000)


def test_new_household_scenario_drops_old_range():
    m = master_from_dict(ranged(SINGLE, 4_000_000, 5_500_000))
    s = whatif.separate_household(m)
    assert s.income_household_min is s.income_household_max is None


# ------------------------------------------------------------------ 안전: 범위 결론은 범위 안 모든 금액의 결론
def _verdicts(profile):
    return {(x.notice.notice_id, x.layer): x for x in match_all(master_from_dict(profile), ALL_NOTICES)}


@pytest.mark.parametrize("name", list(PROFILES))
@pytest.mark.parametrize("lo,hi", BUCKETS)
def test_range_verdict_is_sound_for_every_income_in_range(name, lo, hi):
    base = PROFILES[name]
    got = _verdicts(ranged(base, lo, hi))
    pts = [_verdicts(exact(base, w)) for w in samples(lo, hi)]
    for key, x in got.items():
        vs = {p[key].verdict for p in pts}
        if x.verdict in ("ELIGIBLE", "INELIGIBLE"):
            assert vs == {x.verdict}, (key, x.verdict, vs)
        if len(vs) == 1:
            assert x.verdict == vs.pop(), key
        else:
            assert x.verdict in ("NEEDS_INFO", "MANUAL_REVIEW"), (key, x.verdict, vs)
            if x.verdict == "NEEDS_INFO":
                assert "monthly_income" in missing_fields([x]), key


def test_lists_merge_even_when_verdict_is_same():
    """두 끝 판정이 같아도(둘 다 불충족) 위 끝에서만 걸리는 소득 조건은 정보 부족으로 남긴다 — 그래야 what-if가
    '자산만 줄이면 지원 가능'이라고 틀리게 말하지 않는다(검토 지적 12-12)."""
    rich = {**FAMILY, "master": {**FAMILY["master"], "assets_household": 2_000_000_000}}
    for lo, hi in ((5_500_000, 7_000_000), (7_000_000, None)):
        m = master_from_dict(ranged(rich, lo, hi))
        matches = match_all(m, ALL_NOTICES)
        ends = [{(x.notice.notice_id, x.layer): x for x in match_all(master_from_dict(exact(rich, w)), ALL_NOTICES)}
                for w in (samples(lo, hi)[0], samples(lo, hi)[-1])]
        for x in matches:
            k = (x.notice.notice_id, x.layer)
            a, b = ends[0][k].result, ends[1][k].result
            if a.verdict == b.verdict:
                assert x.verdict == a.verdict, k                                          # 판정은 그대로
                assert set(x.result.failed) == set(a.failed) & set(b.failed), k           # 공통 불충족만 불충족
                assert set(a.failed) ^ set(b.failed) <= set(x.result.unknown), k          # 한쪽에서만 걸린 것은 정보 부족
        for n in whatif.near_misses(m, matches):
            hi_only = ends[1][(n.match.notice.notice_id, n.match.layer)].result
            if len(hi_only.failed) > 1:
                assert n.after != "지원 가능", (n.match.notice.notice_id, n.match.layer)


def test_straddling_range_is_needs_info_on_income():
    got = _verdicts(ranged(SINGLE, 2_500_000, 4_000_000))
    lo, hi = _verdicts(exact(SINGLE, 2_500_000)), _verdicts(exact(SINGLE, 3_999_999))
    straddle = [k for k in got if lo[k].verdict == "ELIGIBLE" and hi[k].verdict == "INELIGIBLE"]
    assert straddle                                                                       # 이 고정 조건에서 실제로 걸치는 공고가 있다
    for k in straddle:
        assert got[k].verdict == "NEEDS_INFO" and "monthly_income" in missing_fields([got[k]])


# ------------------------------------------------------------------ 흥신소(/find): 등록·예비·초안 경로, 3상태 계약
EXTRA = [T.row("청년 매입임대주택 입주자 모집", "매입임대", "Y1"),
         T.row("○○ 행복주택 입주자 모집공고", "행복주택", "H1")]


def _find(profile, **kw):
    return {c["key"]: c for c in F.find_open(master_from_dict(profile), F.relink(T.ROWS + EXTRA), T.AT, **kw)["items"]}


@pytest.mark.parametrize("name", list(PROFILES))
@pytest.mark.parametrize("lo,hi", BUCKETS)
def test_find_cards_follow_both_ends(name, lo, hi):
    base = PROFILES[name]
    got = _find(ranged(base, lo, hi))
    a, b = (_find(exact(base, w)) for w in (samples(lo, hi)[0], samples(lo, hi)[-1]))
    for key, c in got.items():
        if (a[key]["result"], a[key]["status3"]) == (b[key]["result"], b[key]["status3"]):
            assert (c["result"], c["status3"]) == (a[key]["result"], a[key]["status3"]), key
        else:
            assert c["status3"] == F.S_CHECK, key                                     # 걸치면 확인 필요
        if c["status3"] == F.S_ELIGIBLE:
            assert a[key]["status3"] == b[key]["status3"] == F.S_ELIGIBLE
        if c["next_action"] and c["next_action"]["kind"] == F.INFO:
            assert "을(를)" not in c["next_action"]["text"]


def test_find_asks_exact_income_when_range_straddles():
    seen = []
    for lo, hi in BUCKETS:
        out = F.find_open(master_from_dict(ranged(SINGLE, lo, hi)), F.relink(T.ROWS + EXTRA), T.AT)
        for c in out["items"]:
            na = c["next_action"] or {}
            if any(f["field"] == "monthly_income" for f in na.get("fields", [])):
                seen.append(c)
                assert c["result"] == F.NEEDS_INFO and c["status3"] == F.S_CHECK
                assert {"field": "monthly_income", "label": "정확한 소득"} in na["fields"]
                assert "정확한 소득" in na["text"] and "을(를)" not in na["text"]      # 다른 항목과 함께 물을 수 있음
        for q in out["questions"]:
            if q["field"] == "monthly_income":
                assert q["label"] == "정확한 소득"
    assert seen
    # 정확한 금액을 넣으면 소득은 다시 묻지 않는다
    out = F.find_open(master_from_dict(exact(SINGLE, 3_000_000)), F.relink(T.ROWS + EXTRA), T.AT)
    assert all(q["field"] != "monthly_income" for q in out["questions"])


def test_preview_range_combines_two_ends(monkeypatch):
    """예비 판정 경로 — 두 끝 결과가 다르면 '확인 필요', 같으면 그대로(가짜 예비 결과로 직접 확인)."""
    import live_judge as J
    from rule_engine import EvaluationResult

    def res(v, **lists):
        base = dict(matched=[], failed=[], unknown=[])
        base.update(lists)
        return EvaluationResult("p", "N1", "청년", v, None, notes=[], **base)
    lo = J.LayerPreview("청년", J.LIKELY, "ELIGIBLE", result=res("ELIGIBLE", matched=["inc", "age"]))
    hi = J.LayerPreview("청년", J.UNLIKELY, "INELIGIBLE", ["소득 기준 초과"], ["monthly_income"],
                        res("INELIGIBLE", matched=["age"], failed=["inc"]))
    got = F._range_preview(lo, hi)
    assert got.outcome == J.CHECK and got.verdict == "NEEDS_INFO" and got.result.unknown == ["inc"]
    assert F.preview_group(got) == F.NEEDS_INFO
    assert F._range_preview(lo, lo) is lo


@pytest.fixture(scope="module")
def n27_draft():
    import draft
    import source_verify as sv
    return draft.make_draft(sv.pdf_path("N27").read_bytes(), only=None, pages=sv.pdf_pages("N27"), exclude="N27")


def test_uploaded_draft_path_uses_both_ends(n27_draft):
    """올린 공고 초안(grading.judge) 경로 — 범위 결론이 정확한 금액의 두 끝과 맞는다."""
    row = F.relink([T.row("○○ 행복주택 입주자 모집공고", "행복주택", "H9")])[0]
    assert row["template"]

    def card(profile):
        c, _ = F.judge_row(master_from_dict(profile), row, T.AT.date(), analyzed=lambda _r: n27_draft)
        assert c["basis"] == F.CONFIRMED
        return c
    for lo, hi in BUCKETS:
        c = card(ranged(SINGLE, lo, hi))
        a, b = card(exact(SINGLE, samples(lo, hi)[0])), card(exact(SINGLE, samples(lo, hi)[-1]))
        if a["result"] == b["result"]:
            assert c["result"] == a["result"], (lo, hi)
        else:
            assert c["status3"] == F.S_CHECK, (lo, hi)
        for la, lb, lc in zip(a["layers"], b["layers"], c["layers"]):
            if la["verdict"] == lb["verdict"]:
                assert lc["verdict"] == la["verdict"], (lo, hi, lc["layer"])
            else:
                assert lc["verdict"] in ("NEEDS_INFO", "MANUAL_REVIEW"), (lo, hi, lc["layer"])


def test_josa():
    assert F.josa_eul("정확한 소득") == "을" and F.josa_eul("가구원수") == "를" and F.josa_eul("생년월일") == "을"
    assert F.josa_eul("ABC") == "을(를)" and F.josa_eul("") == "을(를)"


def test_api_find_and_match_accept_range():
    c = T._client()
    body = {"profile": ranged(SINGLE, 2_500_000, 4_000_000), "at": T.AT.isoformat()}
    assert c.post("/find", json=body).status_code == 200
    r = c.post("/match", json={"profile": ranged(SINGLE, 2_500_000, 4_000_000), "at": T.AT.isoformat()})
    assert r.status_code == 200 and r.json()["matches"]
    bad = {"profile": ranged(SINGLE, 4_000_000, 2_500_000)}
    assert c.post("/find", json=bad).status_code == 422
