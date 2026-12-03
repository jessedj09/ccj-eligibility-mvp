# -*- coding: utf-8 -*-
"""test_program_phrases.py — 사업별 표준 문구 사전(2026-12-03 사용자 결정 '방향 반영 + 사업별 사전' ②).

- 항목은 같은 사업 등록 공고 2건 이상(묶음 K 시험 공고 N10 제외)에서 나오고, 처리 표시(rule·help·none·widen)가 있다. 좁힘은 없다.
- 맞춤은 전국 공통 문구 사전과 같은 규칙(숫자+단위·부정어·한정어). ENABLED(묶음 K 전 False)일 때만 판정자 목록에 쓴다:
  rule·help·none → 세지 않음, widen → 넓힘(Draft.widening).
"""
import dataclasses
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build_program_phrases as B  # noqa: E402
import clause_resolution as CR  # noqa: E402
import common_phrases as CP  # noqa: E402
import program_phrases as PP  # noqa: E402
import source_verify as sv  # noqa: E402
from test_r3_resolution import SHA  # noqa: E402

PROGRAMS = ("lh.happy_housing", "lh.public_sale")


def test_dictionary_shape_and_sources():
    doc = json.loads(PP.PATH.read_text(encoding="utf-8"))
    assert "N10" in doc["exclude"] and set(PROGRAMS) <= set(doc["programs"])
    labels = B.load_labels()["labels"]
    for t in PROGRAMS:
        es = doc["programs"][t]
        assert es and all(e["handling"] in ("rule", "help", "none", "widen") for e in es)
        assert all(len(e["notices"]) >= 2 and "N10" not in e["notices"] for e in es)
        assert not [e for e in es if labels.get(e["fp"], {}).get("handling") == "narrow"]       # 좁힘은 사전 밖(판정 틀 후보)
        for e in es[:40]:
            nid, page = e["source"].split(" p.")
            assert CP.key(e["text"]) in CP.generalize(CP.norm(sv.pdf_pages(nid)[int(page) - 1])), e["fp"]
    assert any(e["handling"] == "widen" for t in PROGRAMS for e in doc["programs"][t])


def test_match_is_per_program_and_strict():
    widen = next(e for e in PP.entries("lh.public_sale") if e["handling"] == "widen" and "장기복무" in e["key"])
    assert PP.match("lh.public_sale", widen["text"])["handling"] == "widen"
    assert PP.match("lh.national_rental", widen["text"]) is None                 # 다른 사업에는 쓰지 않음
    assert PP.match("lh.public_sale", widen["text"].replace("10년", "5년")) is None   # 숫자가 바뀌면 판정자에게


def _draft(template, sentences):
    import draft
    d = draft.Draft("ok", "", template=template)
    return dataclasses.replace(d, unclassified=list(sentences))


def test_enabled_program_dictionary_routes_sentences(monkeypatch):
    widen = next(e for e in PP.entries("lh.public_sale") if e["handling"] == "widen")
    out = next(e for e in PP.entries("lh.public_sale") if e["handling"] in ("help", "rule"))
    other = (9, "이 공고에서만 새로 정한 조건으로 신청자는 공고일 현재 5년 이상 해당 시에 거주하여야 합니다")
    d = _draft("lh.public_sale", [(4, widen["text"]), (5, out["text"]), other])
    assert CR.apply(d, SHA, []).unclassified == d.unclassified                     # 꺼짐 — 그대로
    monkeypatch.setattr(PP, "ENABLED", True)
    d2 = CR.apply(d, SHA, [])
    assert d2.unclassified == [other] and d2.widening == [(4, widen["text"])]
    assert [(r.page, r.via) for r in d2.resolved] == [(5, "program")] and "표준 문구" in d2.resolved[0].label
