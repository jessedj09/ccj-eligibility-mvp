# -*- coding: utf-8 -*-
"""units_diff.py — 문장 자르기 판(clause_ledger.UNITS_VERSION)이 바뀔 때 R-③ 해소 기록을 옮기는 점검 도구(읽기만, DB에 쓰지 않음).

문장 id = sha256[:16]:쪽:sha1(정규화 문장)[:12] 이라 자르기가 바뀐 단위만 id가 바뀐다. 이 도구는
  1) 공고 PDF마다 옛 자르기(OLD_MARK)와 지금 자르기의 단위를 비교해 바뀐 단위(옛 단위 → 새 조각들)를 보이고
  2) 해소 기록 JSON(--records, [{sha256, page, sentence, verdict, status}, …] — store에서 내보낸 것)을 받으면 기록마다
     · 유지: 지금 단위에 같은 id가 있음
     · 옮김 제안(조건 아님): 옛 문장이 새 조각들로 나뉨 — 판정자가 조각 전부를 읽고 '조건 아님'이라 했으므로 조각마다 같은 판정
     · 다시 판정(새 조건): 옛 문장이 나뉨 — 어느 조각이 새 조건인지 모르므로 조각들을 대기열에 다시(보류 유지가 안전한 쪽)
     · 원문 없음: PDF가 없어 다시 자를 수 없음 — 그 공고는 다시 분석할 때 대기열로
   을 출력한다. 옮기기 자체(기록 쓰기)는 저장소 담당(ProjectCCJ_work)이 이 출력을 보고 한다.

    python tools/units_diff.py --registered                  # 등록 공고 전부 — 바뀐 단위 수
    python tools/units_diff.py --pdf a.pdf b.pdf --records resolutions.json --out diff.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

import clause_ledger as CL  # noqa: E402
import llm_slot as L  # noqa: E402
import source_verify as sv  # noqa: E402

# 자르기 판 4(2026-11-09 ~ 11-30)의 목록 머리표 — 판 5에서 ㉮·㉠·ⓐ·㈎·(가)·(주)를 더했다
OLD_MARK = re.compile(r"^\s*([•■①-⑳*※○□▶◆◇·ㆍ\-–]|\d+[.)]|[가-하][.)]|\(\d+\)|\d+순위)")


def _key(text: str) -> str:
    return hashlib.sha1(sv.normalize(text).encode("utf-8")).hexdigest()[:12]


def sentence_id(sha256: str, page: int, text: str) -> str:
    """clause_resolution.sentence_id와 같은 정의(시험이 확인)."""
    return f"{sha256[:16]}:{page}:{_key(text)}"


def units_with(raw: Sequence[str], mark) -> List[Tuple[int, str]]:
    saved = CL.MARK
    CL.MARK = mark
    try:
        return CL._units_from_raw(raw)
    finally:
        CL.MARK = saved


def diff_units(old: Sequence[Tuple[int, str]], new: Sequence[Tuple[int, str]]) -> List[Dict]:
    """옛 단위 중 새 단위에 그대로 없는 것 → 같은 쪽에서 그 문장 안에 들어 있는 새 조각들."""
    new_set = set(new)
    out = []
    for page, text in dict.fromkeys(old):
        if (page, text) in new_set:
            continue
        pieces = [t for p, t in new if p == page and t in text]
        out.append({"page": page, "old": text, "pieces": pieces})
    return out


def plan(records: Sequence[Dict], units_by_sha: Dict[str, List[Tuple[int, str]]],
         changed_by_sha: Dict[str, List[Dict]]) -> List[Dict]:
    out = []
    for r in records:
        sha, page, text = r["sha256"], int(r["page"]), r["sentence"]
        units = units_by_sha.get(sha)
        if units is None:
            out.append({**r, "action": "원문 없음"})
            continue
        if (page, sv.normalize(text)) in set(units):
            out.append({**r, "action": "유지"})
            continue
        ch = next((c for c in changed_by_sha.get(sha, []) if c["page"] == page and c["old"] == sv.normalize(text)), None)
        pieces = ch["pieces"] if ch else []
        if r.get("verdict") == "조건 아님" and pieces:
            action = "옮김 제안(조건 아님)"
        elif pieces:
            action = "다시 판정(새 조건)"
        else:
            action = "다시 판정(조각 못 찾음)"
        out.append({**r, "action": action,
                    "pieces": [{"page": page, "sentence": t, "sentence_id": sentence_id(sha, page, t)} for t in pieces]})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--registered", action="store_true", help="등록 공고 PDF 전부")
    ap.add_argument("--pdf", nargs="*", default=[], help="공고 PDF 경로들(업로드 공고)")
    ap.add_argument("--records", help="해소 기록 JSON")
    ap.add_argument("--out", help="결과 JSON")
    a = ap.parse_args(argv)
    pdfs = [Path(p) for p in a.pdf]
    if a.registered:
        from rule_data import notice_ids
        pdfs += [sv.pdf_path(n) for n in notice_ids()]
    units_by_sha, changed_by_sha = {}, {}
    total_old = total_changed = 0
    for pdf in dict.fromkeys(pdfs):
        sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
        raw = L.raw_pages(pdf)
        old, new = units_with(raw, OLD_MARK), units_with(raw, CL.MARK)
        units_by_sha[sha], changed_by_sha[sha] = new, diff_units(old, new)
        total_old += len(old)
        total_changed += len(changed_by_sha[sha])
    res = {"units_version": CL.UNITS_VERSION, "pdfs": len(units_by_sha), "old_units": total_old, "changed_units": total_changed,
           "changed": {s: c for s, c in changed_by_sha.items() if c}}
    if a.records:
        res["records"] = plan(json.loads(Path(a.records).read_text(encoding="utf-8")), units_by_sha, changed_by_sha)
    print(f"자르기 판 {CL.UNITS_VERSION}: 공고 {res['pdfs']}건, 옛 단위 {total_old}개 중 바뀐 단위 {total_changed}개")
    if a.records:
        from collections import Counter
        print("해소 기록:", dict(Counter(r["action"] for r in res["records"])))
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
