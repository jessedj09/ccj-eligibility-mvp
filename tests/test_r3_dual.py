# -*- coding: utf-8 -*-
"""test_r3_dual.py — 문장 판정 운영 1단계(2026-11-30 사용자 결정 (4), 피드백 세션 경계 권고 11-30·12-01).

두 세션 판정자(A·B)가 같은 공고를 따로 판정하고 '판정 완료'를 남긴다. 둘 다 완료한 공고에서만 읽을 때 계산한다:
둘 다 '조건 아님' → 반영 / 둘 다 '새 조건' → 보류 / 갈림 → 보류하지 않고 '직접 확인 필요' 주석 / 판정 누락 → 보류.
완료 전·NullStore(완료 기록 없음)는 지금처럼 보류. 사람(operator)·정식 등록 기록이 늘 먼저.
공고 전체 훑기의 추가 발견(FULL_SCAN, 꺼 둔 채 넣음): 둘 다 찾음 → 그 줄이 걸린 계층 보류, 한쪽만 → 주석. 줄 맞추기는 원문 구간.
"""
import dataclasses
import json
import os
import uuid

import clause_resolution as CR
import draft
import grading
import pytest
import source_verify as sv
import store as S
from test_r3_resolution import IN_AREA, OTHER, OUTSIDE, SHA, MemStore, youth

A, B = "ProjectCCJ_work", "parsing"
BOTH = frozenset({A, B})
# 추가 발견용 쪽 글(정규화) — p.3에 미분류 문장(IN_AREA)과 장부가 고르지 않은 줄 둘
LINE1 = "신청자는공고일현재해당시에1년이상계속하여거주하여야합니다."
LINE2 = "다만과거5년이내공공임대주택에서퇴거한사실이있는자는신청할수없습니다."


@pytest.fixture(scope="module")
def base():
    return draft.make_draft(sv.pdf_path("N12").read_bytes(), pages=sv.pdf_pages("N12"), exclude="N12")


@pytest.fixture
def d(base):
    return dataclasses.replace(base, unclassified=[IN_AREA, OUTSIDE])


@pytest.fixture
def pages():
    p = [""] * 20
    p[2] = "■신청자격•" + sv.normalize(IN_AREA[1]) + "•" + LINE1 + "•" + LINE2 + "■선정방법추첨으로선정합니다."
    return p


class DualStore(MemStore):
    def __init__(self):
        super().__init__()
        self.done = {}

    def mark_judged(self, sha, judge):
        self.done.setdefault(sha, set()).add(judge)
        return True

    def judged_by(self, sha):
        return frozenset(self.done.get(sha, ()))

    def judge_rounds(self):
        return {sha: {j: None for j in js} for sha, js in self.done.items()}

    def judge_partners(self, judge):
        mine = {(r.sha256, r.sentence_id) for r in self.rows if r.judge == judge and r.source == "session"
                and r.verdict == CR.NOT_CONDITION and r.status != CR.REVOKED}
        return [r for r in self.rows if r.source == "session" and r.judge != judge and r.verdict == CR.NOT_CONDITION
                and r.status != CR.REVOKED and (r.sha256, r.sentence_id) in mine]

    def revoke_judge_cascade(self, judge, demote):
        for rid, status in demote:
            self.set_resolution_status(rid, status)
        revoked = self.revoke_judge(judge)
        rounds = sum(1 for js in self.done.values() if judge in js)
        for js in self.done.values():
            js.discard(judge)
        return {"demoted": len(demote), "revoked": revoked, "rounds": rounds}


def _vote(s, d, sent, verdict, judge):
    return CR.record(s, d, SHA, *sent, verdict, "session", judge)


def _apply(s, d):
    return CR.apply(d, SHA, s.resolutions_for(SHA, d.template), done=s.judged_by(SHA), rounds=s.judge_rounds())


def test_both_not_condition_releases_both_new_keeps_and_split_annotates(d):
    s = DualStore()
    _vote(s, d, IN_AREA, CR.NOT_CONDITION, A)
    _vote(s, d, IN_AREA, CR.NOT_CONDITION, B)
    _vote(s, d, OUTSIDE, CR.NEW_CONDITION, A)
    _vote(s, d, OUTSIDE, CR.NEW_CONDITION, B)
    s.mark_judged(SHA, A), s.mark_judged(SHA, B)
    d2 = _apply(s, d)
    assert d2.unclassified == [OUTSIDE] and [(r.page, r.status) for r in d2.resolved] == [(3, CR.ACTIVE)]
    # 갈림 — 보류하지 않고 '직접 확인 필요'
    s = DualStore()
    _vote(s, d, IN_AREA, CR.NOT_CONDITION, A)
    _vote(s, d, IN_AREA, CR.NEW_CONDITION, B)
    _vote(s, d, OUTSIDE, CR.NOT_CONDITION, A)
    _vote(s, d, OUTSIDE, CR.NOT_CONDITION, B)
    s.mark_judged(SHA, A), s.mark_judged(SHA, B)
    d2 = _apply(s, d)
    assert d2.unclassified == []
    split = [r for r in d2.resolved if r.status == CR.DISPUTED]
    assert [(r.page, r.via) for r in split] == [(3, "dual")] and "직접 확인 필요" in split[0].label


def test_split_does_not_turn_eligible_into_hold_but_both_new_does(d):
    s = DualStore()
    _vote(s, d, IN_AREA, CR.NEW_CONDITION, A)            # 순서가 바뀌어도(A '새 조건' → B '조건 아님') 갈림
    _vote(s, d, IN_AREA, CR.NOT_CONDITION, B)
    for j in (A, B):
        _vote(s, d, OUTSIDE, CR.NOT_CONDITION, j)
        s.mark_judged(SHA, j)
    d2 = _apply(s, d)
    r, checks = grading.judge(d2, youth(), "청년")
    assert (r.verdict, checks) == ("ELIGIBLE", [])                       # 엔진 판정 그대로
    shown = grading.resolved_for(d2, "청년")
    assert [(x["page"], x["status"]) for x in shown if x["status"] == CR.DISPUTED] == [(3, CR.DISPUTED)]
    # 둘 다 '새 조건'이면 보류
    s2 = DualStore()
    for j in (A, B):
        _vote(s2, d, IN_AREA, CR.NEW_CONDITION, j)
        _vote(s2, d, OUTSIDE, CR.NOT_CONDITION, j)
        s2.mark_judged(SHA, j)
    r, checks = grading.judge(_apply(s2, d), youth(), "청년")
    assert r.verdict == "MANUAL_REVIEW" and [c.page for c in checks] == [3]


