# -*- coding: utf-8 -*-
"""cities.py — 광역 단위 아래 시·군·구 표준 이름(rules/reference/cities.json) 도우미 (A안, docs/15 4-1·4-3, 2026-12-06).

이름 두 가지:
- regions.json 이름 — 시·도("경상북도", "전남광주통합특별시"), 서울·인천, 경기 시·군("양주시"). 지금 거주지 선택지와 같다.
- 정규 이름 — 그 밖의 시·군·구는 "시·도 시·군"(공백 하나, 예: "경상북도 구미시", "인천광역시 옹진군").

도우미(추출기·빌더가 쓴다):
- resolve(글자) → regions.json 이름 또는 정규 이름. 모르거나 모호하면 None — 틀리게 채우지 않고 보류한다.
  "경상북도구미시"·"경북구미시"·"구미시"·"전남광주통합특별시나주시"·"경기도양주시"를 받는다. 시·도 없이 겹치는 이름(고성군,
  광역시의 중구·동구 등)과 통합으로 없어진 시·도의 맨 이름('광주광역시' — 지금은 통합특별시의 일부)은 None이다.
- resolve_list(글자) → 이름 목록(구분자 , · ㆍ 및). 하나라도 못 풀면 None.
- sido_of(이름) → 시·도(regions.json 이름). 경기 시·군은 "경기도".
"""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Dict, FrozenSet, List, Optional, Tuple

FILE = Path(__file__).resolve().parent.parent / "rules" / "reference" / "cities.json"
GYEONGGI = "경기도"
GYEONGGI_PREFIXES = ("경기도", "경기")
SEP = re.compile(r"[,·ㆍ、]|및")
_NO = object()          # 이 시·도에 그런 시·군이 없음(다른 해석을 더 찾아본다) — None(알지만 모호함, 보류)과 구별


class CityDataError(ValueError):
    pass


@lru_cache(maxsize=None)
def _doc() -> Dict:
    return json.loads(FILE.read_text(encoding="utf-8"))


def _table(key: str) -> Dict:
    return {k: v for k, v in _doc().get(key, {}).items() if k != "note"}


def _regions() -> Tuple[Dict[str, tuple], FrozenSet[str]]:
    from rule_data import region_groups, region_names      # 순환 import 회피(rule_data가 이 모듈을 지연 import)
    return region_groups(), region_names()


@lru_cache(maxsize=None)
def cities() -> Dict[str, Tuple[str, ...]]:
    """시·도 → 그 아래 시·군·구(짧은 이름). 처음 읽을 때 표를 검사한다(틀리면 CityDataError — regions.json과 같은 원칙)."""
    table = {s: tuple(cs) for s, cs in _doc()["cities"].items()}
    check(table)
    return table


def check(table: Dict[str, Tuple[str, ...]]) -> None:
    groups, names = _regions()
    gyeonggi = set(groups.get(GYEONGGI, ()))
    for sido, cs in table.items():
        if sido not in names or sido in gyeonggi:
            raise CityDataError(f"cities.json: 시·도 '{sido}'가 regions.json의 시·도 이름이 아닙니다")
        if len(set(cs)) != len(cs) or not all(re.fullmatch(r"[가-힣]+[시군구]", c) for c in cs):
            raise CityDataError(f"cities.json: '{sido}'의 시·군·구 목록에 겹치거나 형식이 틀린 이름이 있습니다")
    full = {f"{s} {c}" for s, cs in table.items() for c in cs}
    for alias, sido in list(_table("sido_aliases").items()) + list(_table("merged_into").items()):
        if sido not in table and sido not in names:
            raise CityDataError(f"cities.json: 별칭 '{alias}'의 시·도 '{sido}'가 표준 이름이 아닙니다")
        if alias in names:
            raise CityDataError(f"cities.json: 별칭 '{alias}'가 지금 표준 이름과 같습니다")
    for old, new in _table("city_aliases").items():
        if old in full or (new is not None and new not in full):
            raise CityDataError(f"cities.json: 시·군 별칭 '{old}' → '{new}'가 맞지 않습니다")


