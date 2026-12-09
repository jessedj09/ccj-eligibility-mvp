# -*- coding: utf-8 -*-
"""test_form_exceptions.py — 전국 공통 예외를 입력 안내에(2026-11-16 사용자 결정 (i), 피드백 세션 전달).

조항 장부가 '무관'으로 두는 주택 소유 예외(OWNERSHIP_EXCEPTION)·자산 산정 제외 문장은 입력할 때 알려 준다 — 둘이 어긋나면
장부는 무관으로 넘기는데 사용자는 모르는 예외가 생긴다(틀린 '지원 불가'). 이 시험이 짝을 확인한다.
"""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import clause_ledger as CL  # noqa: E402
import form_spec as F  # noqa: E402
import source_verify as sv  # noqa: E402


def _alternatives(pattern: re.Pattern):
    body = pattern.pattern.strip("()")
    return [a for a in body.split("|") if a]


def test_every_ledger_ownership_exception_is_in_the_input_help():
    keys = [k for k, _ in F.OWNERSHIP_EXCEPTIONS]
    missing = [a for a in _alternatives(CL.OWNERSHIP_EXCEPTION)
               if not any(k in a or a in k for k in keys) and a not in ("주택으로보지아니", "소유하지아니한것으로인정",
                                                                   "소유하지않은것으로인정", "20㎡이하의주택",
                                                                   "생애최초로취득한경우로한정")]
    assert missing == [], f"장부 예외가 입력 안내에 없음: {missing}"
    for k, _ in F.OWNERSHIP_EXCEPTIONS:          # 안내 목록의 열쇠는 장부 패턴이 실제로 잡는 표현
        assert CL.OWNERSHIP_EXCEPTION.search(k), k


def test_asset_exclusions_match_the_notice_text_the_ledger_treats_as_definition():
    """자산 산정 제외 문장(등록 공고 N30 p.7)은 장부에서 정의(무관)로 가고, 그 항목마다 입력 안내가 있다."""
    page = sv.pdf_pages("N30")[6]
    for key, _ in F.ASSET_EXCLUSIONS:
        assert key in sv.normalize(page), key
    assert CL.DEFINITION.search("건축물가액이나토지가액을산출하는경우다음항목에해당하는부동산은제외함")


def test_help_is_shown_on_every_home_and_asset_question():
    """예외·제외 목록은 입력란 아래 짧은 help가 아니라 '자세히'(detail)에 있다(2026-12-10 베타 UX A단계 — help는 한 줄)."""
    forms = [F.fields_for({"home_ownership", "total_assets"}), F.master_form()["fields"], F.basic_form()["fields"]]
    seen = 0
    for fields in forms:
        by = {f["name"]: f for f in fields}
        for name in ("home_ownership", "master.home_household"):
            if name in by:
                seen += 1
                assert by[name]["help"] == F.OWNERSHIP_HELP and "자세히" in F.OWNERSHIP_HELP
                detail = " ".join(by[name]["detail"])
                assert all(t in detail for _, t in F.OWNERSHIP_EXCEPTIONS) and "부속토지는 총자산에는 넣습니다" in detail
        for name in ("total_assets", "master.assets_household"):
            if name in by:
                seen += 1
                assert by[name]["help"] == F.ASSETS_HELP and "자세히" in F.ASSETS_HELP
                detail = " ".join(by[name]["detail"])
                assert all(t in detail for _, t in F.ASSET_EXCLUSIONS) and "종중" in detail and "부속토지는 넣습니다" in detail
    assert seen == 6


def test_help_is_one_short_line():
    """입력란 아래 help는 한 줄(40자 안팎) — 길면 사용자가 다 읽지 못한다(베타 피드백 '총자산 설명이 너무 구구절절'). 긴 설명은 detail로.
    추가 확인 사실(fact.*)의 help는 extra_facts(분석 판) 소관이라 여기서 보지 않는다."""
    import notices_data
    inputs = set()
    for n in notices_data.ALL_NOTICES.values():
        for ls in n.layers.values():
            inputs |= set(ls.inputs)
    forms = [F.fields_for(inputs), F.master_form()["fields"], F.basic_form()["fields"]]
    long = {(f["name"], f["help"]) for fields in forms for f in fields
            if f.get("help") and not f["name"].startswith(F.FACT_PREFIX) and len(f["help"]) > 50}
    assert not long, long


def test_named_asset_exclusion_category_matches_when_the_ledger_has_it():
    """파싱 세션이 장부에 이름 붙은 범주(clause_ledger.ASSET_EXCLUSION, '무관:자산 산정 제외')를 두면 항목마다 짝이 맞아야 한다."""
    pattern = getattr(CL, "ASSET_EXCLUSION", None)
    if pattern is None:
        pytest.skip("장부에 ASSET_EXCLUSION 범주가 아직 없음(파싱 세션 병합 전)")
    for key, _ in F.ASSET_EXCLUSIONS:
        assert pattern.search(key) or any(key in a for a in _alternatives(pattern)), key