def test_missing_or_malformed_or_not_done_keeps_the_hold(d):
    # 판정 누락: 둘 다 완료했지만 B가 IN_AREA를 판정하지 않음 → 보류
    s = DualStore()
    _vote(s, d, IN_AREA, CR.NOT_CONDITION, A)
    for j in (A, B):
        _vote(s, d, OUTSIDE, CR.NOT_CONDITION, j)
        s.mark_judged(SHA, j)
    assert _apply(s, d).unclassified == [IN_AREA]
    # 완료 전: 갈림이어도 계산하지 않음 — 지금처럼 보류(B의 '새 조건'이 막음)
    s = DualStore()
    _vote(s, d, IN_AREA, CR.NOT_CONDITION, A)
    _vote(s, d, IN_AREA, CR.NEW_CONDITION, B)
    s.mark_judged(SHA, A)
    assert IN_AREA in _apply(s, d).unclassified
    # NullStore: 완료 기록이 없으니 보류(세션 필수 문장 초안은 반영 안 됨)
    rows = [CR.make(d, SHA, *IN_AREA, CR.NOT_CONDITION, "session", A), CR.make(d, SHA, *IN_AREA, CR.NEW_CONDITION, "session", B)]
    assert S.NullStore().judged_by(SHA) == frozenset()
    assert IN_AREA in CR.apply(d, SHA, rows, done=S.NullStore().judged_by(SHA)).unclassified


def test_operator_record_wins_over_two_judges(d):
    s = DualStore()
    for j in (A, B):
        _vote(s, d, IN_AREA, CR.NOT_CONDITION, j)
        _vote(s, d, OUTSIDE, CR.NOT_CONDITION, A if j == A else B)
        s.mark_judged(SHA, j)
    CR.record(s, d, SHA, *IN_AREA, CR.NEW_CONDITION, "operator", "운영자1")
    assert IN_AREA in _apply(s, d).unclassified                         # 사람의 '새 조건'은 늘 보류
    s2 = DualStore()
    _vote(s2, d, IN_AREA, CR.NOT_CONDITION, A)
    _vote(s2, d, IN_AREA, CR.NEW_CONDITION, B)
    for j in (A, B):
        _vote(s2, d, OUTSIDE, CR.NOT_CONDITION, j)
        s2.mark_judged(SHA, j)
    CR.record(s2, d, SHA, *IN_AREA, CR.NOT_CONDITION, "operator", "운영자1")
    d2 = _apply(s2, d)
    assert d2.unclassified == [] and not [r for r in d2.resolved if r.status == CR.DISPUTED]   # 사람이 갈림을 정리


def test_operator_new_on_other_notice_of_same_program_wins_over_two_judges(d):
    """피드백 세션 12-02 검토 1: 같은 사업 다른 공고에서 사람이 같은 문장(sentence_key)을 '새 조건'으로 정해 두었으면
    이 공고에서 두 판정자가 '조건 아님'으로 같아도 보류."""
    other = "f" * 64
    s = DualStore()
    for j in (A, B):
        _vote(s, d, IN_AREA, CR.NOT_CONDITION, j)
        _vote(s, d, OUTSIDE, CR.NOT_CONDITION, j)
        s.mark_judged(SHA, j)
    assert _apply(s, d).unclassified == []
    CR.record(s, d, other, *IN_AREA, CR.NEW_CONDITION, "operator", "운영자1")
    assert CR.sentence_id(other, *IN_AREA) != CR.sentence_id(SHA, *IN_AREA)
    assert _apply(s, d).unclassified == [IN_AREA]
    # 세션의 다른 공고 '새 조건'은 두 판정자 규칙을 막지 않음(사람·정식 등록만)
    s2 = DualStore()
    for j in (A, B):
        _vote(s2, d, IN_AREA, CR.NOT_CONDITION, j)
        _vote(s2, d, OUTSIDE, CR.NOT_CONDITION, j)
        s2.mark_judged(SHA, j)
    CR.record(s2, d, other, *IN_AREA, CR.NEW_CONDITION, "session", A)
    assert _apply(s2, d).unclassified == []


# ------------------------------------------------------------------ 공고 전체 훑기의 추가 발견
def test_anchor_widens_to_line_and_rejects_text_not_in_page(pages):
    text = pages[2]
    a = CR.anchor(text, "다만 과거 5년 이내 공공임대주택에서")             # 앞부분만·띄어쓰기 다름
    assert text[a[0]:a[1]] == "•" + LINE2
    assert CR.anchor(text, "다만과거5년이내공공임대주택에서퇴거한") == a
    assert CR.anchor(text, "원문에 없는 문장을 지어 적었습니다") is None
    assert CR.anchor(text, "다만") is None                                # 너무 짧은 줄은 받지 않음
    with pytest.raises(ValueError):
        CR.record_finding(DualStore(), dataclasses.replace(d_empty(), unclassified=[]), SHA, pages, 3, "원문에 없는 줄입니다만", A)


def d_empty():
    return draft.Draft("ok", "", template="lh.happy")


def _finding_ids(s):
    return {r.sentence_id for r in s.rows if r.verdict == CR.NEW_CONDITION}


def test_both_judges_find_same_line_with_different_quoting_holds_its_layers(d, pages, monkeypatch):
    s = DualStore()
    for j in (A, B):
        for sent in (IN_AREA, OUTSIDE):
            _vote(s, d, sent, CR.NOT_CONDITION, j)
    CR.record_finding(s, d, SHA, pages, 3, "다만 과거 5년 이내 공공임대주택에서 퇴거한 사실이 있는 자", A, "1) 배제 대상")
    CR.record_finding(s, d, SHA, pages, 3, "과거5년이내 공공임대주택에서 퇴거한 사실이 있는 자는 신청할 수 없습니다", B, "1)")
    assert len(_finding_ids(s)) == 1                                       # 같은 줄 — 같은 문장 id
    s.mark_judged(SHA, A), s.mark_judged(SHA, B)
    assert _apply(s, d).unclassified == []                                # FULL_SCAN 꺼짐 — 기록만, 판정에 안 씀
    monkeypatch.setattr(CR, "FULL_SCAN", True)
    d2 = _apply(s, d)
    assert [p for p, _ in d2.unclassified] == [3]
    held = [lay for lay in d2.notice.layers if any(p == 3 for p, _ in grading.layer_clauses(d2, lay))]
    assert held == [lay for lay in d.notice.layers if any(p == 3 for p, _ in grading.layer_clauses(dataclasses.replace(d, unclassified=[IN_AREA]), lay))]
    r, checks = grading.judge(d2, youth(), "청년")
    assert r.verdict == "MANUAL_REVIEW" and checks[0].page == 3


