# -*- coding: utf-8 -*-
"""registered_facts.py — 등록 공고의 '추가 확인 사실'(src/extra_facts)을 미리 계산해 둔 표 (2026-12-06).

등록 공고의 사실은 원문 PDF를 읽어 찾는다(`extra_facts.for_registered`). 흥신소 첫 `/match`가 등록 공고 75건을 한꺼번에 읽어
운영에서 9초(재시작·깨어난 직후), CI 화면 점검에서 41초(추출 캐시 없음) 걸렸다 — 화면 점검이 가끔 실패하던 원인.

    for_registered(nid)   → {사실 id: 쪽}   — 표에 있으면 표, 없으면 원문에서(extra_facts.for_registered — 예전과 같음)

- 표: `rules/registered_facts.json` = {"code": extra_facts.py 해시, "facts": {공고 id: {사실 id: 쪽}}}. 만들기·점검은
  `python tools/build_registered_facts.py [--check]`.
- 표를 만든 뒤 `src/extra_facts.py`(사실 목록·찾는 문장)가 바뀌었으면 표 전체를 쓰지 않는다(전부 원문에서) — 옛 표로 묻지 않게.
- 표가 원문 계산과 같은지는 pytest(`tests/test_registered_facts.py`)가 확인한다 — 새 공고를 등록하면 표에 없다고 실패한다.
- `src/extra_facts.py`는 분석 판(analysis.CODE) 파일이라 고치지 않는다 — 이 표를 바꿔도 분석 판이 바뀌지 않게(재분석 없음).
"""
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict

import extra_facts

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "rules" / "registered_facts.json"
CODE = ROOT / "src" / "extra_facts.py"
ABOUT = "생성 파일 — 손으로 고치지 말 것: python tools/build_registered_facts.py (src/registered_facts.py)"


def code_hash() -> str:
    """사실 목록·찾는 문장(src/extra_facts.py)의 해시 — 줄바꿈 차이(CRLF)는 같게 본다."""
    return hashlib.sha256(CODE.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]


@lru_cache(maxsize=1)
def table() -> Dict[str, Dict[str, int]]:
    """미리 계산한 표. 파일이 없거나 읽지 못하거나 extra_facts.py가 바뀐 뒤의 옛 표면 빈 dict(전부 원문에서)."""
    try:
        data = json.loads(TABLE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("code") != code_hash() or not isinstance(data.get("facts"), dict):
        return {}
    return data["facts"]


def for_registered(nid: str) -> Dict[str, int]:
    """등록 공고의 추가 확인 사실 → 원문 쪽. 표에 없는 공고는 원문 PDF에서(extra_facts.for_registered)."""
    t = table()
    return t[nid] if nid in t else extra_facts.for_registered(nid)


def _order(nid: str):
    num = re.sub(r"\D", "", nid)
    return (int(num) if num else 0, nid)


def build() -> Dict:
    """원문 PDF에서 표를 새로 계산한다. 원문을 읽지 못하는 등록 공고가 있으면 예외 — 빈 값을 표에 굳히지 않게."""
    import source_verify as sv
    from notices_data import ALL_NOTICES
    return {"about": ABOUT, "code": code_hash(),
            "facts": {nid: extra_facts.find(sv.pdf_pages(nid)) for nid in sorted(ALL_NOTICES, key=_order)}}


def dumps(data: Dict) -> str:
    """공고 하나에 한 줄 — 공고를 더하거나 사실이 바뀌면 그 줄만 diff에 보이게."""
    rows = [f"    {json.dumps(nid, ensure_ascii=False)}: {json.dumps(f, ensure_ascii=False)}" for nid, f in data["facts"].items()]
    return ("{\n"
            f"  \"about\": {json.dumps(data['about'], ensure_ascii=False)},\n"
            f"  \"code\": {json.dumps(data['code'])},\n"
            "  \"facts\": {\n" + ",\n".join(rows) + "\n  }\n}\n")
