# -*- coding: utf-8 -*-
"""test_ledger_subitems.py — 하위 항목 숨김 결함(묶음 D [안·하위] 32·34·35, 2026-11-30) 재발 방지.

① 자르기: ㉮·㉠·ⓐ·㈎·(가)·(주) 머리표 줄은 앞 단위에 붙지 않고 새 단위가 된다(그 줄만 따로 본다 — R-③ 판정 지침 6)).
② 분류: 자격 영역 안에서 근거 문장 바로 뒤 '-'·'①' 줄도 그 줄 자체가 근거가 아니면 '근거(하위 항목)'으로 통과하지 않는다.
③ units_diff의 문장 id는 R-③ 기록(clause_resolution.sentence_id)과 같은 정의다.
"""
import sys
from pathlib import Path

import pytest
import source_verify as sv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import clause_ledger as CL  # noqa: E402
import units_diff as UD  # noqa: E402

SUB = ["  ㉮ 다만, 신청자의 직계비속이 소유한 주택이 있는 경우에는 무주택으로 보지 아니함",
       "  - 위 소득 기준은 신청자가 세대원인 경우 세대주의 소득을 포함하여 적용합니다",
       "  ※ 상기 자산에는 신청자 명의의 해외 부동산 평가액을 더합니다",
       "  ① 나이 요건은 신청자 본인 외에 배우자도 함께 충족하여야 함",
       "  (주) 위 자동차 기준을 초과하는 경우라도 생업용 화물차 1대는 제외하지 아니한다"]
KEYS = ["직계비속이소유한주택", "세대주의소득을포함", "해외부동산평가액", "배우자도함께충족", "생업용화물차"]


@pytest.mark.parametrize("head", ["㉮", "㉠", "ⓐ", "㈎", "(가)", "(주)", "주)", "(주1)"])
def test_sub_item_heads_open_a_new_unit(head):
    units = CL._units_from_raw([f"• 무주택세대구성원으로서 소득 기준을 충족하는 자\n  {head} 다만 이 줄은 따로 보아야 하는 하위 항목입니다"])
    assert len(units) == 2, units


@pytest.mark.parametrize("line", ["(원)임대보증금 월임대료", "(년)구조 및 난방", "(주택형) 59A", "(주민등록표 등본)"])
def test_table_header_fragments_do_not_split(line):
    """괄호 한글은 목록 머리글자(가·나·다…)만 — 표 머리 조각 '(원)·(년)'이나 '(주택…'은 앞 단위에 이어 붙는다."""
    assert len(CL._units_from_raw([f"• 첫 줄은 열 글자가 넘는 문장입니다\n{line}"])) == 1


def _inject_after_first_evidence(nid):
    doc = sv.notice_doc(nid)
    units = list(CL.registered_units(nid))
    quotes, values = CL.evidence_of(doc)
    area = CL.eligibility_area(doc)
    i = next(i for i, (p, u) in enumerate(units) if CL._in_area(p, area) and CL._is_evidence(u, quotes, values))
    page, u = units[i]
    new = CL._units_from_raw([""] * (page - 1) + ["\n".join(["• " + u] + SUB)])
    units = units[:i] + new + units[i + 1:]
    sibs = CL.siblings_of(nid)
    known = CL.Known([x for s in sibs for x in CL.registered_units(s)], CL.common_bodies([nid, *sibs]))
    return CL.classify(units, doc, known)


@pytest.mark.parametrize("nid", ["N11", "N23", "N37"])
def test_sub_items_under_evidence_are_unclassified(nid):
    rows = _inject_after_first_evidence(nid)
    for k in KEYS:
        hit = [(u, lab) for _, u, lab in rows if k in u]
        assert hit and all(lab == CL.UNCLASSIFIED for _, lab in hit), (k, hit)
        assert all(len(u) < 80 for u, _ in hit), "앞 근거 문장에 붙으면 안 된다"


def test_units_diff_sentence_id_matches_resolution_store():
    import clause_resolution as CR
    assert UD.sentence_id("ab" * 32, 7, "• 외국인은 신청할 수 없습니다") == CR.sentence_id("ab" * 32, 7, "• 외국인은 신청할 수 없습니다")


def test_units_diff_plan_actions():
    sha = "cd" * 32
    old = [(3, sv.normalize("• 소득 기준을 충족하는 자 ㉮ 다만 해외 부동산을 더합니다"))]
    new = [(3, sv.normalize("• 소득 기준을 충족하는 자")), (3, sv.normalize("㉮ 다만 해외 부동산을 더합니다")), (4, "그대로인문장입니다")]
    changed = {sha: UD.diff_units(old + [(4, "그대로인문장입니다")], new)}
    recs = [{"sha256": sha, "page": 3, "sentence": old[0][1], "verdict": "조건 아님"},
            {"sha256": sha, "page": 3, "sentence": old[0][1], "verdict": "새 조건"},
            {"sha256": sha, "page": 4, "sentence": "그대로인문장입니다", "verdict": "조건 아님"},
            {"sha256": "ef" * 32, "page": 1, "sentence": "원문없는공고문장", "verdict": "조건 아님"}]
    acts = [r["action"] for r in UD.plan(recs, {sha: new}, changed)]
    assert acts == ["옮김 제안(조건 아님)", "다시 판정(새 조건)", "유지", "원문 없음"]
    assert len(UD.plan(recs[:1], {sha: new}, changed)[0]["pieces"]) == 2