def test_one_sided_finding_is_annotation_and_needs_both_done(d, pages, monkeypatch):
    monkeypatch.setattr(CR, "FULL_SCAN", True)
    s = DualStore()
    for j in (A, B):
        for sent in (IN_AREA, OUTSIDE):
            _vote(s, d, sent, CR.NOT_CONDITION, j)
    CR.record_finding(s, d, SHA, pages, 3, LINE1, A, "1) 거주 기간")
    s.mark_judged(SHA, A)
    d1 = _apply(s, d)
    assert not [r for r in d1.resolved if r.status == CR.DISPUTED]       # B가 아직 안 봄 — '한쪽만 찾음'으로 떨어지지 않음
    s.mark_judged(SHA, B)
    d2 = _apply(s, d)
    r, checks = grading.judge(d2, youth(), "청년")
    assert (r.verdict, checks) == ("ELIGIBLE", [])
    one = [x for x in d2.resolved if x.status == CR.DISPUTED]
    assert [(x.page, x.via) for x in one] == [(3, "finding")] and "검토자 한 명" in one[0].label


def test_finding_split_new_and_not_is_disputed(d, pages, monkeypatch):
    """피드백 세션 12-02 검토 2: 추가 발견을 한 판정자는 '새 조건', 다른 판정자는 '조건 아님'으로 기록 → 갈림(DISPUTED)."""
    monkeypatch.setattr(CR, "FULL_SCAN", True)
    s = DualStore()
    for j in (A, B):
        for sent in (IN_AREA, OUTSIDE):
            _vote(s, d, sent, CR.NOT_CONDITION, j)
    found = CR.record_finding(s, d, SHA, pages, 3, LINE2, A)
    _vote(s, d, (found[0].page, found[0].sentence), CR.NOT_CONDITION, B)
    s.mark_judged(SHA, A), s.mark_judged(SHA, B)
    d2 = _apply(s, d)
    assert d2.unclassified == []
    assert [(x.page, x.via) for x in d2.resolved if x.status == CR.DISPUTED] == [(3, "finding")]
    r, checks = grading.judge(d2, youth(), "청년")
    assert (r.verdict, checks) == ("ELIGIBLE", [])
    # 둘 다 '조건 아님'으로만 기록된 줄은 아무 표시 없음
    s2 = DualStore()
    for j in (A, B):
        for sent in (IN_AREA, OUTSIDE, (found[0].page, found[0].sentence)):
            _vote(s2, d, sent, CR.NOT_CONDITION, j)
        s2.mark_judged(SHA, j)
    assert not [x for x in _apply(s2, d).resolved if x.status == CR.DISPUTED]


def test_one_reported_line_spanning_two_existing_lines_counts_for_both(d, pages, monkeypatch):
    monkeypatch.setattr(CR, "FULL_SCAN", True)
    s = DualStore()
    for j in (A, B):
        for sent in (IN_AREA, OUTSIDE):
            _vote(s, d, sent, CR.NOT_CONDITION, j)
    CR.record_finding(s, d, SHA, pages, 3, LINE1, A)
    CR.record_finding(s, d, SHA, pages, 3, LINE2, A)
    got = CR.record_finding(s, d, SHA, pages, 3, LINE1[-12:] + "•" + LINE2[:14], B)   # 두 줄을 한 줄로 옮겨 적음
    assert len(got) == 2 and len(_finding_ids(s)) == 2
    s.mark_judged(SHA, A), s.mark_judged(SHA, B)
    assert len(_apply(s, d).unclassified) == 2                            # 두 줄 모두 '둘 다 찾음' → 보류
    # 미분류 문장과 겹치는 발견은 그 문장에 대한 '새 조건' 판정
    s2 = DualStore()
    got = CR.record_finding(s2, d, SHA, pages, 3, IN_AREA[1][:20], A)
    assert got[0].sentence_id == CR.sentence_id(SHA, *IN_AREA)


# ------------------------------------------------------------------ 운영 도구(answer) — 형식 틀림·누락은 보류, 완료 표시
class ToolStore(DualStore):
    def __init__(self, d):
        super().__init__()
        self.snap = draft.to_snapshot(d, SHA)

    def latest_analysis(self, sha, version):
        return self.snap if sha == SHA else None

    def analyzed_notices(self, days=120, version=None):
        return [{"sha256": SHA, "title": "시험 공고"}]


def test_answer_records_valid_verdicts_counts_missing_and_marks_done(d):
    import resolve_clauses as RC
    s = ToolStore(d)
    ans = {"sha256": SHA, "done": True, "verdicts": [
        {"sentence_id": CR.sentence_id(SHA, *IN_AREA), "verdict": "조건 아님", "reason": "d)"},
        {"sentence_id": CR.sentence_id(SHA, *OUTSIDE), "verdict": "아마도"},          # 형식 틀림
        {"sentence_id": "모르는:1:id", "verdict": "새 조건"}], "findings": []}
    got = RC.answer(s, ans, A)
    assert (got["verdicts"], got["missing"], got["done"], len(got["rejected"])) == (1, 1, True, 2)
    assert s.judged_by(SHA) == {A}
    rows = s.resolutions_for(SHA)
    assert [(r.judge, r.source, r.verdict) for r in rows] == [(A, "session", CR.NOT_CONDITION)]


def test_packet_hides_other_judges_answers(d, monkeypatch):
    import resolve_clauses as RC
    s = ToolStore(d)
    _vote(s, d, OUTSIDE, CR.NOT_CONDITION, A)                             # 참고 문장 — A 판정만으로 확정되는 기록
    monkeypatch.setattr(s, "get_pdf", lambda sha: None)
    p = RC.packet(s, SHA)
    assert {x["sentence_id"] for x in p["sentences"]} == {CR.sentence_id(SHA, *IN_AREA), CR.sentence_id(SHA, *OUTSIDE)}
    text = json.dumps({k: v for k, v in p.items() if k != "guideline"}, ensure_ascii=False, default=str)
    assert A not in text and "verdict" not in json.dumps(p["sentences"], ensure_ascii=False)
    assert "2판" in p["guideline"] and p["full_text"] == [] and "보관된 PDF" in p["note"]


TEST_URL = os.environ.get("TEST_DATABASE_URL", "").strip()


@pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL 없음 — 실제 DB 시험은 CI(postgres 서비스)에서")
def test_db_judge_rounds_round_trip():
    schema = "t_" + uuid.uuid4().hex[:10]
    s = S.Store(TEST_URL, schema=schema)
    try:
        assert s.migrate()
        assert s.judged_by(SHA) == frozenset()
        assert s.mark_judged(SHA, A) and s.mark_judged(SHA, A) and s.mark_judged(SHA, B)
        assert s.judged_by(SHA) == BOTH and set(s.judge_rounds()[SHA]) == BOTH
        assert s.migrate()
    finally:
        s._run(lambda c: c.execute(f'DROP SCHEMA "{schema}" CASCADE'))
        s.close()


