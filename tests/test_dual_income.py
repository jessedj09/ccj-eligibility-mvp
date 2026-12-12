# -*- coding: utf-8 -*-
"""맞벌이 여부를 모를 때 두 경우로 판정(2026-12-12 사용자 승인) — src/income_range.split_eval.

모르면 엔진 기본값(외벌이)으로 판정하지 않는다 — 외벌이·맞벌이 둘 다 판정해 같으면 그대로, 갈리면 그 조건만 정보 부족.
지킬 것: ① 확정 결론(지원 가능·지원 불가)은 두 경우가 모두 그 결론일 때만 ② 갈린 조건의 추가 질문은 '맞벌이 여부'만 —
이미 넣은 소득을 다시 묻지 않는다(EvaluationResult.split) ③ 맞벌이를 넣으면(예·아니오) 예전과 같다.
흥신소(/find — 등록·예비·올린 공고 초안)와 내 조건(/match — matcher)이 같은 계산을 쓴다. 화면은 v8 '추가 질문 안내'로 묻는다."""
import pytest

import test_find as T  # noqa: E402 — 고정 행·프로필(경로 설정 포함)
import find as F  # noqa: E402
import income_range as IR  # noqa: E402
import live_judge as J  # noqa: E402
from matcher import Match, evaluate_layer, missing_fields  # noqa: E402
from notices_data import ALL_NOTICES  # noqa: E402
from profile_io import master_from_dict  # noqa: E402
from rule_engine import EvaluationResult  # noqa: E402

COUPLE = {"schema": "ccj-profile/1",          # 맞벌이 기준선에 걸치는 2인 부부(외벌이 한도 초과·맞벌이 한도 이내가 많다)
          "master": {"birth_date": "1992-05-01", "home_self": "무주택", "home_household": "무주택",
                     "income_household": 6_500_000, "assets_household": 100_000_000, "car_household": 0},
          "common": {"marital_status": "혼인중", "marriage_date": "2023-03-01", "household_size": 2,
                     "has_subscription_account": True, "house_head_status": "세대주", "residence_area": "서울특별시"}}
CONFIRMED = ("ELIGIBLE", "INELIGIBLE")


def _profile(**common):
    return master_from_dict({**COUPLE, "common": {**COUPLE["common"], **common}})


def _all(m):
    return {(nid, layer): evaluate_layer(m, n, layer) for nid, n in ALL_NOTICES.items() for layer in n.layers}


@pytest.fixture(scope="module")
def three():
    return _all(_profile()), _all(_profile(dual_income=False)), _all(_profile(dual_income=True))


def test_confirmed_only_when_both_cases_agree(three):
    unk, one, two = three
    for k, r in unk.items():
        if one[k].verdict == two[k].verdict:
            assert r.verdict == one[k].verdict, k
        else:
            assert r.verdict not in CONFIRMED, (k, one[k].verdict, two[k].verdict, r.verdict)


def test_fixes_wrong_unlikely_for_dual_income_couples(three):
    """예전(모름 = 외벌이)에는 맞벌이 부부가 묻지도 않고 '지원 불가'를 받던 계층 — 이제 '맞벌이 여부'를 묻는다."""
    unk, one, two = three
    fixed = [k for k in unk if one[k].verdict == "INELIGIBLE" and two[k].verdict != "INELIGIBLE"]
    assert len(fixed) >= 10, "고칠 대상이 없으면 이 시험이 뜻이 없다"
    for k in fixed:
        r = unk[k]                         # 트랙형 계층(부천 주거약자 등)은 트랙 결과에 적힌다
        splits = [r.split] + [t.split for t in r.tracks.values()]
        assert r.verdict == "NEEDS_INFO" and any(IR.DUAL in v for s in splits for v in s.values()), k


def test_given_dual_income_is_unchanged(three):
    """맞벌이를 넣으면 나누지 않는다 — 예·아니오 모두 그 값 그대로 판정."""
    _, one, two = three
    for m, got in ((_profile(dual_income=False), one), (_profile(dual_income=True), two)):
        assert not IR.splits(m, None)
        for k, r in got.items():
            assert r.split == {}, k


@pytest.mark.parametrize("common", [{"marital_status": "미혼", "household_size": 1},
                                    {"marital_status": "미혼", "household_size": 2},
                                    {"marital_status": "한부모", "household_size": 3, "children_birth_dates": ["2021-01-10"]},
                                    {"marital_status": "혼인중", "household_size": 1}])
