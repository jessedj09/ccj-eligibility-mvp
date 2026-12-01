# -*- coding: utf-8 -*-
"""test_v3_ledger.py — 자동 판정 v3 ②: 조항 장부(tools/clause_ledger.py, docs/10 §2-4).

규칙이 모르는 새 조건 문장을 공고에 끼워 넣으면 '미분류'로 잡고, 규칙 근거·형제 공고 문장·공통 제한(외국인 등)은 미분류로 남기지 않는다.
"""
import sys
from pathlib import Path

import pytest
import source_verify as sv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import clause_ledger as CL  # noqa: E402

NEW_CONDITIONS = [
    "• 신청자 본인이 입주자모집공고일 현재 서울특별시에 2년 이상 거주한 자에 한하여 신청 가능",
    "• 주택청약종합저축 가입기간이 6개월 이상인 자",
    "• 만 25세 미만인 자는 신청할 수 없습니다",
    "• 공고일 현재 사업자등록을 한 자는 신청 불가합니다",
]


def _with(nid, extra_lines, page=3):
    units = list(CL.registered_units(nid)) + CL._units_from_raw([""] * (page - 1) + ["\n".join(extra_lines)])
    known = CL.Known([u for s in CL.siblings_of(nid) for u in CL.registered_units(s)])
    return CL.classify(units, sv.notice_doc(nid), known)


@pytest.mark.parametrize("nid", ["N12", "N24", "N20"])
def test_injected_new_conditions_are_unclassified(nid):
    rows = _with(nid, NEW_CONDITIONS)
    flagged = {u for _, u, lab in rows if lab == CL.UNCLASSIFIED}
    for line in NEW_CONDITIONS:
        assert sv.normalize(line) in flagged, line


def test_common_restrictions_evidence_and_sibling_sentences_are_not_flagged():
    sibling_sentence = next(u for _, u in CL.registered_units("N11") if CL.CONDLIKE.search(u))
    rows = _with("N12", ["• 외국인은 신청할 수 없습니다",
                         "• 공고일 현재(2026.09.17.) 무주택자인 미혼 청년으로서 소득 및 자산 기준을 충족하는,",
                         sibling_sentence])
    label = {u: lab for _, u, lab in rows}
    assert label[sv.normalize("• 외국인은 신청할 수 없습니다")] == "무관:공통 제한"
    # 위치 방식(자격 영역 안은 인용이 문장 대부분을 덮어야 근거)에서는 형제 공고 문장으로 통과 — 미분류만 아니면 된다
    assert label[sv.normalize("• 공고일 현재(2026.09.17.) 무주택자인 미혼 청년으로서 소득 및 자산 기준을 충족하는,")] in ("근거", "형제 공고에도")
    assert label[sibling_sentence] in ("형제 공고에도", "근거")


def test_strong_restriction_is_not_hidden_by_unrelated_keywords():
    # '서류'가 들어 있어도 '~에 한하여 신청' 같은 강한 제한이면 미분류로 남는다
    rows = _with("N12", ["• 서울특별시에 1년 이상 거주한 자에 한하여 신청 가능하며 관련 서류를 제출하여야 합니다"])
    assert any(lab == CL.UNCLASSIFIED for _, u, lab in rows if "1년이상거주" in u)


# N24 3(2026-11-30 하위 항목 엄격): 주거약자형 추가 자격 머리말과 그 하위 항목(ⓛ고령자·②장애인)이 인용으로 덮이지 않아 미분류
# N11 1(2026-11-30 공통 제한은 계산·범위 표현이 없을 때만): '중복신청 불가 …(타지역모집공고 포함)' — '포함'이 붙어 미분류(판정자가 거름)
@pytest.mark.parametrize("nid,most", [("N12", 1), ("N11", 1), ("N24", 3), ("N23", 0)])
def test_registered_notices_have_few_unclassified(nid, most):
    """등록 공고(사람이 규칙을 만든 공고)의 미분류는 적어야 한다 — 늘어나면 분류 규칙이 망가진 것(2026-10-28 기준값)."""
    assert CL.summary(CL.ledger_for_registered(nid))[CL.UNCLASSIFIED] <= most