# ------------------------------------------------------------------ 방향·연결 사실(사용자 결정 12-03 '방향 반영')
def _vote_dir(s, d, sent, judge, direction="", fact=""):
    return CR.record(s, d, SHA, *sent, CR.NEW_CONDITION, "session", judge, "", direction, fact)


def _both(d, a_kw, b_kw):
    s = DualStore()
    _vote_dir(s, d, IN_AREA, A, **a_kw)
    _vote_dir(s, d, IN_AREA, B, **b_kw)
    for j in (A, B):
        _vote(s, d, OUTSIDE, CR.NOT_CONDITION, j)
        s.mark_judged(SHA, j)
    return _apply(s, d)


def test_joint_direction_is_conservative_and_fact_needs_agreement():
    R = lambda direction="", fact="": CR.Resolution(SHA, "x", 1, "s", CR.NEW_CONDITION, CR.REQUIRED, "session", "j",  # noqa: E731
                                                    direction=direction, fact=fact)
    assert CR.joint([R("widen"), R("widen")]) == ("widen", "")
    assert CR.joint([R("widen"), R("compute")]) == ("narrow", "")
    assert CR.joint([R("widen"), R("")]) == ("narrow", "")                      # 모름은 좁힘
    assert CR.joint([R(fact="past_happy_housing"), R(fact="past_happy_housing")]) == ("narrow", "past_happy_housing")
    assert CR.joint([R(fact="past_happy_housing"), R()])[1] == ""                # 한쪽만 연결 — 없음
    with pytest.raises(ValueError):
        CR.make(None, SHA, 3, "문장", CR.NEW_CONDITION, "session", A, direction="sideways")


def test_both_widen_does_not_block_eligible_but_flags_ineligible(d):
    d2 = _both(d, {"direction": "widen"}, {"direction": "widen"})
    assert d2.unclassified == [] and d2.widening == [IN_AREA]
    r, checks = grading.judge(d2, youth(), "청년")
    assert (r.verdict, checks) == ("ELIGIBLE", [])                                # 넓힘은 '지원 가능'을 막지 않는다
    r, checks = grading.judge(d2, dataclasses.replace(youth(), home_ownership="주택보유"), "청년")
    assert r.verdict == "MANUAL_REVIEW" and [c.kind for c in checks] == ["widen"] and checks[0].page == 3
    from display_status import display_result
    shown = display_result(r.verdict, r.review_reasons, len(checks), {c.kind for c in checks}, r.unknown)
    assert shown.group == "보류" and "확인 필요" in shown.title and "넓히는" in shown.todo
    # 정보 부족은 그대로(입력하면 판정) — 확인할 곳만 덧붙임
    r, checks = grading.judge(d2, dataclasses.replace(youth(), monthly_income=None), "청년")
    if r.verdict == "NEEDS_INFO":
        assert [c.kind for c in checks] == ["widen"]
        assert display_result(r.verdict, r.review_reasons, 1, {"widen"}, r.unknown).kind == "input"


def test_both_compute_does_not_block_eligible_and_flags_only_calc_ineligible(d):
    """두 판정자 모두 '계산 바꿈'(산정 방법 문장, 12-13 사용자 승인 A안) — 보류하지 않고 '산정 기준 확인'.
    지원 가능은 막지 않고, 산정에 걸리는 조건(소득·자산 등)으로 지원 불가일 때만 확인 필요. 나이·주택 소유로 불가면 그대로."""
    assert CR.joint([_R("compute"), _R("compute")]) == ("compute", "")
    assert CR.joint([_R("compute"), _R("narrow")]) == ("narrow", "")
    d2 = _both(d, {"direction": "compute"}, {"direction": "compute"})
    assert d2.unclassified == [] and not d2.widening
    got = [r for r in d2.resolved if r.status == CR.COMPUTE]
    assert [(r.page, r.sentence) for r in got] == [IN_AREA] and got[0].label.startswith("산정 기준 확인")
    r, checks = grading.judge(d2, youth(), "청년")
    assert (r.verdict, checks) == ("ELIGIBLE", [])                                # 지원 가능은 막지 않는다
    shown = grading.resolved_for(d2, "청년")                                      # 재판소 결과에 '산정 기준 확인'으로 보인다
    assert any(x["status"] == CR.COMPUTE and x["page"] == 3 for x in shown)
    # 청년 계층의 소득·자산은 순위 갈래 안 조건 — 갈래 입력을 다 채워 소득으로 떨어지게 한다
    rich = dataclasses.replace(youth(), monthly_income=50_000_000, total_assets=5_000_000_000,
                               parents_count=2, parents_monthly_income=50_000_000,
                               parents_total_assets=5_000_000_000, parents_car_value=0,
                               registered_with_parents=False, is_supported_single_parent=False,
                               welfare_status="해당없음", parent_welfare_status="해당없음")
    r, checks = grading.judge(d2, rich, "청년")
    assert r.verdict == "MANUAL_REVIEW" and [c.kind for c in checks] == ["compute"] and checks[0].page == 3
    from display_status import display_result
    shown = display_result(r.verdict, r.review_reasons, len(checks), {c.kind for c in checks}, r.unknown)
    assert shown.group == "보류" and "확인 필요" in shown.title and "산정 방법" in shown.todo
    # 이 문장('6개월 이상 거주')은 산정 낱말이 없어 모든 칸으로 본다(보수적) — 주택 소유·나이로 불가도 확인 필요
    for other in (dict(home_ownership="주택보유"), dict(age=50)):
        r, checks = grading.judge(d2, dataclasses.replace(youth(), **other), "청년")
        assert r.verdict == "MANUAL_REVIEW" and [c.kind for c in checks] == ["compute"], other
    # 소득 산정 문장이면 소득으로 불가일 때만 — 주택 소유·나이로 불가는 그대로
    d3 = dataclasses.replace(d2, resolved=[dataclasses.replace(x, sentence="월평균소득은 근로소득과 사업소득을 합산합니다")
                                           if x.status == CR.COMPUTE else x for x in d2.resolved])
    r, checks = grading.judge(d3, rich, "청년")
    assert r.verdict == "MANUAL_REVIEW" and [c.kind for c in checks] == ["compute"]
    for other in (dict(home_ownership="주택보유"), dict(age=50)):
        r, checks = grading.judge(d3, dataclasses.replace(youth(), **other), "청년")
        assert (r.verdict, checks) == ("INELIGIBLE", []), other
    # 실패가 둘인데 하나(주택 보유)는 산정 문장과 상관없으면 다시 계산해도 불가 — 그대로(12-13 운영 점검: 청약통장 + 유형 미달 미혼)
    both = dataclasses.replace(rich, home_ownership="주택보유")
    r, checks = grading.judge(d3, both, "청년")
    assert len(r.failed) >= 2 and (r.verdict, checks) == ("INELIGIBLE", [])
    r, checks = grading.judge(d2, both, "청년")                                  # 낱말 없는 문장은 모든 실패에 걸림 — 확인 필요
    assert r.verdict == "MANUAL_REVIEW" and [c.kind for c in checks] == ["compute"]
    # 실패 목록이 빈 지원 불가(지금 경로엔 없음)는 예전처럼 낱말 없는 문장만 — d2는 붙고 d3(소득 문장)는 안 붙음
    assert [c.kind for c in grading.compute_checks(d2, "청년", [])] == ["compute"]
    assert grading.compute_checks(d3, "청년", []) == []
    r, checks = grading.judge(d2, dataclasses.replace(youth(), monthly_income=None), "청년")
    if r.verdict == "NEEDS_INFO":
        assert [c.kind for c in checks] == ["compute"]
        assert display_result(r.verdict, r.review_reasons, 1, {"compute"}, r.unknown).kind == "input"