@lru_cache(maxsize=None)
def city_names() -> FrozenSet[str]:
    """정규 이름 전부("경상북도 구미시")."""
    return frozenset(f"{s} {c}" for s, cs in cities().items() for c in cs)


def city_groups() -> Dict[str, List[str]]:
    """시·도 → 그 시·도의 정규 이름 목록(화면 선택지를 거주 시·도로 좁힐 때)."""
    return {s: [f"{s} {c}" for c in cs] for s, cs in cities().items()}


def _norm(text: str) -> str:
    text = "".join(ch for ch in str(text or "") if ch >= " ")
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


@lru_cache(maxsize=None)
def _prefixes() -> Tuple[Tuple[str, str], ...]:
    """시·군 앞에 붙는 시·도 글자 → 시·도. 긴 것부터(‘서울특별시’를 ‘서울’보다 먼저)."""
    out = {s: s for s in cities()}
    out.update(_table("sido_aliases"))
    out.update(_table("merged_into"))
    out.update({p: GYEONGGI for p in GYEONGGI_PREFIXES})
    return tuple(sorted(out.items(), key=lambda kv: -len(kv[0])))


def _in_sido(sido: str, rest: str):
    """시·도 안의 시·군 글자 → 이름 / None(바뀐 이름이 둘로 나뉘어 모호) / _NO(그런 시·군 없음)."""
    if sido == GYEONGGI:
        groups, _ = _regions()
        return rest if rest in groups.get(GYEONGGI, ()) else _NO
    if rest in cities().get(sido, ()):
        return f"{sido} {rest}"
    aliases = _table("city_aliases")
    key = f"{sido} {rest}"
    return aliases[key] if key in aliases else _NO


def _bare(t: str) -> Optional[str]:
    """시·도 없이 쓴 시·군 — 한 곳으로 정해질 때만."""
    groups, _ = _regions()
    hits = [t] if t in groups.get(GYEONGGI, ()) else []
    hits += [f"{s} {t}" for s, cs in cities().items() if t in cs]
    hits += [k for k in _table("city_aliases") if k.split(" ", 1)[1] == t]
    return hits[0] if len(hits) == 1 and hits[0] not in _table("city_aliases") else None


def resolve(text: str) -> Optional[str]:
    """원문 글자(공백 무시) → regions.json 이름 또는 정규 이름. 모르거나 모호하면 None."""
    t = _norm(text)
    if not t:
        return None
    groups, names = _regions()
    sido_alias, merged = _table("sido_aliases"), _table("merged_into")
    if t in names:
        return t if t not in groups.get(GYEONGGI, ()) else _bare(t)
    if t in sido_alias:
        return sido_alias[t]
    if t in merged or t in GYEONGGI_PREFIXES:
        return None                     # 통합으로 없어진 시·도의 맨 이름·경기도 전체 — 한 이름으로 정할 수 없음
    for prefix, sido in _prefixes():
        if t.startswith(prefix) and len(t) > len(prefix):
            got = _in_sido(sido, t[len(prefix):])
            if got is not _NO:
                return got
    return _bare(t)


def resolve_list(text: str) -> Optional[List[str]]:
    """'구미시, 칠곡군'·'경상북도 및 대구광역시' → 이름 목록(순서 유지, 겹치면 하나). 하나라도 못 풀면 None."""
    parts = [p for p in (x.strip() for x in SEP.split(str(text or ""))) if p]
    if not parts:
        return None
    out: List[str] = []
    for p in parts:
        n = resolve(p)
        if n is None:
            return None
        if n not in out:
            out.append(n)
    return out


def sido_of(name: str) -> Optional[str]:
    """이름(regions.json 이름 또는 정규 이름) → 시·도(regions.json 이름). 모르는 이름은 None."""
    if name in city_names():
        return name.split(" ", 1)[0]
    groups, names = _regions()
    if name in groups.get(GYEONGGI, ()):
        return GYEONGGI
    return name if name in names else None