def test_units_cache_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(CL, "CACHE_ROOT", tmp_path)        # 캐시 폴더 = CACHE_ROOT/ledger_units_v{판}_{머리표 패턴 지문}
    first = CL.units_of_pdf(sv.pdf_path("N11"))
    assert list(tmp_path.glob("ledger_units_v*/*.json")) and CL.units_of_pdf(sv.pdf_path("N11")) == first


def test_priority_section_is_not_a_new_condition():
    """'■우선공급대상자' 절의 지역요건은 일반공급 자격이 아니다 — 같은 문장이 일반공급 절에 있으면 그대로 미분류(새 조건 후보)."""
    units = [(8, "■우선공급대상자입주자모집공고일(2026.10.28.)현재일반공급대상자의요건을모두갖추고아래지역요건을갖춘자"),
             (8, "•지역요건행복주택이위치하는과천시에거주하는자"),
             (9, "■일반공급대상자입주자모집공고일(2026.10.28.)현재무주택자로서아래의요건을모두갖춘자"),
             (9, "•지역요건행복주택이위치하는과천시에거주하는자")]
    doc = {"layers": {"청년": {"conditions": []}}, "tables": {}}
    rows = [(page, label) for page, u, label in CL.classify(units, doc, CL.Known([])) if u.startswith("•지역요건")]
    assert rows == [(8, "무관:우선공급"), (9, CL.UNCLASSIFIED)]


def test_facility_notes_and_layer_intro_are_unrelated():
    doc = {"layers": {"청년": {"conditions": []}}, "tables": {}}
    units = [(40, "•본단지의지하주차장은각동과직접연결되는주동통합형이며전세대가위치에관계없이공동으로이용하여야하며"),
             (1, "•과천지식정보타운S12블록행복주택은입주자모집공고일(2026.10.28.)현재다음중하나에해당하는사람에게공급됩니다."),
             (5, "•서울특별시에2년이상거주하는자만신청할수있습니다")]
    labels = [label for _, _, label in CL.classify(units, doc, CL.Known([]))]
    assert labels[0].startswith("무관") and labels[1].startswith("무관") and labels[2] == CL.UNCLASSIFIED


def test_visit_only_procedure_is_not_a_condition_but_other_strong_words_are():
    doc = {"layers": {"청년": {"conditions": []}}, "tables": {}}
    units = [(13, "*해당일제외현장방문신청불가교통편지하철(의정부경전철)어룡역1번출구약50M"),
             (13, "*현장방문신청불가하며서울특별시거주자만신청가능")]
    labels = [label for _, _, label in CL.classify(units, doc, CL.Known([]))]
    assert labels[0].startswith("무관") and labels[1] == CL.UNCLASSIFIED


def test_child_words_and_house_lists_are_not_conditions():
    """G1(2026-11-01): '출생한자녀'의 '한자'는 조건 표현이 아니고, 공급 주택 목록 표 머리글은 안내 — 진짜 제한은 그대로 미분류."""
    doc = {"layers": {"청년": {"conditions": []}}, "tables": {}}
    units = [(10, "•2년이내출생한자녀또는태아가있는신생아가구"),
             (58, "58주택목록:시세의70%공급주택현황:128호월평균소득130%(맞벌이200%)이내인자"),
             (3, "•(신청접수)청약신청은1개주택단지만신청하며동및호는전산추첨"),
             (5, "•서울특별시에1년이상거주한자만신청할수있습니다")]
    rows = {page: label for page, _, label in CL.classify(units, doc, CL.Known([]))}
    assert 10 not in rows and rows[58].startswith("무관") and rows[3].startswith("무관") and rows[5] == CL.UNCLASSIFIED