def test_compute_sentence_fields_follow_its_words():
    """산정 문장마다 바꿀 수 있는 입력 칸을 낱말로 고른다(검토 12-13) — 소득 산정 문장 때문에 주택 보유 불가까지 보류하지 않게,
    주택 소유 판정 방법 문장이면 주택 보유 불가도 확인 필요가 되게. 낱말이 없으면 전부."""
    f = grading.calc_fields
    income = f("5무주택세대구성원전원의월평균소득이 전년도도시근로자 가구원수(직계존속은 1년이상 같은 주민등록표등본에 올라있는 경우만 포함)별 130%")
    assert "monthly_income" in income and "household_size" in income and "home_ownership" not in income   # '무주택세대구성원'은 자격 이름
    house = f("소형·저가주택을 1호 소유한 경우 무주택으로 봅니다. 분양권·입주권도 주택으로 봅니다")
    assert "home_ownership" in house and "monthly_income" not in house
    assert "total_assets" in f("금융회사등으로부터 받은 대출금은 부채로 차감") and "subscription_payment_count" in f("납입인정 회차는 월 1회")
    assert f("신청자 본인은 해당 지역에 6개월 이상 거주하여야 합니다") is None          # 낱말 없음 → 어떤 조건으로 불가여도
    assert "age" in f("연령은 만 나이로 계산하며 병역 복무기간은 제외") and "marriage_date" in f("혼인기간은 혼인신고일 기준")
    kids = f("태아를 포함한 자녀 수")
    assert {"has_children", "youngest_child_birth_date"} <= kids
    assert "has_subscription_account" in f("청약통장 가입은 공고일 현재 기준") and "income_tax_5y" in f("소득세 납부 5년")


def test_fetus_with_household_words_is_household_only():
    """12-14 사용자 B안 — 가구원수 낱말과만 함께 나오는 '태아'는 가구원수 산정이라 자녀 묶음에 걸지 않는다(의정부 S1 p.15 소득표 각주가
    자녀 0명인 사람의 다자녀·신생아 '지원 불가'까지 확인 필요로 만들던 것). '자녀'가 같이 있거나 '태아'만 있으면 지금처럼 자녀 묶음."""
    f = grading.calc_fields
    kid_fields = {"has_children", "youngest_child_birth_date", "children_birth_dates"}
    s1 = ("※임신중인태아도가구원수에포함특별공급다자녀가구우선공급(90%)도시근로자가구당월평균소득액의120%9,040,51610,562,642"
          "11,192,38211,887,51612,582,64913,277,783도시근로자가구당월평균소득액의130%(본인및배우자가모두")   # 운영 산정 문장 앞부분(24f221171d1f)
    assert not (f(s1) & kid_fields) and {"household_size", "monthly_income"} <= f(s1)   # '다자녀가구'는 공급 유형 이름(_TERMS)
    assert not (f("임신 중인 태아도 가구원수에 포함") & kid_fields) and "household_size" in f("임신 중인 태아도 가구원수에 포함")
    assert kid_fields <= f("태아도 가구원수 및 자녀수에 포함")      # '자녀'가 같이 있으면 그대로
    assert kid_fields <= f("태아는 임신진단서로 확인합니다")          # '태아'만 따로 나오면 그대로
    assert kid_fields <= f("다자녀가구 특별공급의 자녀수는 태아를 포함")   # 유형 이름을 지워도 자녀 산정 문장은 그대로
    # 조건까지: 공공분양 다자녀 자녀 수 조건(N49-S0-kids)으로 불가면 S1 문장은 걸리지 않고(그대로 지원 불가), 자녀 산정 문장은 걸린다
    from notices_data import ALL_NOTICES
    kids = next(c for c in ALL_NOTICES["N49"].layers["다자녀가구"].conditions if c.rule_id == "N49-S0-kids")
    used = kids.inputs | kids.depends
    assert not (f(s1) & used) and f("태아도 가구원수 및 자녀수에 포함") & used


def test_compute_fields_are_names_conditions_really_read():
    """CALC_GROUPS의 칸마다 등록 조건 하나 이상이 읽는다 — 이름이 어긋나면(예: children_birth_dates — 조건은 has_children을 읽음)
    그 묶음의 산정 문장이 어떤 지원 불가에도 이어지지 않는다(검토 12-13)."""
    from notices_data import ALL_NOTICES
    read = set()

    def walk(cs):
        for c in cs:
            read.update(c.inputs)
            walk([x for t in c.tracks or [] for x in t.conditions])
    for n in ALL_NOTICES.values():
        for ls in n.layers.values():
            walk(ls.conditions)
    assert set(grading.CALC_FIELDS) <= read, set(grading.CALC_FIELDS) - read