def test_cannot_be_dual_income_is_single_income(common):
    """맞벌이일 수 없는 사람(미혼·한부모·1인 가구)은 나누지 않고 외벌이 — 모름(키 없음·null)과 '아니오'의 결과가 같다(검토 지적 12-12:
    나누면 장기전세 일반·공공분양 일반공급의 확정 결론이 '맞벌이 여부' 질문이 됐다)."""
    def res(m):
        return {k: (r.verdict, r.matched, r.failed, r.unknown, r.review, r.split) for k, r in _all(m).items()}
    no = res(_profile(dual_income=False, **common))
    assert res(_profile(**common)) == no
    assert res(_profile(dual_income=None, **common)) == no


def test_null_equals_missing_key(three):
    """화면은 답하기 전까지 common.dual_income을 null로 보낸다 — 키 없음과 같은 '모름'(두 경우 판정)."""
    unk, _, _ = three
    got = _all(_profile(dual_income=None))
    assert {k: (r.verdict, r.unknown, r.split) for k, r in got.items()} == {k: (r.verdict, r.unknown, r.split) for k, r in unk.items()}


def test_unknown_marital_status_still_splits():
    m = _profile(marital_status=None)
    assert IR.could_be_dual(m) and IR.could_be_dual(_profile(household_size=None))


def test_layers_that_do_not_read_dual_income_are_not_split():
    m = _profile()
    for n in ALL_NOTICES.values():
        for layer, rs in n.layers.items():
            if IR.DUAL not in rs.inputs:
                assert not IR.splits(m, rs.inputs)
                assert evaluate_layer(m, n, layer).split == {}


def test_questions_ask_dual_income_not_income_again(three):
    """갈린 조건은 그 조건의 입력 전부(소득·가구원수·맞벌이)가 아니라 맞벌이 여부만 묻는다 — 소득은 이미 넣었다."""
    unk, _, _ = three
    m = _profile()
    matches = [Match(ALL_NOTICES[nid], layer, r) for (nid, layer), r in unk.items()]
    qs = F.questions(matches, m)
    assert qs[0]["field"] == IR.DUAL and qs[0]["label"] == "맞벌이 여부"
    split_only = [x for x in matches if x.verdict == "NEEDS_INFO" and x.result.unknown
                  and set(x.result.unknown) <= set(x.result.split)]
    assert split_only
    assert set(missing_fields(split_only)) == {IR.DUAL}


def test_find_card_next_action_asks_dual_income():
    """흥신소 카드 — 맞벌이로 갈린 공고는 '다음 할 일'이 맞벌이 여부."""
    m = F.unknown_if_missing(_profile())
    rows = [{"source": "registered", "external_id": nid, "title": n.title, "issuer": n.meta.get("issuer"), "kind": "",
             "region": "", "announced": n.announcement_date.isoformat(), "window_start": None, "window_end": None,
             "status": "", "url": "", "program": n.meta.get("program"), "template": None, "registered_id": nid,
             "route": "registered", "related": []} for nid, n in ALL_NOTICES.items()]
    asked = []
    for row in rows:
        card, _ = F.judge_row(m, row, T.AT.date())
        nxt = card.get("next_action") or {}
        if nxt.get("kind") == F.INFO and IR.DUAL in [x["field"] for x in nxt["fields"]]:
            asked.append(row["external_id"])
            assert "맞벌이 여부" in nxt["text"]
    assert asked


def _res(v, split=None, **lists):
    base = dict(matched=[], failed=[], unknown=[])
    base.update(lists)
    return EvaluationResult("p", "N1", "신혼부부", v, None, notes=[], split=split or {}, **base)


def test_combine_records_only_split_conditions():
    one = _res("INELIGIBLE", matched=["home"], failed=["inc"], unknown=["date"])
    two = _res("NEEDS_INFO", matched=["home", "inc"], unknown=["date"])
    got = IR.combine(one, two, IR.DUAL)
    assert got.verdict == "NEEDS_INFO" and set(got.unknown) == {"inc", "date"}
    assert got.split == {"inc": [IR.DUAL]}                 # 'date'는 두 경우 모두 그 자체로 정보 부족 — 그 조건의 입력을 묻는다
    assert IR.combine(one, two).split == {}                # 가른 항목을 모르면 적지 않는다(예전 호출)


