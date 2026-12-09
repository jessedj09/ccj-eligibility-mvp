# -*- coding: utf-8 -*-
"""흥신소 3상태(B단계, 2026-12-10 사용자 결정) — src/find.py three_state·three_state_summary.

지킬 것: '지원 가능'(status3=eligible)은 이 공고문으로 확정한 판정만. 예비 '지원 가능'은 '확인 필요' + 충족 표시(청년매입임대 제외)로
칸 맨 위. 다음 할 일은 결정론 문구이고 '지원 가능'을 약속하지 않는다. 기존 result·label·counts는 그대로(호환)."""

import pytest

import test_find as T  # noqa: E402 — 같은 고정 행·프로필(경로 설정 포함)
import find as F  # noqa: E402
import live_notices as L  # noqa: E402
from profile_io import master_from_dict  # noqa: E402

EXTRA = [T.row("청년 매입임대주택 입주자 모집", "매입임대", "Y1"),
         T.row("○○ 행복주택 입주자 모집공고", "행복주택", "H1")]
PROFILES = [T.YOUTH,
            {"schema": "ccj-profile/1", "master": {}, "common": {}},                       # 아무것도 모름
            {**T.YOUTH, "master": {**T.YOUTH["master"], "income_household": 40_000_000, "home_self": "유주택"}},
            {**T.YOUTH, "common": {**T.YOUTH["common"], "marital_status": "혼인중", "household_size": 3}}]


def run(profile=T.YOUTH, rows=T.ROWS + EXTRA, **kw):
    return F.find_open(master_from_dict(profile), F.relink(rows), T.AT, **kw)


@pytest.mark.parametrize("profile", PROFILES, ids=range(len(PROFILES)))
def test_invariants_over_profiles(profile):
    out = run(profile)
    for c in out["items"]:
        assert c["status3"] == F.status3_of(c["result"], c["basis"])
        if c["status3"] == F.S_ELIGIBLE:                                   # 틀린 '지원 가능'의 새 경로가 없다
            assert c["result"] == F.ELIGIBLE and c["basis"] == F.CONFIRMED
        if c["hint"]:
            assert c["result"] == F.LIKELY and c["basis"] == F.PREVIEW and c["status3"] == F.S_CHECK
            assert c["hint_text"] == "최근 같은 사업 공고 기준 조건 충족"
        assert (c["status3"] is None) == (c["result"] == F.UNJUDGED)
        assert (c["next_action"] is not None) == (c["status3"] == F.S_CHECK)
        assert (c["check_rank"] is not None) == (c["status3"] == F.S_CHECK)
        if c["next_action"]:
            assert "지원 가능" not in c["next_action"]["text"]
        for layer in c["layers"]:
            assert layer["status3"] == F.status3_of(layer["result"], c["basis"])
        assert c["label"] == F.LABELS[c["result"]]                         # 호환 필드 그대로
    n = out["status3_counts"]
    assert sum(n.values()) + out["unjudged_count"] == len(out["items"])
    assert {k for ks in out["status3_keys"].values() for k in ks} == \
        {c["key"] for c in out["items"] if c["status3"]}
    assert out["status3_hint_count"] == sum(1 for c in out["items"] if c["hint"])
    assert set(out["counts"]) == set(F.GROUPS)                             # 기존 6묶음 집계도 그대로


def test_mapping_table():
    assert F.status3_of(F.ELIGIBLE, F.CONFIRMED) == F.S_ELIGIBLE
    for basis in (F.PREVIEW, F.NONE):                                     # 방어 — 확정이 아닌 '지원 가능'은 확인 필요
        assert F.status3_of(F.ELIGIBLE, basis) == F.S_CHECK
    for g in (F.LIKELY, F.NEEDS_INFO, F.VERIFY):
        assert F.status3_of(g, F.PREVIEW) == F.S_CHECK
    assert F.status3_of(F.UNLIKELY, F.CONFIRMED) == F.status3_of(F.UNLIKELY, F.PREVIEW) == F.S_UNLIKELY
    assert F.status3_of(F.UNJUDGED, F.NONE) is None


def test_preview_likely_gets_hint_and_goes_first_except_youth_rental():
    out = run()
    h1, a1, y1 = (T.card(out, x) for x in ("H1", "A1", "Y1"))
    assert h1["result"] == a1["result"] == y1["result"] == F.LIKELY       # 예비 '지원 가능' 셋
    assert h1["hint"] == a1["hint"] == F.HINT_RECENT_OK and h1["status3"] == F.S_CHECK
    assert y1["hint"] is None and y1["status3"] == F.S_CHECK              # 청년매입임대 — 충족 표시 없음(12-10 결정)
    check = out["status3_keys"][F.S_CHECK]
    ranks = [next(c["check_rank"] for c in out["items"] if c["key"] == k) for k in check]
    assert ranks == sorted(ranks) and ranks[0] == F.CHECK_RANK["hint"]    # 충족 표시 → 정보 필요 → 나머지
    assert check.index(y1["key"]) > check.index(T.card(out, "A2")["key"])  # 표시 없는 예비는 정보 필요 뒤