def test_sale_notes_are_unrelated_but_eligibility_words_are_not_hidden():
    """2026-11-03: 분양 공고 뒤쪽의 가전·학교 배정·등기·입주 후 의무 안내는 무관. '학교'·'등기' 같은 짧은 말은 쓰지 않으므로
    대학교 재학 같은 자격 문장과 강한 제한은 그대로 미분류."""
    doc = {"layers": {"신혼부부": {"conditions": []}}, "tables": {}}
    units = [(14, "-레인지후드는자동모드설정시주변온도를감지하여자동운전됨."),
             (14, "-초등학교통학구역은매해인근학교배치여력을고려하여결정된사항을확정하므로교육지원청에확인하여야함"),
             (7, "•(거주의무미준수시주택우선매입)거주의무대상자가거주하지않는경우우리공사에매입신청하여야하며"),
             (8, "서),본인및대리인의신분증을추가로구비하여야합니다."),
             (5, "•대학교에재학중인자로서부모의주택을소유하지않은자"),
             (6, "•근린생활시설(상가)의대지는별도로구분되지않으며서울특별시거주자만신청가능")]
    rows = {u[:6]: label for _, u, label in CL.classify(units, doc, CL.Known([]))}
    assert all(rows[k].startswith("무관") for k in ("-레인지후드", "-초등학교통", "•(거주의무", "서),본인및"))
    assert rows["•대학교에재"] == CL.UNCLASSIFIED and rows["•근린생활시"] == CL.UNCLASSIFIED


def test_page_number_line_does_not_open_a_unit():
    units = CL._units_from_raw(["• 신청자격은 아래와 같습니다 첫째 줄입니다", "- 7 -\n 양권등을 매수한 자는 제외한다)\n• 다음 항목입니다 열 글자 넘게"])
    assert [u for _, u in units] == ["•신청자격은아래와같습니다첫째줄입니다", "양권등을매수한자는제외한다)", "•다음항목입니다열글자넘게"]


def test_sale_selection_common_and_table_refs_are_not_new_conditions():
    """2026-11-10 보류 줄이기 3차(분양 8건): 지역 거주자 우선·공통 청약 제한·절차·소유 예외는 무관, 규칙에 있는 기준표·생애최초 가족
    요건을 다시 적은 문장은 근거. 규칙에 그 조건이 없거나 새 제한이면 그대로 미분류."""
    fam = {"id": "X-family", "field": "marital_status/children_birth_dates", "check": True}
    doc = {"layers": {"생애최초": {"conditions": [fam, {"id": "X-assets", "field": "total_assets", "check": True}]}}, "tables": {}}
    units = [(2, "■금회공급되는주택은「주택공급에관한규칙」제4조에의거양주시1년이상(2025.8.27이전)거주하는신청자가양주시1년미만"
                 "거주자보다우선하며,…거주자로신청하신분은입주자선정대상에서제외될수있습니다."),
             (26, "※사전청약시사용한입주자저축으로다른분양주택의당첨자로선정된경우에는해당주택에신청이불가하며"),
             (46, "■대행접수시구비서류(신청서류중1건이라도미비시에는신청불가)●아래표의구비서류외에"),
             (14, "•주택공급신청자가속한세대가20m2이하의주택(분양권등포함)을1호또는1세대만소유하고있는경우(노부모부양특별공급의경우는적용제외)"),
             (11, '4해당세대의총자산합계액이"<표3>총자산보유기준"이하인자'),
             (22, "•본아파트는공공분양주택으로1인가구의경우생애최초특별공급청약신청이불가합니다."),
             (12, '5해당세대의월평균소득이"<표5>소득기준"이하인자'),
             (30, "•서울특별시에2년이상거주한자만신청할수있습니다")]
    rows = {p: label for p, _, label in CL.classify(units, doc, CL.Known([]))}
    assert all(rows[p].startswith("무관") for p in (2, 26, 46, 14))
    assert rows[11].startswith("근거") and rows[22].startswith("근거")
    assert rows[12] == CL.UNCLASSIFIED and rows[30] == CL.UNCLASSIFIED      # 소득 조건이 없는 규칙 / 새 거주 제한