def test_function_reads_reach_condition_inputs():
    """인자 대신 프로필을 직접 읽는 함수도 그 칸을 남긴다(검토 12-14 — 자녀 조건 13개의 inputs가 비어 자녀·태아 산정 문장이 그 실패에
    걸리지 않고 모름일 때 질문 칸도 없던 것). children_on_or_after(자녀 조건 자체)는 inputs에, child_bonus_count(결정표 안 가산)는
    산정 대조용 depends에만 — inputs에 넣으면 소득·자산·자동차 조건의 질문·'이 계층 기준' 설명이 자녀 칸으로 번진다(검토 2차)."""
    import json
    from pathlib import Path
    from notices_data import ALL_NOTICES
    from form_spec import form_for
    import rule_data
    assert rule_data.FUNCTION_READS == {"children_on_or_after": ("children_birth_dates",)}
    assert rule_data.FUNCTION_DEPENDS == {"child_bonus_count": ("children_birth_dates",)}
    # 규칙 원본에서 children_on_or_after를 쓰는 조건 = inputs에 자녀 칸이 있는 조건(그 밖으로 번지지 않음)
    uses = set()

    def scan(x, cid=None):
        if isinstance(x, dict):
            cid = x.get("id", cid) if "check" in x or "tracks" in x else cid
            if x.get("fn") == "children_on_or_after":
                uses.add(cid)
            for v in x.values():
                scan(v, cid)
        elif isinstance(x, list):
            for v in x:
                scan(v, cid)
    for f in Path(__file__).resolve().parents[1].joinpath("rules", "notices").glob("*.json"):
        scan(json.loads(f.read_text(encoding="utf-8")))
    conds, empty = {}, set()

    def walk(cs):
        for c in cs:
            conds[c.rule_id] = c
            if not c.inputs:
                empty.add(c.rule_id.rsplit("-", 1)[-1])
            walk([x for t in c.tracks or [] for x in t.conditions])
    for n in ALL_NOTICES.values():
        for ls in n.layers.values():
            walk(ls.conditions)
    with_kids = {rid for rid, c in conds.items() if "children_birth_dates" in c.inputs and not c.tracks}
    assert uses and with_kids == uses, (with_kids ^ uses)
    for rid in ("N25-P-children", "N49-S0-kids", "N57-L1-kids", "N49-S4-newborn"):
        assert "children_birth_dates" in conds[rid].inputs, rid
    assert grading.calc_fields("태아를 포함한 자녀 수") & conds["N25-P-children"].inputs
    assert empty <= {"sub", "R10"}, empty                           # 입력이 빈 조건은 늘 충족인 청약통장 '입주 전까지'뿐
    # 가산 표를 쓰는 소득 조건: inputs·질문·설명은 그대로, 산정 대조(depends)에만 자녀 칸
    inc = conds["N1-M-income"]
    assert "children_birth_dates" not in inc.inputs and "children_birth_dates" in inc.depends and inc.inputs <= inc.depends
    form = {f["name"]: f for f in form_for(ALL_NOTICES["N1"], "신혼부부")["fields"]}
    assert inc.note in form["monthly_income"].get("scope", []), form["monthly_income"].get("scope")
    got = grading._failed_inputs(DummyDraft(ALL_NOTICES["N1"]), "신혼부부", ["N1-M-income", "없는-조건"])   # 조건마다 inputs ∪ depends
    assert len(got) == 2 and got[0] >= {"monthly_income", "children_birth_dates"} and got[1] == frozenset()


class DummyDraft:
    def __init__(self, notice):
        self.notice = notice


def _R(direction="", fact=""):
    return CR.Resolution(SHA, "x", 1, "s", CR.NEW_CONDITION, CR.REQUIRED, "session", "j", direction=direction, fact=fact)


def test_split_direction_keeps_the_hold(d):
    d2 = _both(d, {"direction": "widen"}, {"direction": "narrow"})
    assert d2.unclassified == [IN_AREA] and not d2.widening
    r, _ = grading.judge(d2, youth(), "청년")
    assert r.verdict == "MANUAL_REVIEW"


def test_same_linked_fact_replaces_the_sentence_with_the_question(d):
    d2 = _both(d, {"fact": "past_happy_housing"}, {"fact": "past_happy_housing"})
    assert d2.facts.get("past_happy_housing") == 3 and d2.fact_lines == [(*IN_AREA, "past_happy_housing")]
    assert grading.layer_clauses(d2, "청년") == []                               # 질문이 이 계층에 걸림 — 문장 대신 질문
    r, checks = grading.judge(d2, youth(), "청년")
    assert (r.verdict, checks) == ("ELIGIBLE", [])                                # 질문(extra_facts.apply)이 대신 — 답 없음이면 그쪽이 낮춘다
    # 질문이 걸리지 않는 계층(특례 질문은 '신혼부부' 계층만)에서는 보류를 유지 — 피드백 세션 12-03 K 검토
    d4 = _both(d, {"fact": "used_marriage_birth_special"}, {"fact": "used_marriage_birth_special"})
    assert grading.layer_clauses(d4, "청년") == [IN_AREA]
    r, checks = grading.judge(d4, youth(), "청년")
    assert r.verdict == "MANUAL_REVIEW" and [c.page for c in checks] == [3]
    d3 = _both(d, {"fact": "past_happy_housing"}, {"fact": "account_converting"})
    assert d3.unclassified == [IN_AREA]                                           # 연결이 갈림 — 없음, 보류


def test_answer_takes_direction_and_fact_and_rejects_bad_values(d):
    import resolve_clauses as RC
    s = ToolStore(d)
    sid = CR.sentence_id(SHA, *IN_AREA)
    ans = {"sha256": SHA, "verdicts": [
        {"sentence_id": sid, "verdict": "새 조건", "direction": "넓힘", "fact": None},
        {"sentence_id": CR.sentence_id(SHA, *OUTSIDE), "verdict": "새 조건", "direction": "옆으로"},
        {"sentence_id": CR.sentence_id(SHA, *OUTSIDE), "verdict": "새 조건", "fact": "없는_사실"}], "findings": []}
    got = RC.answer(s, ans, A)
    assert got["verdicts"] == 1 and len(got["rejected"]) == 2
    r = next(r for r in s.rows if r.sentence_id == sid)
    assert (r.direction, r.fact) == ("widen", "")
    packet_facts = [f.id for f in __import__("extra_facts").FACTS]
    assert "past_happy_housing" in packet_facts and "fact" in RC.ANSWER_HELP


def test_full_scan_finding_both_widen_goes_to_widening(d, pages, monkeypatch):
    monkeypatch.setattr(CR, "FULL_SCAN", True)
    s = DualStore()
    for j in (A, B):
        for sent in (IN_AREA, OUTSIDE):
            _vote(s, d, sent, CR.NOT_CONDITION, j)
        CR.record_finding(s, d, SHA, pages, 3, LINE1, j, "", "widen")
        s.mark_judged(SHA, j)
    d2 = _apply(s, d)
    assert d2.unclassified == [] and [p for p, _ in d2.widening] == [3]


# ------------------------------------------------------------------ 12-04 빈틈 ①② — 문장 사전·판정자 되돌리기(운영 기록 시작 전)
THIRD = "c" * 64
C = "api-c"


def _vote_at(s, d, sha, sent, verdict, judge, done=True):
    r = CR.record(s, d, sha, *sent, verdict, "session", judge)
    if done:
        s.mark_judged(sha, judge)                          # 그 공고를 판정 완료(문장 사전은 완료한 판정자 기록만 — 12-05)
    return r