def test_nested_split_merges_both_axes():
    """소득 범위 × 맞벌이 모름 — 두 축 모두로 갈리면 둘 다 묻는다, 한쪽이라도 그 자체로 정보 부족이면 적지 않는다."""
    lo = _res("ELIGIBLE", matched=["inc"])
    hi = _res("INELIGIBLE", failed=["inc"])
    single = IR.combine(lo, hi, IR.RANGE)                  # 외벌이: 범위가 기준선에 걸침
    double = IR.combine(lo, lo, IR.RANGE)                  # 맞벌이: 범위 전체가 기준 안
    assert IR.combine(single, double, IR.DUAL).split == {"inc": [IR.DUAL, IR.RANGE]}
    assert IR.combine(single, single, IR.DUAL).split == {"inc": [IR.RANGE]}
    real = _res("NEEDS_INFO", unknown=["inc"])            # 한쪽은 소득을 몰라 정보 부족
    assert IR.combine(real, double, IR.DUAL).split == {}


def test_split_eval_order_and_passthrough():
    seen = []

    def fn(p):
        seen.append((p.common.get(IR.DUAL), p.income_household))
        return _res("ELIGIBLE", matched=["inc"])
    ranged = master_from_dict({**COUPLE, "master": {**{k: v for k, v in COUPLE["master"].items() if k != "income_household"},
                                                    "income_household_min": 5_500_000, "income_household_max": 7_000_000}})
    IR.split_eval(ranged, None, fn)
    assert seen == [(False, 5_500_000), (False, 6_999_999), (True, 5_500_000), (True, 6_999_999)]
    seen.clear()
    m = _profile(dual_income=True)
    assert IR.split_eval(m, None, fn).verdict == "ELIGIBLE" and seen == [(True, 6_500_000)]


def test_preview_merge_asks_dual_income():
    """예비 판정(대표 공고 기준) — 두 경우가 갈리면 '공고문 확인', 합친 엔진 결과에 맞벌이 여부가 적힌다."""
    one = J.LayerPreview("신혼부부", J.UNLIKELY, "INELIGIBLE", ["소득 기준 초과"], ["monthly_income"],
                         _res("INELIGIBLE", matched=["home"], failed=["inc"]))
    two = J.LayerPreview("신혼부부", J.LIKELY, "ELIGIBLE", result=_res("ELIGIBLE", matched=["home", "inc"]))
    got = F._range_preview(one, two, IR.DUAL)
    assert got.outcome == J.CHECK and got.verdict == "NEEDS_INFO" and got.result.split == {"inc": [IR.DUAL]}


@pytest.fixture(scope="module")
def n27_draft():
    import draft
    import source_verify as sv
    return draft.make_draft(sv.pdf_path("N27").read_bytes(), only=None, pages=sv.pdf_pages("N27"), exclude="N27")


def test_uploaded_draft_path_uses_both_cases(n27_draft):
    """올린 공고 초안(grading.judge) 경로 — 계층마다 두 경우가 같으면 그 결론, 다르면 확정하지 않는다."""
    row = F.relink([T.row("○○ 행복주택 입주자 모집공고", "행복주택", "H9")])[0]
    assert row["template"]

    def card(m):
        c, _ = F.judge_row(m, row, T.AT.date(), analyzed=lambda _r: n27_draft)
        assert c["basis"] == F.CONFIRMED
        return c
    for won in (4_000_000, 6_500_000, 8_000_000):
        base = {**COUPLE, "master": {**COUPLE["master"], "income_household": won}}
        mk = lambda **c: master_from_dict({**base, "common": {**base["common"], **c}})  # noqa: E731
        u, a, b = card(mk()), card(mk(dual_income=False)), card(mk(dual_income=True))
        for la, lb, lu in zip(a["layers"], b["layers"], u["layers"]):
            if la["verdict"] == lb["verdict"]:
                assert lu["verdict"] == la["verdict"], (won, lu["layer"])
            else:
                assert lu["verdict"] not in CONFIRMED, (won, lu["layer"])