# 2026-11-15 (가)(나) — 피드백 검토 세션이 패턴을 보지 않고 쓴 독립 새 조건 30개 중 일부(이 묶음은 고칠 때 봤으므로 이제 '본 문장' —
# 합격 판정에는 새 묶음을 쓴다, docs/09 §23). 예전 장부는 아예 고르지 않거나(CONDLIKE 밖) 근거·무관으로 보냈다.
SOFT_NEW_CONDITIONS = [
    "※ 주민등록표등본상 세대주와의 관계가 '동거인'으로 등재된 분은 신청 대상에서 빠집니다.",          # 서류로 새던 것
    "※ 혼인신고일 이후 배우자와 동일 세대를 구성하고 있어야 합니다.",                                  # CONDLIKE 밖
    "- 부모와 세대를 분리한 경우라도 부모의 주택 소유 여부를 함께 확인합니다.",                        # 주택 범위 넓힘
    "• 직계존속을 부양하는 경우 그 직계존속도 무주택자여야 합니다.",                                    # 근거로 숨던 것
    "- 기존 임대주택 계약자로서 아직 퇴거하지 않은 분은 이번 공고에 신청하실 수 없습니다.",            # 계약·임대로 새던 것
    "• 분양권 또는 입주권을 보유한 경우 주택을 소유한 것으로 봅니다.",
    "※ 대학원생은 이번 모집의 대학생 계층에 포함되지 않습니다.",
    "- 한부모가족 증명서를 발급받은 분에 한하여 한부모가족으로 인정합니다.",                            # 서류로 새던 것
    "- 주택청약종합저축 납입 인정 횟수가 24회 미만인 분은 1순위에서 제외됩니다.",                      # 선정·순위로 새던 것
    "※ 미성년 자녀가 다른 세대에 등재되어 있는 경우 그 자녀는 가구원수에 넣지 않습니다.",
]


@pytest.mark.parametrize("nid", ["N12", "N30", "N49"])
def test_soft_new_conditions_are_unclassified(nid):
    rows = _with(nid, SOFT_NEW_CONDITIONS)
    label = {u: lab for _, u, lab in rows}
    for line in SOFT_NEW_CONDITIONS:
        assert label.get(sv.normalize(line)) == CL.UNCLASSIFIED, (line, label.get(sv.normalize(line)))


def test_evidence_needs_no_extra_restriction():
    """(나) 짧은 인용·값이 문장 안에 있어도, 그것을 지운 나머지에 새 제한 표현이 있으면 근거가 아니다. 나머지가 비교 표현뿐이면 근거."""
    quotes, values = ["무주택세대구성원"], ["무주택자"]
    assert CL._is_evidence("•입주자모집공고일현재무주택세대구성원", quotes, values)
    assert CL._is_evidence('4해당세대의총자산합계액이"<표3>총자산보유기준"이하인자', ['해당세대의총자산합계액이"<표3>총자산보유기준"'], [])
    assert not CL._is_evidence("•직계존속을부양하는경우그직계존속도무주택자여야합니다.", quotes, values)
    assert not CL._is_evidence("•무주택세대구성원으로서해당시에2년이상거주한자에한하여신청가능", quotes, values)


def test_procedural_and_boilerplate_are_not_new_conditions():
    """넓힌 표현이 절차·상투 문구를 미분류로 만들지 않는다(서류 미제출 제외·이의 제기 불가·대행접수·분양 공통 안내)."""
    rows = _with("N12", ["• 기한 내 서류를 미제출 시 입주자 선정에서 제외됩니다.",
                         "- 현장 여건 미확인으로 발생하는 사항에 대하여는 추후 이의를 제기할 수 없음",
                         "• 신청접수 시 신청자격을 확인(검증)하지 않고 신청자의 입력(기재)사항만으로 당첨자를 결정하므로 유의하시기 바랍니다."])
    assert all(lab != CL.UNCLASSIFIED for _, u, lab in rows if "미제출" in u or "이의를제기" in u or "검증)하지않고" in u)


def test_asset_exclusion_is_only_a_name_for_definition_rows():
    """'무관:자산 산정 제외'는 '무관:정의'로 가던 문장의 이름표일 뿐 — 미분류 문장을 무관으로 돌리지 않는다(2026-11-30).
    첫 문장은 '포함한다'(정의)라 이름만 바뀌고, 같은 낱말이 든 제한 문장(가상)은 그대로 미분류."""
    doc = {"layers": {"일반": {"conditions": []}}}
    named = sv.normalize("-종중소유토지(건축물을포함한다)또는문화재건립된토지등해당부동산의사용,처분이금지되거나현저히제한받는경우."
                         "이경우입주(예정)자가구체적인사실관계를입증하여야함")
    limit = sv.normalize("• 농지대장에 등재된 농지를 소유한 자는 신청할 수 없습니다.")
    labels = {u: lab for _, u, lab in CL.classify([(7, named), (8, limit)], doc, CL.Known([]))}
    assert labels[named] == "무관:자산 산정 제외"
    assert labels[limit] == CL.UNCLASSIFIED
