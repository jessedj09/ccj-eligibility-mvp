# -*- coding: utf-8 -*-
"""check_common_phrases.py — 전국 공통 문구 사전(rules/reference/common_phrases.json) 점검.

    python tools/check_common_phrases.py            # 출처 확인 + 금지 꼴 + 등록 공고에서 맞는 문장 수
    python tools/check_common_phrases.py --match "문장"   # 한 문장이 사전과 맞는지

점검: ① 항목마다 출처(등록 공고·쪽)의 원문에 그 문구가 있다 ② 금액·비율 기준값, 신청 제한, 특별공급·소득 문장이 없다(그런 문장은
조건일 수 있어 판정자에게 가야 한다) ③ id가 겹치지 않는다. pytest(test_common_phrases.py)가 같은 점검을 한다.
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

FORBIDDEN = re.compile(r"\d[\d,.]*\)?(?:만원|억원|천원|%)|\d+(?:세|년|개월)(?:이상|이하|미만|초과)|아니할것|않을것|충족한분|충족하여야|"
                       r"신청할수없|신청불가|특별공급|소득|순위|배점")


def problems():
    import common_phrases as CP
    import source_verify as sv
    out, ids = [], set()
    CP.entries.cache_clear()
    for e in CP.entries():
        if e["id"] in ids:
            out.append(f"{e['id']}: id 중복")
        ids.add(e["id"])
        m = FORBIDDEN.search(e["key"])
        if m:
            out.append(f"{e['id']}: 조건일 수 있는 꼴 '{m.group(0)}'")
        nid, page = e["source"].split(" p.")
        pages = sv.pdf_pages(nid)
        if e["key"] not in CP.generalize(CP.norm(pages[int(page) - 1])):
            out.append(f"{e['id']}: 출처 {e['source']}에 문구가 없음")
    return out


def coverage():
    """등록 공고 장부 단위 중 사전과 맞는 것 — 공고별 수."""
    import clause_ledger as CL
    import common_phrases as CP
    from rule_data import notice_ids
    return {nid: sum(1 for _, u in CL.registered_units(nid) if CP.match(u)) for nid in notice_ids()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--match")
    a = ap.parse_args(argv)
    import common_phrases as CP
    if a.match:
        e = CP.match(a.match)
        print(f"{e['id']} {e['field']} {e['source']}: {e['text']}" if e else "맞는 항목 없음")
        return 0
    bad = problems()
    for b in bad:
        print("문제:", b)
    cov = coverage()
    print(f"항목 {len(CP.entries())}개, 문제 {len(bad)}건 — 등록 공고 {len(cov)}건에서 맞는 문장 합계 {sum(cov.values())}"
          f"(0건 공고 {sum(1 for v in cov.values() if not v)})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