def test_cannot_be_dual_income_is_never_asked():
    """맞벌이일 수 없는 사람에게는 카드 '다음 할 일'·추가 질문 어디에도 맞벌이 여부가 나오지 않는다 — 다른 입력이 빠져 정보 부족인
    조건(입력 목록에 맞벌이가 있음)이 있어도(운영 /find 확인 12-13: 미혼 1인에게 공공분양 카드 3건이 맞벌이를 물었다)."""
    rows = [{"source": "registered", "external_id": nid, "title": n.title, "issuer": n.meta.get("issuer"), "kind": "",
             "region": "", "announced": n.announcement_date.isoformat(), "window_start": None, "window_end": None,
             "status": "", "url": "", "program": n.meta.get("program"), "template": None, "registered_id": nid,
             "route": "registered", "related": []} for nid, n in ALL_NOTICES.items()]
    for common in ({"marital_status": "미혼", "household_size": 1, "dual_income": None},
                   {"marital_status": "한부모", "household_size": 2, "dual_income": None}):
        m = master_from_dict({**COUPLE, "master": {k: v for k, v in COUPLE["master"].items() if k != "assets_household"},
                              "common": {**COUPLE["common"], **common}})
        assert IR.DUAL in F._given(m)
        matches = []
        for row in rows:
            card, ms = F.judge_row(m, row, T.AT.date())
            matches += ms
            assert IR.DUAL not in [x["field"] for x in ((card.get("next_action") or {}).get("fields") or [])], row["external_id"]
        assert IR.DUAL not in [q["field"] for q in F.questions(matches, m)]
    assert IR.DUAL not in F._given(_profile())                 # 부부는 그대로 묻는다


# ---- 재판소(/evaluate) — 같은 규칙(12-13: 화면 세션 질문 — 재판소도 맞벌이를 null로 받는다) ----
def _evaluate_all(**profile):
    fastapi = pytest.importorskip("fastapi")  # noqa: F841
    from fastapi.testclient import TestClient
    import extra_facts
    from api.main import app
    client = TestClient(app)
    no = {f.id: False for f in extra_facts.FACTS}         # 추가 확인 사실은 '아니오' — 엔진 판정 그대로
    body = dict(age=33, marital_status="혼인중", household_size=2, home_ownership="무주택", monthly_income=6_500_000,
                total_assets=100_000_000, car_value=0, has_subscription_account=True, marriage_date="2023-03-01",
                house_head_status="세대주", residence_area="서울특별시", children_birth_dates=[])
    body.update(profile)
    body = {k: v for k, v in body.items() if v != "-"}    # "-" = 키 빼기
    out = {}
    for nid, n in ALL_NOTICES.items():
        for layer, rs in n.layers.items():
            if IR.DUAL in rs.inputs:
                r = client.post("/evaluate", json={"notice_id": nid, "layer": layer, "profile": body, "facts": no})
                assert r.status_code == 200, r.text
                got = r.json()
                got.pop("basis")                          # 판정 시각이 들어 있다 — 비교에서 뺀다
                out[(nid, layer)] = got
    return out


def test_evaluate_null_uses_both_cases():
    unk, one, two = _evaluate_all(dual_income=None), _evaluate_all(dual_income=False), _evaluate_all(dual_income=True)
    assert _evaluate_all(dual_income="-") == one           # 키 없음은 예전 그대로 외벌이(저장 형식·기존 화면 호환)
    asked = 0
    for k, r in unk.items():
        a, b = one[k]["verdict"], two[k]["verdict"]
        if a == b:
            assert r["verdict"] == a, k
        else:
            assert r["verdict"] not in CONFIRMED, k
        asked += any(IR.DUAL in q["fields"] for q in r["questions"]) and a != b
    assert asked, "맞벌이로 갈린 질문이 없으면 이 시험이 뜻이 없다"
    both_ok = [k for k in unk if one[k]["verdict"] == two[k]["verdict"] == "ELIGIBLE"]
    assert both_ok and all(unk[k]["verdict"] == "ELIGIBLE" for k in both_ok)   # 예전(null = 엔진 모름)엔 정보 부족이던 것


def test_evaluate_split_question_is_dual_only():
    """맞벌이로 갈린 조건은 fields가 맞벌이 여부만(소득·가구원수를 다시 묻지 않음). 여럿을 묻는 조건은 외벌이로도 정보 부족인 것
    (다른 입력이 빠짐 — 예: 복지 자격)뿐이다."""
    got, one = _evaluate_all(dual_income=None), _evaluate_all(dual_income=False)
    only = [q for r in got.values() for q in r["questions"] if q["fields"] == [IR.DUAL]]
    assert only
    for k, r in got.items():
        real = {i["rule_id"] for i in one[k]["unknown"]}
        for q in r["questions"]:
            if IR.DUAL in q["fields"] and len(q["fields"]) > 1:
                assert q["rule_id"] in real, (k, q["rule_id"])


def test_evaluate_single_null_is_single_income():
    for prof in ({"marital_status": "미혼", "household_size": 1, "marriage_date": None},
                 {"marital_status": "한부모", "household_size": 2, "marriage_date": None, "children_birth_dates": ["2022-01-10"]}):
        assert _evaluate_all(dual_income=None, **prof) == _evaluate_all(dual_income=False, **prof)
