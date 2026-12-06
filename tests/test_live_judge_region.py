# -*- coding: utf-8 -*-
"""예비 판정 — 다른 지역 공고에 대표 공고의 지역 조건을 쓰지 않는다(2026-12-06 묶음 G, docs/12).

운영에서 본 문제: 수도권 대표 공고(구리갈매 10년 공공임대)의 '수도권 거주' 조건을 익산·구미 50년 공공임대에 그대로 써서,
서울 사용자에게는 '추가정보 요청'(펼침), 그 도 주민에게는 '확인필요'(이유 '수도권 거주')로 보였다. 구미 영구임대 카드의 이유에는
대표 공고(양주)의 "양주시에 주민등록"이 나왔다. 고친 뒤: 대표 공고의 지역 목록이 수집 공고의 시·도 전체를 덮지 않으면 그 조건은
'공고문 확인'(수동 확인) — 결과는 '확인필요' 쪽으로만 움직이고, 수도권·서울·'전국' 공고는 그대로다.
"""
import os
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools"), str(ROOT / "tests")]
os.environ.setdefault("CCJ_STORE", "off")

import find as F  # noqa: E402
import golden_cases as gc  # noqa: E402
import live_judge as J  # noqa: E402
import live_notices as L  # noqa: E402
from profile_io import master_from_dict  # noqa: E402
from rule_data import load_notice  # noqa: E402
from rule_engine import HouseholdProfile, NoticeRuleSet, RuleCondition, Track, LayerRuleSet, evaluate  # noqa: E402

AT = date(2026, 12, 1)
NOTE = J.REGION_NOTE.format("거주 지역")


def _index():
    return F.registered()[1]


def _eligible(nid, layer):
    for _n, _l, p in gc.cases(only=[(nid, layer)]):
        if evaluate(p, load_notice(nid), layer).verdict == "ELIGIBLE":
            return p
    raise AssertionError(f"{nid} {layer}: 지원 가능 골든 입력 없음")


def test_notice_sido_and_coverage():
    assert J.notice_sido("") is None and J.notice_sido(None) is None and J.notice_sido("전국") is None
    assert J.notice_sido(" 경상북도 ") == "경상북도"
    idx = _index()
    # 수도권 목록(서울·인천·경기 31개 시·군) — 서울·경기 공고는 덮고, 지방 공고는 덮지 않는다
    assert J.foreign_regions("N43", "일반", "경기도", idx) == {}
    assert J.foreign_regions("N43", "일반", "서울특별시", idx) == {}
    assert J.foreign_regions("N43", "일반", "전북특별자치도", idx) == {"N43-PR-region": "residence_area"}
    assert J.foreign_regions("N43", "일반", None, idx) == {}
    # 시 하나(양주시)는 어느 시·도도 덮지 않는다 — 같은 경기의 다른 시 공고에도 쓰지 않음
    assert J.foreign_regions("N33", "일반", "경기도", idx) == {"N33-P-region": "residence_area"}
    # 수동 확인 사유 문장 속 이름은 목록으로 세지 않는다
    assert J._region_names('{"any": [{"eq": [{"var": "residence_area"}, "서울특별시"]}, '
                           '{"eq": [{"var": "residence_area"}, "의정부시"], "review_if_true": {"code": "X", "detail": "인천광역시"}}]}') \
        == {"서울특별시", "의정부시"}


def test_capital_rep_region_not_used_for_province_notice():
    """서울 사용자 × 전북 공고: '지원 가능'·'추가정보 요청'이 아니라 '확인필요' + 공고문 확인 안내."""
    rep, idx, p = load_notice("N43"), _index(), _eligible("N43", "일반")
    assert p.residence_area == "서울특별시"
    before = J.preview_layer(p, "일반", rep, "lh.public_rental", idx, AT)
    assert before.outcome == J.LIKELY
    for region in ("경기도", "서울특별시", "전국", ""):            # 대표 공고 지역 안·지역 모름 — 그대로
        assert J.preview_layer(p, "일반", rep, "lh.public_rental", idx, AT, region).outcome == J.LIKELY
    after = J.preview_layer(p, "일반", rep, "lh.public_rental", idx, AT, "전북특별자치도")
    assert (after.outcome, after.verdict, after.reasons) == (J.CHECK, "MANUAL_REVIEW", [NOTE])


def test_local_resident_sees_notice_reason_not_capital_rule():
    """전북 주민 × 전북 공고: 묶음은 그대로 '확인필요'지만 이유가 '수도권 거주'가 아니다."""
    rep, idx = load_notice("N43"), _index()
    p = replace(_eligible("N43", "일반"), residence_area="전북특별자치도")
    before = J.preview_layer(p, "일반", rep, "lh.public_rental", idx, AT)
    assert before.outcome == J.CHECK and any("수도권" in r for r in before.reasons)
    after = J.preview_layer(p, "일반", rep, "lh.public_rental", idx, AT, "전북특별자치도")
    assert after.outcome == J.CHECK and after.reasons == [NOTE]


