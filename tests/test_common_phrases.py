# -*- coding: utf-8 -*-
"""test_common_phrases.py — 전국 공통 문구 사전(2026-12-02 사용자 승인 초안 B-4).

- 사전 문구는 출처(등록 공고·쪽) 원문에 있고, 조건일 수 있는 꼴(금액·비율 기준값, 신청 제한, 특별공급·소득)이 없다.
- 숫자·부정어까지 거의 같을 때만 맞는다(변형된 줄은 판정자에게). 여러 문구로 이루어진 줄도 문구가 글자 그대로면 맞는다.
- ENABLED(묶음 J 전 False)일 때만 판정자 목록에서 뺀다 — 미분류 문장은 '조건 아님(전국 공통)'으로, 전체 훑기 추가 발견은 세지 않음.
  사람·정식 등록의 '새 조건'이 늘 먼저.
"""
import dataclasses
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import check_common_phrases as T  # noqa: E402
import clause_resolution as CR  # noqa: E402
import common_phrases as CP  # noqa: E402
import pytest  # noqa: E402
from test_r3_dual import BOTH, DualStore, _apply, _vote, base, d, pages  # noqa: E402,F401
from test_r3_resolution import IN_AREA, OUTSIDE, SHA  # noqa: E402

A, B = sorted(BOTH)


def test_dictionary_is_sourced_and_has_no_condition_shapes():
    assert T.problems() == []
    es = CP.entries()
    assert len(es) >= 100 and {e["field"] for e in es} == {"home_ownership", "household_size", "car_value", "total_assets"}
    assert all(e["notices"] >= 2 for e in es)


def test_lead_is_the_ledger_lead():
    import clause_ledger as CL
    marks = "•■①⑳*※○□▶◆◇·ㆍ-–▪●◦▸◻▫‐∙‧Ÿ➜➔❶❿❚◯▷☞✔☑◎▌"
    for m in marks:
        assert CP.LEAD.sub("", m + m + "가나") == CL.Known.LEAD.sub("", m + m + "가나") == "가나", repr(m)
    assert CP.LEAD.sub("", "가.나") == CL.Known.LEAD.sub("", "가.나")


def test_match_needs_numbers_and_negations_equal():
    e = next(e for e in CP.entries() if "실종선고절차가진행중인사람" == e["key"])
    assert CP.match("• 실종선고 절차가 진행 중인 사람") == e
    car = next(e for e in CP.entries() if "상이등급1급부터7급까지" in e["key"])
    assert CP.match(car["text"]) is not None
    assert CP.match(car["text"].replace("7급", "5급")) is None                 # 숫자가 다르면 판정자에게
    lowpol = next(e for e in CP.entries() if "저공해자동차의경우자동차가액에서정부와지방자치단체의보조금을제외한금액으로함" in e["key"])
    assert CP.match(lowpol["text"].replace("제외한금액으로함", "포함한금액으로함")) is None   # 부정어(제외)가 빠지면 판정자에게
    assert CP.match("짧은문장") is None
    # 여러 문구로 이루어진 줄(판정자가 목록 경계까지 옮겨 적은 줄) — 목록 번호만 남으면 맞음, 다른 글이 붙으면 판정자에게
    e1 = next(e for e in CP.entries() if e["key"] == "실종선고절차가진행중인사람")
    e2 = next(e for e in CP.entries() if e["key"].startswith("7.공급신청자와생계및주거를달리한다고"))
    two = "5." + e1["text"] + e2["text"]
    assert CP.match(two) is not None
    assert CP.match(two + "다만이공고에서는신청할수없습니다") is None


def test_disabled_dictionary_changes_nothing(d):
    common = (5, next(e for e in CP.entries() if e["field"] == "car_value")["text"])
    d2 = dataclasses.replace(d, unclassified=[IN_AREA, common])
    assert not CP.ENABLED
    assert CR.apply(d2, SHA, []).unclassified == [IN_AREA, common]


def test_enabled_dictionary_removes_common_sentences_but_people_win(d, monkeypatch):
    monkeypatch.setattr(CP, "ENABLED", True)
    common = (5, next(e for e in CP.entries() if e["field"] == "car_value")["text"])
    d2 = dataclasses.replace(d, unclassified=[IN_AREA, common])
    got = CR.apply(d2, SHA, [])
    assert got.unclassified == [IN_AREA]
    assert [(r.page, r.status, r.via) for r in got.resolved] == [(5, CR.ACTIVE, "common")] and "전국 공통" in got.resolved[0].label
    # 사람(운영자)의 '새 조건'이 먼저
    s = DualStore()
    CR.record(s, d2, SHA, *common, CR.NEW_CONDITION, "operator", "운영자1")
    assert common in CR.apply(d2, SHA, s.resolutions_for(SHA, d2.template)).unclassified