def test_needs_info_asks_only_missing_fields_like_questions():
    out = run()
    a2 = T.card(out, "A2")
    assert a2["result"] == F.NEEDS_INFO and a2["next_action"]["kind"] == F.INFO
    fields = [f["field"] for f in a2["next_action"]["fields"]]
    assert 1 <= len(fields) <= F.MAX_QUESTIONS
    given = F._given(master_from_dict(T.YOUTH))
    assert not set(fields) & given
    assert all(f["label"] in a2["next_action"]["text"] for f in a2["next_action"]["fields"])


@pytest.mark.parametrize("route,note", [(L.FIRST_COME_ROUTE, L.FIRST_COME_NOTE), (L.RELAXED_ROUTE, L.RELAXED_NOTE)])
def test_first_come_and_relaxed_are_check_with_notice(route, note):
    r = dict(T.row("○○ 국민임대 선착순", "국민임대", "F1"), template="lh.national_rental", route=route)
    card, _ = F.judge_row(master_from_dict(T.YOUTH), r, T.AT.date())
    assert card["status3"] == F.S_CHECK and card["next_action"]["kind"] == F.NOTICE
    assert card["next_action"]["text"] == F.NEXT_TEXT[note] and card["hint"] is None


def test_remainder_is_check_with_notice_never_eligible():
    r = dict(T.row("○○ 공공분양 잔여세대 추가 입주자 모집", "공공분양", "R1"), template="lh.public_sale", route=L.TEMPLATE)
    assert F.is_remainder(r)
    card, _ = F.judge_row(master_from_dict(T.YOUTH), r, T.AT.date())
    assert card["status3"] == F.S_CHECK and card["next_action"]["text"] == F.NEXT_TEXT[L.REMAINDER_NOTE]


def _preview_row(state):
    r = dict(T.row("○○ 행복주택 입주자 모집공고", "행복주택", "P1"), template="lh.happy_housing", route=L.TEMPLATE)
    if state == "blocked":
        import analysis
        r["source"], r["detail_key"] = L.LH_SOURCE, {"pdf": "https://example.test/p.pdf", "auto": {
            "pdf": "https://example.test/p.pdf", "ver": analysis.analysis_version(), "result": "blocked", "reason": "막힘"}}
    return r


def test_blocked_preview_says_check_official_notice_and_no_pdf_says_upload():
    m = master_from_dict(T.YOUTH)
    open_card, _ = F.judge_row(m, _preview_row("no_pdf"), T.AT.date())
    assert open_card["analysis"]["upload"] is True and open_card["next_action"]["kind"] == F.UPLOAD
    blocked, _ = F.judge_row(m, _preview_row("blocked"), T.AT.date())
    assert blocked["analysis"]["state"] == F.BLOCKED
    assert blocked["next_action"]["kind"] == F.NOTICE and blocked["next_action"]["text"] == F.NEXT_TEXT[F.NOTICE]


def test_stopped_template_unlikely_becomes_check_not_eligible():
    """예비 판정 감시가 놓침을 기록한 틀 — 예비 '어려움'은 확인 필요로(기존 CHECK 내림이 3상태에도 이어짐)."""
    rich = {**T.YOUTH, "master": {**T.YOUTH["master"], "home_self": "유주택", "home_household": "유주택"}}
    base = T.card(run(rich), "H1")
    assert base["status3"] == F.S_UNLIKELY
    stopped = T.card(run(rich, stopped=frozenset({"lh.happy_housing"})), "H1")
    assert stopped["status3"] == F.S_CHECK and stopped["hint"] is None


def test_confirmed_manual_review_points_to_page():
    card = {"result": F.VERIFY, "basis": F.CONFIRMED, "analysis": None, "layers": []}
    Check = type("Check", (), {})
    c = Check()
    c.page = 7
    got = F._next_action(card, [], master_from_dict(T.YOUTH), None, [c])
    assert got["kind"] == F.SOURCE and "7쪽" in got["text"]
    assert F._next_action(card, [], master_from_dict(T.YOUTH), None, [])["text"] == F.NEXT_TEXT[F.SOURCE]


def test_texts_never_promise_eligibility():
    assert not [k for k, v in F.NEXT_TEXT.items() if "지원 가능" in v]
    assert not [v for v in F.HINT_TEXT.values() if "지원 가능" in v]
    assert all(len(v.format(page=12)) <= 30 for k, v in F.NEXT_TEXT.items() if k != F.INFO)   # 카드 오른쪽 한 줄(12-10 시안)