def test_permanent_rental_other_city_reason_has_no_rep_city():
    rep, idx = load_notice("N33"), _index()
    p = replace(_eligible("N33", "일반"), residence_area="경상북도")
    before = J.preview_layer(p, "일반", rep, "lh.permanent_rental", idx, AT)
    assert any("양주시" in r for r in before.reasons)
    after = J.preview_layer(p, "일반", rep, "lh.permanent_rental", idx, AT, "경상북도")
    assert after.outcome == J.CHECK and after.reasons == [NOTE]
    # 양주 주민이라도 다른 영구임대 공고(같은 경기라도)는 '지원 가능'으로 미리 단정하지 않는다
    yangju = _eligible("N33", "일반")
    assert J.preview_layer(yangju, "일반", rep, "lh.permanent_rental", idx, AT, "경기도").outcome == J.CHECK


def test_common_condition_failure_still_unlikely():
    """지역과 상관없는 공통 조건(무주택)에 걸리면 다른 지역 공고여도 그대로 '어려움' — 지역 조건 문장은 이유에 없다."""
    rep, idx = load_notice("N43"), _index()
    owner = replace(_eligible("N43", "일반"), home_ownership="주택보유")
    for region in (None, "경상북도"):
        lp = J.preview_layer(owner, "일반", rep, "lh.public_rental", idx, AT, region)
        assert lp.outcome == J.UNLIKELY and not any("수도권" in r for r in lp.reasons)


def test_localize_inside_tracks_keeps_other_tracks():
    """순위 묶음 안의 지역 조건만 '공고문 확인' — 다른 순위로 통과하면 그대로 통과, 아니면 수동 확인 + 안내(머리 '[트랙]' 뗌)."""
    yes = lambda _p: True  # noqa: E731
    region = RuleCondition("r", "residence_area", True, "", yes, note="공고일 현재 양주시")
    head = RuleCondition("g", "순위", True, "", None, tracks=[Track("t1", "1순위", [region]),
                                                              Track("t2", "2순위", [RuleCondition("x", "age", True, "", yes)])])
    notice = NoticeRuleSet("T", "t", AT, {"L": LayerRuleSet("L", [head])})
    p = HouseholdProfile("p", 30, "미혼", "무주택")
    loc = J.localize(notice, "L", {"r": "residence_area"})
    assert evaluate(p, loc, "L").verdict == "ELIGIBLE"                   # 2순위로 통과
    only = NoticeRuleSet("T", "t", AT, {"L": LayerRuleSet("L", [replace(head, tracks=head.tracks[:1])])})
    r = evaluate(p, J.localize(only, "L", {"r": "residence_area"}), "L")
    assert r.verdict == "MANUAL_REVIEW" and J._region_reasons(r) == [NOTE]
    assert evaluate(p, notice, "L").verdict == "ELIGIBLE" and notice.layers["L"].conditions[0].tracks[0].conditions[0].check is yes


def _row(region):
    n = L.link(L.LiveNotice(source=L.LH_SOURCE, external_id="X", title="익산어양4단지 50년 공공임대주택 예비입주자 모집",
                            issuer="LH", kind="공공임대", region=region, announced="2026-12-01", window_start="2026-12-09",
                            window_end="2026-12-09", status="공고중", url="u"))
    assert n.template == "lh.public_rental"
    return dict(n.as_dict(), detail_key={}, related=[], request_count=0)


def test_find_card_uses_notice_region():
    """흥신소 카드: 같은 수집 공고라도 지역 칸이 전북이면 서울 사용자에게 '확인필요' + 안내, 경기면 예전대로."""
    seoul = master_from_dict({"schema": "ccj-profile/1",
                              "master": {"birth_date": "1996-05-01", "home_self": "무주택", "home_household": "무주택",
                                         "income_household": 1500000, "income_self": 1500000, "assets_household": 20000000,
                                         "assets_self": 20000000, "car_household": 0, "car_self": 0},
                              "common": {"marital_status": "미혼", "household_size": 1, "house_head_status": "세대주",
                                         "residence_area": "서울특별시", "has_subscription_account": True,
                                         "subscription_months": 60, "subscription_payment_count": 60}})
    far, _ = F.judge_row(seoul, _row("전북특별자치도"), date(2026, 12, 6))
    near, _ = F.judge_row(seoul, _row("경기도"), date(2026, 12, 6))
    assert far["basis"] == near["basis"] == F.PREVIEW
    assert far["result"] == F.VERIFY and any(NOTE in (x.get("reasons") or []) for x in far["layers"])
    assert near["result"] in (F.LIKELY, F.NEEDS_INFO)