def test_enabled_dictionary_drops_full_scan_findings_that_are_common(d, monkeypatch):
    monkeypatch.setattr(CR, "FULL_SCAN", True)
    car = next(e for e in CP.entries() if "상이등급1급부터7급까지" in e["key"])["text"]
    pg = [""] * 20
    pg[2] = "■자산기준•" + car + "•다만과거5년이내공공임대주택에서퇴거한사실이있는자는신청할수없습니다.■선정방법"
    s = DualStore()
    for j in (A, B):
        for sent in (IN_AREA, OUTSIDE):
            _vote(s, d, sent, CR.NOT_CONDITION, j)
        CR.record_finding(s, d, SHA, pg, 3, car, j)
        s.mark_judged(SHA, j)
    assert [p for p, _ in _apply(s, d).unclassified] == [3]                 # 사전 꺼짐 — 둘 다 찾은 줄은 보류
    monkeypatch.setattr(CP, "ENABLED", True)
    assert _apply(s, d).unclassified == []                                  # 사전과 같은 줄 — 세지 않음


def test_units_and_qualifiers_keep_variants_for_judges():
    """피드백 세션 12-03 지적: 숫자는 단위까지('3개월'→'3년'), 한정어('…사람만 해당')가 붙으면 사전 문구가 아니다."""
    base = "상속으로 인하여 주택의 공유지분을 취득한 사실이 판명되어 사업주체로부터 부적격자로 통보받은 날부터 3개월 이내에 그 지분을 처분한 경우"
    assert CP.match(base) is not None
    assert CP.match(base.replace("3개월", "3년")) is None
    one = "7. 공급신청자와 생계 및 주거를 달리한다고 시장·군수·구청장이 확인한 사람"
    assert CP.match(one) is not None
    assert CP.match(one + "만 해당") is None and CP.match(one + "은 제외") is None


def test_widened_finding_uses_what_the_judges_reported(d, monkeypatch):
    """줄 경계까지 넓힌 구간에 사전에 없는 이웃 문장이 붙어도, 판정자들이 옮겨 적은 원래 줄이 모두 사전 문구면 세지 않는다."""
    monkeypatch.setattr(CR, "FULL_SCAN", True)
    monkeypatch.setattr(CP, "ENABLED", True)
    common, other = "실종선고절차가진행중인사람", "1년이상해당주택에거주했을것"
    pg = [""] * 20
    pg[2] = "■주택소유•" + other + common + "■선정방법"
    assert CP.match(other + common) is None                                 # 넓힌 구간만으로는 사전 문구가 아님

    def run(b_says):
        s = DualStore()
        for j, said in ((A, common), (B, b_says)):
            for sent in (IN_AREA, OUTSIDE):
                _vote(s, d, sent, CR.NOT_CONDITION, j)
            CR.record_finding(s, d, SHA, pg, 3, said, j, "공통 규정")
            s.mark_judged(SHA, j)
        assert all(CR.reported_of(r) for r in s.rows if r.verdict == CR.NEW_CONDITION and r.page == 3)
        return _apply(s, d)
    assert run(common).unclassified == []                                   # 둘 다 사전 문구 그대로 옮김 — 뺀다
    assert [p for p, _ in run(other).unclassified] == [3]                   # 한 명은 이웃 문장(사전에 없음)을 봤다 — 남긴다


def test_generalized_notation_and_reported_line_within_entry():
    """12-03 K 후속(등록 공고 N49·N50 차이에서 고른 일반화): 쪽 번호 참조·낱말 사이 구분 기호·'(주택건설)지역(○○시)'만 일반화하고
    숫자 값은 그대로. 넓힌 구간에 이웃 글이 붙어도 판정자가 옮겨 적은 줄이 글자 그대로의 사전 문구 안이면 맞음."""
    assert CP.key("해당 주택건설지역(양주시) 15페이지 실종.가출") == CP.key("해당 주택건설지역(안산시) 실종·가출")
    assert CP.key("해당 주택건설지역(양주시) 1년") != CP.key("해당 주택건설지역(양주시) 2년")
    e = next(e for e in CP.entries() if e["key"] == "실종선고절차가진행중인사람")
    line = "생애최초특별공급무주택세대구성원산정표" + e["text"]
    assert CP.match(line) is None
    assert CP.within(line, "실종선고 절차가 진행 중인 사람") == e             # 판정자는 사전 문구 부분을 적었다
    assert CP.within(line, "실종선고 절차가 진행 중인") is None               # 너무 짧은 조각(12자 미만)은 받지 않음
    assert CP.within(line, "생애최초 특별공급 무주택세대구성원 산정표 실종선고") is None   # 이웃 글까지 적었다 — 판정자에게
