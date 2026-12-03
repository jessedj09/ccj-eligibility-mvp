# -*- coding: utf-8 -*-
"""common_phrases.py — 전국 공통 문구 사전(2026-12-02 사용자 승인 초안 B-4, 피드백 세션 전달).

공고 전체 훑기 측정(실공고 4건, 274줄 중 전국 공통 266)에서 판정자가 잡은 줄 대부분이 전국 공통 산정 규정(무주택 예외·세대구성원
범위·자동차·자산 평가·부채)이었다. 이 규정은 입력 도움말 '자세히'(form_spec *_DETAIL)가 사용자에게 알리므로, 공고 문장이 사전 문구와
**숫자·부정어까지 거의 같을 때만** 판정자 목록(미분류 문장·전체 훑기 추가 발견)에서 자동으로 뺀다. 변형된 줄은 그대로 판정자에게 간다.

    match(text) → 사전 항목(dict) 또는 None

사전: rules/reference/common_phrases.json(점검 tools/check_common_phrases.py). 기준(SIM·숫자·부정어)은 묶음 J로 검증한 뒤 ENABLED를 켠다 —
그 전에는 판정에 쓰지 않는다(clause_resolution.apply가 ENABLED를 본다).
"""
import json
import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / "rules" / "reference" / "common_phrases.json"
ENABLED = False             # 묶음 J(피드백 세션) 합격·사용자 확인 뒤 True
SIM = 0.9                   # 글자 유사도 하한(정규화·목록 기호 뗀 뒤)
MIN_LEN = 12                # 이보다 짧은 문장은 맞추지 않음(어디에나 있는 조각)
# 숫자는 단위까지 한 토큰으로 비교한다 — '3개월'과 '3년'은 다른 문장(피드백 세션 12-03: 값만 보던 때 '3년 이내 처분'이 빠졌다)
NUM = re.compile(r"\d+(?:[.,]\d+)*(?:개월|만원|억원|천원|퍼센트|㎡|m2|원|억|년|일|세|급|회|%|인|명|호|대|층)?")
NEG = re.compile(r"않|아니|없|불가|금지|못|제외")
# 한정어 — 대상·범위를 좁히는 말(피드백 세션 12-03: '…확인한 사람만 해당'이 남은 3자로 통과했다)
QUAL = re.compile(r"만(?:해당|가능|신청|인정|적용|포함|해당됨)|에한하|에한해|한정|경우에만|외에는|에한함")
# 목록 기호(clause_ledger.Known.LEAD와 같은 집합 — src에서 tools를 부르지 않으려고 같은 것을 둔다, 시험이 대조)
LEAD = re.compile(r"^[•■①-⑳*※○□▶◆◇·ㆍ\-–▪●◦▸◻▫‐∙‧Ÿ➜➔❶-❿❚◯▷☞✔☑◎▌-]+")


DOTS = str.maketrans({c: "·" for c in "・ㆍ･‧∙"})   # 가운뎃점 모양이 추출 경로마다 다르다(N8·N62 '시・군' — 장부 단위는 '·')


def norm(text: str) -> str:
    import source_verify as sv
    return sv.normalize(text or "").translate(DOTS)


# 공고마다 달라지지만 조건이 아닌 표기만 일반화한다(2026-12-03 — 등록 공고 N49·N50의 같은 문장 차이에서 고름, 시험 공고는 보지 않음):
# 쪽 번호 참조('15페이지'), 낱말 사이 구분 기호('·'·'.'·','), '(주택건설)지역(○○시)' 괄호 속 지명. 숫자 값·그 밖의 지명은 그대로(조건일 수 있음).
PAGE_REF = re.compile(r"\d+페이지")
SEP = re.compile(r"(?<=[가-힣])[.,ㆍ·](?=[가-힣])")
PLACE = re.compile(r"((?:주택건설)?지역)\([가-힣]{1,10}(?:특별시|광역시|특별자치시|특별자치도|시|군|구|도)\)")


def generalize(normed: str) -> str:
    return PLACE.sub(r"\1(◇)", SEP.sub("·", PAGE_REF.sub("", normed)))


def key(text: str) -> str:
    return generalize(LEAD.sub("", norm(text))).lstrip(".,·")      # 맨 앞 구분 기호(앞 낱말과 붙으면 '·'가 되는 '.건설…')도 뗀다


@lru_cache(maxsize=1)
def entries() -> List[Dict]:
    doc = json.loads(PATH.read_text(encoding="utf-8"))
    if doc.get("format") != "ccj-common-phrases/1":
        raise ValueError("공통 문구 사전 형식이 아닙니다")
    return [dict(e, key=key(e["text"])) for e in doc["entries"]]


def same(a: str, b: str) -> bool:
    """두 문장(key)이 숫자·부정어까지 거의 같은가."""
    if abs(len(a) - len(b)) > max(len(a), len(b)) * (1 - SIM):
        return False
    m = SequenceMatcher(None, a, b, autojunk=False)
    return (m.quick_ratio() >= SIM and m.ratio() >= SIM and NUM.findall(a) == NUM.findall(b)
            and sorted(NEG.findall(a)) == sorted(NEG.findall(b)) and sorted(QUAL.findall(a)) == sorted(QUAL.findall(b)))


LEFTOVER = 3                # 사전 문구들을 덜어 낸 뒤 남아도 되는 글자 수(목록 번호 '5.'·'가.'·'9--' 따위 — 기호·숫자는 세지 않음)
_REST = re.compile(r"[\x00\W\d_]")


def match(text: str) -> Optional[Dict]:
    """→ 맞은 사전 항목(여러 문구로 이루어진 줄이면 가장 긴 것) 또는 None.
    ① 줄 전체가 사전 문구 하나와 거의 같다(same) ② 줄이 사전 문구들로만 이루어져 있다 — 판정자가 옮겨 적은 줄은 목록 경계까지
    넓혀 맞추므로('5.실종선고…6.가출…') 문구 여럿을 품는다. ②는 문구가 글자 그대로 들어 있어야 해서 숫자·부정어가 바뀐 줄은 맞지 않는다."""
    k = key(text)
    if len(k) < MIN_LEN:
        return None
    hit = next((e for e in entries() if same(k, e["key"])), None)
    if hit:
        return hit
    rest, used = k, []
    for e in sorted(entries(), key=lambda e: -len(e["key"])):
        if e["key"] and e["key"] in rest:
            rest = rest.replace(e["key"], "\x00")
            used.append(e)
    left = _REST.sub("", rest)
    if not used or len(left) > LEFTOVER or NEG.search(left) or QUAL.search(left):
        return None                    # 남은 글자에 부정어·한정어('만해당'·'제외')가 있으면 사전 문구가 아니다
    return used[0]


def within(line: str, reported: str, pool=None) -> Optional[Dict]:
    """넓힌 구간(line)에 사전 문구가 글자 그대로 들어 있고, 판정자가 옮겨 적은 줄(reported)이 그 문구 안에 있으면 그 항목 —
    구간에 표 글·이웃 문장이 붙어도 판정자가 본 것이 표준 문구라는 뜻(피드백 세션 12-03 K 후속 ③). 바뀐 곳이 이웃 쪽에 있으면
    판정자가 그 부분을 적었을 것이라 문구 안에 들지 않는다."""
    k, r = key(line), key(reported)
    if len(r) < MIN_LEN:
        return None
    return next((e for e in (pool if pool is not None else entries()) if e["key"] and e["key"] in k and r in e["key"]), None)
