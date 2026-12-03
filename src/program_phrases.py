# -*- coding: utf-8 -*-
"""program_phrases.py — 사업별 표준 문구 사전(2026-12-03 사용자 결정 '방향 반영 + 사업별 사전' ②).

같은 사업(판정 틀) 등록 공고 2건 이상에 되풀이되는 조건형 문장에 처리 표시를 단 사전(rules/reference/program_phrases.json,
만든 도구 tools/build_program_phrases.py). 판정자 목록(미분류 문장·전체 훑기 추가 발견)에서:
  rule·help·none → 세지 않음(판정 틀이 판정함 / 입력 도움말·결과 화면 안내가 다룸 / 조건 아님)
  widen          → 넓힘(Draft.widening — '지원 가능'은 막지 않고 지원 불가·정보 부족에만 확인 필요)
판정 틀에 없는 진짜 좁힘은 사전에 없다(판정 틀 보강 후보 — docs/program-phrases-review.md). 맞춤 규칙은 전국 공통 문구 사전과 같다
(common_phrases.same — 숫자+단위·부정어·한정어까지 거의 같음, 또는 사전 문구들로만 이루어진 줄).

    match(template, text) → 사전 항목(dict, handling 포함) 또는 None

ENABLED(묶음 K 전 False)일 때만 clause_resolution.apply가 쓴다.
"""
import json
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / "rules" / "reference" / "program_phrases.json"
ENABLED = False                     # 묶음 K(피드백 세션) 합격·사용자 확인 뒤 True
COUNTED_OUT = ("rule", "help", "none")


@lru_cache(maxsize=1)
def _doc() -> Dict:
    if not PATH.exists():
        return {"programs": {}}
    doc = json.loads(PATH.read_text(encoding="utf-8"))
    if doc.get("format") != "ccj-program-phrases/1":
        raise ValueError("사업별 표준 문구 사전 형식이 아닙니다")
    return doc


@lru_cache(maxsize=None)
def entries(template: str) -> List[Dict]:
    import common_phrases as CP
    return [dict(e, key=CP.key(e["text"])) for e in _doc()["programs"].get(template or "", [])]


PART_MIN = 20                       # 사전 문구의 일부로 맞출 때 최소 글자 수(정규화)


def match(template: str, text: str, part: bool = False) -> Optional[Dict]:
    """→ 맞은 항목. 여러 문구로 이루어진 줄이면(사업별 + 전국 공통 문구) 넓힘 문구가 하나라도 있을 때 넓힘 항목, 아니면 첫 항목.
    part=True: 줄 전체가 사전 문구 하나의 일부로 그대로 들어 있어도 맞음 — 줄 경계까지 넓힌 구간(clause_resolution.anchor)에만 쓴다
    (판정자가 표준 문장의 일부만 옮겨 적어도 넓힌 구간은 한 줄 전체라 바뀐 숫자·단서를 품는다. 판정자가 적은 조각에는 쓰지 않는다)."""
    import common_phrases as CP
    es = entries(template)
    if not es:
        return None
    k = CP.key(text)
    if len(k) < CP.MIN_LEN:
        return None
    hit = next((e for e in es if CP.same(k, e["key"])), None)
    if hit:
        return hit
    if part and len(k) >= PART_MIN:
        hit = next((e for e in es if k in e["key"]), None)
        if hit:
            return hit
    rest, used = k, []
    pool = [(e["key"], e) for e in es] + [(e["key"], dict(e, handling="help")) for e in CP.entries()]
    for key, e in sorted(pool, key=lambda x: -len(x[0])):
        if key and key in rest:
            rest = rest.replace(key, "\x00")
            used.append(e)
    left = CP._REST.sub("", rest)
    if not used or len(left) > CP.LEFTOVER or CP.NEG.search(left) or CP.QUAL.search(left):
        return None
    if not any(e in es for e in used):
        return None                                   # 전국 공통 문구로만 이루어진 줄은 common_phrases가 맡는다
    return next((e for e in used if e.get("handling") == "widen"), used[0])
