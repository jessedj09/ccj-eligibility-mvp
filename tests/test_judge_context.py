# -*- coding: utf-8 -*-
"""test_judge_context.py — 판정 대기열 쪽 문맥(src/judge_context.py, 2026-11-30 사용자 결정 (2)): 표시만 바꾸고 판정·저장·문장 id는 그대로."""
import re
from pathlib import Path

import clause_resolution as CR
import judge_context as JC
import rule_data
import source_verify as sv

ROOT = Path(__file__).resolve().parent.parent

P1 = ("3.임대조건단지명주택형임대조건" + "가" * 300 + "4.신청자격입주자모집공고일(2026.06.10.)현재주택건설지역에거주하는무주택세대구성원으로서"
      "아래의기준을충족하는사람■성년자미성년자는공급신청할수없습니다.")
P2 = "단,행방불명의경우신고접수증으로증빙해야하며부양해야하는형제자매는동일한세대별주민등록표상에등재되어있어야함" + "나" * 400
P3 = "II.신청자격" + "다" * 500 + "5.선정기준동일순위경쟁시추첨으로입주자를선정합니다."


def test_heading_is_nearest_numbered_head_and_skips_dates_and_amounts():
    c = JC.page_context([P1], 1, "아래의 기준을 충족하는 사람")
    assert c.found and c.heading.startswith("4.신청자격") and c.heading_page == 1
    assert "2026.06.10" not in c.heading and c.prev_page_tail is None        # 날짜의 '10.'은 머리가 아님, 1쪽이라 앞 쪽 없음
    c = JC.page_context([P3], 1, "동일순위 경쟁 시 추첨으로 입주자를 선정합니다")
    assert c.heading.startswith("II.신청자격") and " › 5.선정기준" in c.heading        # 장 › 번호 순서


def test_sentence_at_page_head_or_heading_on_previous_page_brings_previous_page():
    c = JC.page_context([P1, P2], 2, "단, 행방불명의 경우 신고접수증으로 증빙해야 하며")
    assert c.found and c.heading.startswith("4.신청자격") and c.heading_page == 1
    assert "■성년자" in c.heading and "(p.1)" in c.heading                    # 앞 쪽 머리는 쪽 표시
    assert c.prev_page_tail == P1[-JC.PREV_TAIL:]
    assert "[p.1 끝]" in JC.render_context(c) and "절 제목(추정): 4.신청자격" in JC.render_context(c)


def test_missing_pdf_or_unfound_sentence_says_so_without_failing():
    assert JC.page_context(None, 3, "아무 문장").note.startswith("보관된 PDF가 없습니다")
    assert "범위" in JC.page_context([P1], 5, "아무 문장").note
    c = JC.page_context([P1, P2], 2, "어디에도 없는 문장입니다")
    assert not c.found and c.page_text == P2 and c.prev_page_tail          # 못 찾으면 쪽 전체 + 앞 쪽 끝(안전한 쪽)


def test_real_notice_sentence_context():
    pages = sv.extract_pages(sv.pdf_path("N12"))
    sentence = pages[2][300:360]
    c = JC.page_context(pages, 3, sentence)
    assert c.found and c.page_text == pages[2]


def test_basis_shows_how_the_template_counts():
    b = JC.basis(sv.notice_doc("N3"), rule_data.load_notice("N3"))
    assert set(b["layers"]) >= {"대학생", "청년"}
    assert any(c["id"] == "N3-R7/R7b" for c in b["layers"]["청년"])
    assert b["scope"]["대학생"]["소득·자산"].startswith("소득은 본인+부모")
    assert b["scope"]["청년"]["주택"] == "본인 무주택" and b["scope"]["신혼부부"]["주택"] == "세대 전원 무주택"
    n1 = JC.basis(sv.notice_doc("N1"), rule_data.load_notice("N1"))
    dates = {x for c in n1["layers"]["신혼부부"] for x in c.get("dates", [])}
    assert "2019-07-29" in dates                                                # 혼인 컷오프 원문 리터럴(N1 p.5)
    assert len(b["common_exceptions"]["무주택으로 보는 경우"]) == 7 and len(b["common_exceptions"]["총자산에서 빼는 부동산"]) == 5
    text = JC.render_basis(b)
    assert "공고일 기준 만 나이" in text and "확인하지 않은 것" in text and "[청년]" in text


def test_not_checked_matches_result_screen():
    tsx = (ROOT / "web" / "src" / "components" / "ResultView.tsx").read_text(encoding="utf-8")
    block = tsx.split("const NOT_CHECKED = [", 1)[1].split("];", 1)[0]
    assert tuple(re.findall(r'"([^"]+)"', block)) == JC.NOT_CHECKED


def test_display_only_ids_and_resolution_rules_unchanged():
    # 문맥은 문장 id·판정 상태를 바꾸지 않는다 — 같은 입력이면 같은 id
    assert CR.sentence_id("a" * 64, 3, "가 나") == CR.sentence_id("a" * 64, 3, "가나")
    assert not hasattr(CR, "judge_context")