def test_session_dictionary_needs_two_judges_on_enough_notices(d):
    """빈틈 ①: 판정자 하나의 '참고' 문장 확정은 그 공고에서만 — 같은 사업 다른 공고로는 두 판정자 일치가 SESSION_DICT_MIN_NOTICES건 있어야."""
    assert CR.SESSION_DICT_MIN_NOTICES == 2
    s = DualStore()
    assert _vote_at(s, d, OTHER, OUTSIDE, CR.NOT_CONDITION, A).status == CR.ACTIVE     # 참고 문장 — 판정자 하나로 그 공고에선 확정
    assert _apply(s, d).unclassified == d.unclassified                                  # 다른 공고로는 옮기지 않음
    _vote_at(s, d, THIRD, OUTSIDE, CR.NOT_CONDITION, B)
    assert _apply(s, d).unclassified == d.unclassified                                  # 공고마다 판정자 하나씩 — 아직
    _vote_at(s, d, OTHER, OUTSIDE, CR.NOT_CONDITION, B)
    assert _apply(s, d).unclassified == d.unclassified                                  # 두 판정자 일치 공고 1건 — 아직
    _vote_at(s, d, THIRD, OUTSIDE, CR.NOT_CONDITION, A)
    d2 = _apply(s, d)                                                                   # 2건 — 옮김
    assert d2.unclassified == [IN_AREA] and [(r.via, r.status) for r in d2.resolved] == [("dictionary", CR.ACTIVE)]
    _vote_at(s, d, THIRD, OUTSIDE, CR.NEW_CONDITION, C)                                 # 같은 사업 어디서든 '새 조건'이면 막음(그대로)
    assert _apply(s, d).unclassified == d.unclassified


REQ = (3, "신청자 본인은 서울특별시에 6개월 이상 거주하여야 합니다")    # 자격 영역 안 — 필수, 지시어 없음(IN_AREA는 '해당'이라 사전 제외)


def test_session_dictionary_counts_required_agreement_and_operator_still_moves_alone(d):
    d = dataclasses.replace(d, unclassified=[REQ, OUTSIDE])
    assert CR.tier(d.doc, *REQ) == CR.REQUIRED
    s = DualStore()
    for sha in (OTHER, THIRD):
        _vote_at(s, d, sha, REQ, CR.NOT_CONDITION, A)
        assert _apply(s, d).unclassified == d.unclassified                              # 필수 — 판정자 하나(초안)는 옮기지 않음
        _vote_at(s, d, sha, REQ, CR.NOT_CONDITION, B)                                   # 두 번째 동의로 둘 다 확정
    assert _apply(s, d).unclassified == [OUTSIDE]
    s = DualStore()
    s.save_resolution(CR.make(d, OTHER, *OUTSIDE, CR.NOT_CONDITION, "operator", "운영자1"))   # 사람 기록은 하나로(지금과 같음)
    assert _apply(s, d).unclassified == [REQ]


def test_revoke_judge_undoes_partner_confirmation_and_done_mark(d):
    """빈틈 ②·모델 교체: A를 되돌리면 A 동의로 확정된 B의 필수 문장 기록은 처음 상태로, A의 완료 표시도 지움 — 새 판정자 C와 다시 두 판정자 규칙."""
    s = DualStore()
    for j in (A, B):
        _vote(s, d, IN_AREA, CR.NOT_CONDITION, j)
        _vote(s, d, OUTSIDE, CR.NOT_CONDITION, j)
        s.mark_judged(SHA, j)
    assert _apply(s, d).unclassified == []
    assert CR.revoke_judge(s, A) == {"demoted": 1, "revoked": 2, "rounds": 1}
    assert s.judged_by(SHA) == frozenset({B})
    assert next(r for r in s.rows if r.judge == B and r.page == IN_AREA[0]).status == CR.PROPOSED
    d2 = _apply(s, d)
    assert d2.unclassified == [IN_AREA]                    # 필수 문장은 판정자 하나로 풀리지 않음 — 다시 보류
    assert [(r.page, r.via) for r in d2.resolved] == [(OUTSIDE[0], "direct")]   # 참고 문장은 판정자 하나로 확정(11-15 설계 그대로)
    for sent in (IN_AREA, OUTSIDE):
        _vote(s, d, sent, CR.NOT_CONDITION, C)
    s.mark_judged(SHA, C)
    assert _apply(s, d).unclassified == []                 # B + C 두 판정자 규칙
    # C가 '새 조건'이었다면 갈림('직접 확인 필요')
    s2 = DualStore()
    for j in (A, B):
        _vote(s2, d, IN_AREA, CR.NOT_CONDITION, j)
        s2.mark_judged(SHA, j)
    CR.revoke_judge(s2, A)
    _vote(s2, d, IN_AREA, CR.NEW_CONDITION, C)
    s2.mark_judged(SHA, C)
    assert [r.status for r in _apply(s2, d).resolved if r.page == IN_AREA[0]] == [CR.DISPUTED]


def test_revoke_keeps_confirmation_when_two_other_judges_agree_and_dictionary_follows(d):
    d = dataclasses.replace(d, unclassified=[REQ, OUTSIDE])
    s = DualStore()
    for sha in (OTHER, THIRD):
        for j in (A, B, C):
            _vote_at(s, d, sha, REQ, CR.NOT_CONDITION, j)
    assert _apply(s, d).unclassified == [OUTSIDE]
    assert CR.revoke_judge(s, A)["demoted"] == 0           # B·C가 같은 판단 — 확정 유지
    assert _apply(s, d).unclassified == [OUTSIDE]          # 사전도 B·C로 그대로
    CR.revoke_judge(s, B)                                  # C 하나만 남음 — 사전에서 빠짐
    assert _apply(s, d).unclassified == d.unclassified
    assert all(r.status == CR.PROPOSED for r in s.rows if r.judge == C)


def test_cli_revoke_reports_all_three_counts(d, capsys):
    import resolve_clauses as RC
    s = DualStore()
    for j in (A, B):
        _vote(s, d, IN_AREA, CR.NOT_CONDITION, j)
        s.mark_judged(SHA, j)
    RC.cmd_revoke(s, type("A", (), {"judge": A})())
    assert "1건 취소 · 짝 기록 1건 처음 상태로 · 완료 표시 1건 지움" in capsys.readouterr().out


