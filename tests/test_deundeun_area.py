# -*- coding: utf-8 -*-
"""test_deundeun_area.py — 든든전세 수도권 밖 공고는 자동 판정하지 않는다(2026-12-10 사용자 결정, tools/sheet_extract.capital_area_block).

lh.deundeun 판정 틀의 거주 조건은 수도권 고정이다. 원문에서 수도권 권역이라고 확인될 때만 판정하고, 다른 권역(전국 8권역 목록·권역
구분 없이·권역 제한 완화)이거나 확인하지 못하면 막는다. 아래 문구는 2026 수집 공고 원문 표기(쪽 텍스트는 공백이 지워진 형태)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import sheet_extract as X  # noqa: E402

DD = "lh.deundeun"
EIGHT = "*모집권역구분:❶서울·인천·경기❷대전·세종·충남❸충북❹광주·전남·제주❺전북❻대구·경북❼부산·울산·경남❽강원"

CAPITAL = [
    "본인모집권역외에신청하는경우무효처리합니다.(수도권거주자만신청가능)*모집권역:서울·인천·경기•(모집단위)",
    "*모집권역구분:서울·인천·경기(수도권거주자만신청가능)☞거주지모집권역이외지역에신청하는경우무효처리",
    "주민등록표등본상수도권(서울·경기·인천)에거주하는자에한하여신청가능합니다.수도권외거주자가신청하는경우무효처리합니다.",
    "★금회공급하는주택은모집권역[서울·경기·인천]에거주하는자만신청가능★",
    # 괄호 뒤 예시의 지역 이름(대전)은 권역이 아니다
    "수도권(서울·경기·인천)에거주하는자에한하여신청가능합니다.*모집권역구분:서울·경기·인천(예시)서울/경기/인천거주→경기신청(O)/대전거주→경기신청(X)",
]

OTHER = [
    "본인모집권역외에신청하는경우무효처리합니다." + EIGHT,                                   # 충북·대구경북·경남 등
    "현재무주택세대구성원으로모집권역구분없이신청가능■입주자선정기준",                            # 제주
    "금회공고는거주지역모집권역제한을완화(모집권역구분없이신청가능)하여모집합니다.",                 # 경남(완화)
    "모집권역제한완화",
    "*모집권역:충북•(모집단위)",
    "충북거주자만신청가능",
    # 수도권 표기가 있어도 다른 권역 표기가 함께 있으면 막는다(안전 쪽)
    "(수도권거주자만신청가능)" + EIGHT,
]


@pytest.mark.parametrize("text", CAPITAL)
def test_capital_area_notice_is_judged(text):
    assert X.capital_area_block(DD, ["표지", text]) is None


@pytest.mark.parametrize("text", OTHER)
def test_other_area_notice_is_blocked(text):
    why = X.capital_area_block(DD, ["표지", text])
    assert why and "수도권 밖" in why and "p.2" in why


def test_unconfirmed_area_is_blocked():
    """수도권이라는 표기를 찾지 못하면 막는다 — 8권역 목록의 '❶서울·인천·경기'만으로는 수도권 공고가 아니다."""
    assert "확인하지 못해" in X.capital_area_block(DD, ["표지", "모집권역에한하여신청가능합니다."])
    assert X.capital_area_block(DD, ["*모집권역구분:❶서울·인천·경기"]) is not None
    assert X.capital_area_block(DD, ["※모집권역:매입임대사업이시행되는행정구역"]) is not None


def test_other_templates_are_untouched():
    for t in ("lh.youth_rental", "lh.national_rental", "lh.share_sale", "lh.select_rental", None):
        assert X.capital_area_block(t, ["표지", EIGHT]) is None


def test_gate_blocks_before_building_rules():
    """gate가 규칙을 만들기 전에 막는다(초안 BLOCKED, 이유는 화면 카드의 '막힌 이유')."""
    ext = {"template": DD, "announcement_date": X.Field(X.FILLED, "2026-12-01"), "fields": {}}
    g = X.gate(ext, None, ["든든전세주택입주자모집공고", EIGHT])
    assert g["blocked"] and "수도권 밖" in g["blocked"] and g["doc"] is None


@pytest.mark.parametrize("pdf", sorted((ROOT / "sample_lh").glob("*든든전세*.pdf")), ids=lambda p: p.stem[:12])
def test_registered_capital_notices_still_pass(pdf):
    """등록 든든전세(N16·N17 — 서울지역본부, 수도권 권역)는 그대로 판정한다."""
    import source_verify as sv
    assert X.capital_area_block(DD, sv.extract_pages(pdf)) is None


def test_old_deundeun_analysis_is_not_bridged(monkeypatch):
    """직전 판 잇기(analysis.STALE_OK)가 든든전세 예전 'ok' 분석(수도권 밖 공고를 수도권 틀로 판정한 것)을 다시 쓰지 않는다 —
    흥신소(analyzed → _draft_for)와 재판소 재업로드(/evaluate) 모두 api._stale_analysis를 지난다(검토 세션 지적, 사용자 결정 12-10)."""
    from datetime import datetime, timezone
    import analysis
    made = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)              # NO_STALE_BEFORE 이후
    assert analysis.stale_usable(made, "lh.national_rental")
    assert not analysis.stale_usable(made, DD)
    assert not analysis.stale_usable(made, None)                          # 판정 틀을 모르면 잇지 않음(안전 쪽)
    import api.main as api
    seen = []
    monkeypatch.setattr(analysis, "stale_usable", lambda at, template=None: seen.append(template) or False)
    monkeypatch.setattr(api, "get_store", lambda: type("S", (), {
        "latest_analysis_any": lambda self, sha: ({"template": DD}, "v3-old", made)})())
    api._stale.clear()
    assert api._stale_analysis("sha-dd") is None and seen == [DD]           # 판정 틀이 함께 넘어간다
    api._stale.clear()