def test_dictionary_for_a_required_sentence_needs_required_judgments_elsewhere(d):
    """빈틈 ①의 나머지(피드백 세션 12-04): 다른 공고에서 '참고'로 판정된 문장은 이 공고에서 '필수'인 자리에 옮기지 않는다 — 필수로 판정된 기록이면 옮김.
    사람 기록도 같다(참고로 본 운영자 판정을 필수 자리에 쓰지 않음)."""
    text = OUTSIDE[1]
    here = dataclasses.replace(d, unclassified=[(3, text)])                 # 같은 문장이 이 공고에선 자격 영역(p.3) — 필수
    assert CR.tier(here.doc, 3, text) == CR.REQUIRED and CR.tier(d.doc, *OUTSIDE) == CR.REFERENCE
    s = DualStore()
    for sha in (OTHER, THIRD):
        for j in (A, B):
            _vote_at(s, d, sha, OUTSIDE, CR.NOT_CONDITION, j)               # 다른 공고에선 p.12 — 참고로 판정
    assert _apply(s, d).unclassified == [IN_AREA]                           # 참고 자리에는 옮김
    assert _apply(s, here).unclassified == here.unclassified                # 필수 자리에는 옮기지 않음
    for sha in (OTHER, THIRD):
        for j in (A, B):
            _vote_at(s, d, sha, (3, text), CR.NOT_CONDITION, j)             # 다른 공고에서도 필수로 판정
    assert _apply(s, here).unclassified == []
    s = DualStore()
    s.save_resolution(CR.make(d, OTHER, *OUTSIDE, CR.NOT_CONDITION, "operator", "운영자1"))   # 사람의 참고 판정 하나
    assert _apply(s, here).unclassified == here.unclassified


def test_revoking_one_judge_brings_the_hold_back_on_other_notices_too(d):
    """피드백 세션 시험 제안: 판정자 하나를 되돌리면 사전으로 풀렸던 다른 공고도 다시 보류."""
    s = DualStore()
    for sha in (OTHER, THIRD):
        for j in (A, B):
            _vote_at(s, d, sha, OUTSIDE, CR.NOT_CONDITION, j)
    assert _apply(s, d).unclassified == [IN_AREA]
    CR.revoke_judge(s, B)
    assert _apply(s, d).unclassified == d.unclassified


def test_dictionary_counts_only_judges_who_finished_that_notice(d):
    """피드백 세션 12-05 검토 ②: 중간에 끊긴 실행(기록 일부만 있고 판정 완료 표시 없음)의 판정은 문장 사전의 일치로 세지 않는다."""
    s = DualStore()
    for sha in (OTHER, THIRD):
        _vote_at(s, d, sha, OUTSIDE, CR.NOT_CONDITION, A)
        _vote_at(s, d, sha, OUTSIDE, CR.NOT_CONDITION, B, done=(sha == OTHER))     # THIRD에서 B는 완료 표시 없음
    assert _apply(s, d).unclassified == d.unclassified
    s.mark_judged(THIRD, B)
    assert _apply(s, d).unclassified == [IN_AREA]
    assert CR.apply(d, SHA, s.resolutions_for(SHA, d.template)).unclassified == d.unclassified   # 완료 정보가 없으면 세션 판정은 옮기지 않음


class Failing(DualStore):
    """저장소 실패를 흉내 — 읽기 실패(None) 또는 되돌리기 트랜잭션 실패(None)."""

    def __init__(self, partners_fail=False, cascade_fail=False):
        super().__init__()
        self.partners_fail, self.cascade_fail = partners_fail, cascade_fail

    def judge_partners(self, judge):
        return None if self.partners_fail else super().judge_partners(judge)

    def revoke_judge_cascade(self, judge, demote):
        return None if self.cascade_fail else super().revoke_judge_cascade(judge, demote)


@pytest.mark.parametrize("fail", ["partners", "cascade"])
def test_revoke_judge_fails_closed_and_changes_nothing(d, fail):
    """피드백 세션 12-05 검토 ①: 저장소가 중간에 실패해도 '판정자 하나로 필수 문장이 풀리는' 중간 상태가 생기지 않는다 — 오류로 멈추고 그대로."""
    s = Failing(partners_fail=fail == "partners", cascade_fail=fail == "cascade")
    for j in (A, B):
        _vote(s, d, IN_AREA, CR.NOT_CONDITION, j)
        s.mark_judged(SHA, j)
    before = (list(s.rows), s.judged_by(SHA))
    with pytest.raises(RuntimeError, match="아무것도"):
        CR.revoke_judge(s, A)
    assert (s.rows, s.judged_by(SHA)) == before


@pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL 없음 — 실제 DB 시험은 CI(postgres 서비스)에서")
def test_db_revoke_judge_cascade_round_trip(d):
    schema = "t_" + uuid.uuid4().hex[:10]
    s = S.Store(TEST_URL, schema=schema)
    try:
        assert s.migrate()
        for j in (A, B):
            CR.record(s, d, SHA, *IN_AREA, CR.NOT_CONDITION, "session", j)
            CR.record(s, d, SHA, *OUTSIDE, CR.NOT_CONDITION, "session", j)
            s.mark_judged(SHA, j)
        assert {(r.judge, r.page) for r in s.judge_partners(A)} == {(B, IN_AREA[0]), (B, OUTSIDE[0])}
        assert CR.revoke_judge(s, A) == {"demoted": 1, "revoked": 2, "rounds": 1}
        left = s.resolutions_for(SHA)
        assert {(r.judge, r.page, r.status) for r in left} == {(B, IN_AREA[0], CR.PROPOSED), (B, OUTSIDE[0], CR.ACTIVE)}
        assert s.judged_by(SHA) == frozenset({B}) and s.judge_partners(A) == []
        assert CR.apply(d, SHA, left, done=s.judged_by(SHA), rounds=s.judge_rounds()).unclassified == [IN_AREA]
    finally:
        s._run(lambda c: c.execute(f'DROP SCHEMA "{schema}" CASCADE'))
        s.close()


@pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL 없음 — 실제 DB 시험은 CI(postgres 서비스)에서")
def test_db_revoke_cascade_with_wrong_status_changes_nothing(d):
    """12-06 assert 정리: 짝 기록 상태 목록에 틀린 값이 하나라도 섞이면 트랜잭션을 열기 전에 StoreMisuse — 앞의 맞는 값도 쓰지 않고
    기록·판정 완료 표시가 그대로(예전 assert는 python -O면 사라져 틀린 상태가 그대로 저장됐다)."""
    schema = "t_" + uuid.uuid4().hex[:10]
    s = S.Store(TEST_URL, schema=schema)
    try:
        assert s.migrate()
        for j in (A, B):
            CR.record(s, d, SHA, *IN_AREA, CR.NOT_CONDITION, "session", j)
            s.mark_judged(SHA, j)
        before = ([(r.id, r.status) for r in s.resolutions_for(SHA)], s.judged_by(SHA))
        partner = next(r for r in s.resolutions_for(SHA) if r.judge == B)
        with pytest.raises(S.StoreMisuse, match="허용하지 않는 값"):
            s.revoke_judge_cascade(A, [(partner.id, CR.PROPOSED), (partner.id, CR.ACTIVE)])
        assert ([(r.id, r.status) for r in s.resolutions_for(SHA)], s.judged_by(SHA)) == before
    finally:
        s._run(lambda c: c.execute(f'DROP SCHEMA "{schema}" CASCADE'))
        s.close()
