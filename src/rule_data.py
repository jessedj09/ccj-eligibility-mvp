# -*- coding: utf-8 -*-
"""
rule_data.py — JSON 규칙 파일을 NoticeRuleSet으로 로드하는 로더 + 조건식 컴파일러 (B단계 P1)
==============================================================================================
설계: docs/06-rule-data-design.md. 규칙(조건·기준값·결정표·출처)은 `rules/` 아래 JSON에 있고, 이 모듈은
그것을 **기존과 같은 RuleCondition/NoticeRuleSet 객체**로 만들어 준다. 그래서 evaluate()/explain()/
화면은 바뀌지 않는다.

닫힌 연산자 집합만 허용한다(임의 코드 실행 없음). 새 연산자가 필요하면 이 파일과 테스트를 고쳐야 한다.
값 영역: True / False / None(정보 부족) / ReviewNeeded(해석 미확정).
"""

import dataclasses
import json
import operator
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from rule_engine import (
    HouseholdProfile, LayerRuleSet, NoticeRuleSet, RuleCondition, ReviewNeeded, Track,
    REVIEW_AMBIGUOUS_SOURCE, REVIEW_CODES, resolve_interpretations, years_before, bonus_child_count,
    marriage_cutoff, young_child_cutoff,
)

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"
LAYERS = ("대학생", "청년", "신혼부부", "한부모", "고령자", "산업단지근로자", "주거급여수급자", "지역전략산업종사자",
          "취업준비생", "신혼·신생아", "일반", "주거약자", "예비신혼부부",     # G3: 신혼희망타운 분양 유형
          "다자녀가구", "노부모부양", "생애최초", "신생아", "일반공급",         # G3: LH 공공분양 특별·일반공급
          "신혼부부Ⅰ", "신혼부부Ⅱ")     # SH 청년안심주택(2026-11-14) — 소득 기준이 다른 두 신혼 유형(괄호 이름은 예비 판정이 한 계층으로 묶음)
REVIEW_STATUSES = ("DRAFT", "REVIEWED", "PUBLISHED", "RETIRED")
CTX_KEYS = ("announcement_date",)
TIMINGS = ("NOW", "BEFORE_MOVE_IN")
ISSUERS = ("LH", "SH")


class RuleDataError(ValueError):
    """규칙 데이터 파일의 구조·참조 오류(로드 시점에 발생시켜 런타임 오판정을 막는다)."""


# ---------------------------------------------------------------------------
# 기준값 표 (reference/)
# ---------------------------------------------------------------------------
class ReferenceTable:
    def __init__(self, doc: Dict[str, Any]):
        self.id = doc["id"]
        self._table = {int(size): {int(r): v for r, v in row.items()}
                       for size, row in doc["table"].items()}
        self._adder = doc.get("per_person_adder_7plus", 0)
        self._adder_ratios = set(doc.get("adder_ratios", []))
        # 비율마다 1인당 가산액이 다른 표(SH 행복주택: 5인까지 싣고 6인 이상은 100% 579,278원·110% 637,205원 … 가산)
        self._adder_by_ratio = {int(r): v for r, v in doc.get("per_person_adder_by_ratio", {}).items()}

    def lookup(self, household_size: int, ratio_pct: int) -> Optional[int]:
        """rule_engine.income_threshold와 같은 규칙: 7인 이상은 6인 기준 + 1인당 가산액.
        단, 가산 규칙을 원문이 적은 비율(adder_ratios = 행복주택 100~140%)에만 적용한다. 그 밖의 비율(매입임대 70% 등)의
        7인 이상은 원문에 금액이 없으므로 None(표에 없음). 표에 7인 이상 행이 있으면(국민임대) 그 행을 그대로 쓴다."""
        if self._adder_by_ratio:
            top = max(self._table)
            base = self._table.get(min(household_size, top), {}).get(ratio_pct)
            if base is None or household_size <= top:
                return base
            adder = self._adder_by_ratio.get(ratio_pct)
            return None if adder is None else base + adder * (household_size - top)
        if household_size > 6 and household_size in self._table:   # 원문이 7인 이상 금액을 직접 적은 표(국민임대 1~8인)
            return self._table[household_size].get(ratio_pct)
        base = self._table.get(min(household_size, 6), {}).get(ratio_pct)
        if base is None:
            return None
        if household_size > 6 and ratio_pct not in self._adder_ratios:
            return None
        return base + self._adder * (household_size - 6) if household_size > 6 else base


@lru_cache(maxsize=None)
def load_reference(ref_id: str) -> ReferenceTable:
    path = RULES_DIR / "reference" / f"{ref_id}.json"
    if not path.exists():
        raise RuleDataError(f"기준값 표 '{ref_id}'가 없습니다: {path}")
    return ReferenceTable(json.loads(path.read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------
# 평가 환경과 센티널
# ---------------------------------------------------------------------------
@dataclasses.dataclass
class _Env:
    profile: Any
    ctx: Dict[str, Any]
    terms: Any = None       # 결정표 선택 결과: dict | None(입력 미확인) | _NoRow


@dataclasses.dataclass(frozen=True)
class _NoRow:
    """결정표에 해당 행이 없음 — 비교 연산자가 만나면 ReviewNeeded로 바뀐다."""
    code: str
    detail: str


def _to_review(v):
    return ReviewNeeded(v.code, v.detail) if isinstance(v, _NoRow) else v


def _operands(values):
    """None(정보 부족)이 NoRow(표에 없음)보다 우선한다 — 기존 규칙과 같은 우선순위."""
    if any(v is None for v in values):
        return None, None
    for v in values:
        if isinstance(v, (_NoRow, ReviewNeeded)):
            return None, _to_review(v)
    return values, None


def _combine_any(values):
    if any(v is True for v in values):
        return True
    reviews = [v for v in values if isinstance(v, ReviewNeeded)]
    if reviews:
        return reviews[0]
    return None if any(v is None for v in values) else False


def _combine_all(values):
    if any(v is False for v in values):
        return False
    reviews = [v for v in values if isinstance(v, ReviewNeeded)]
    if reviews:
        return reviews[0]
    return None if any(v is None for v in values) else True


def _resolve_readings(results: Dict[str, Any], detail: str):
    """여러 해석(reading)의 결과를 합친다. 정보 부족 > 표에 없음 > (일치→확정 / 불일치→해석 미확정)."""
    values = list(results.values())
    if len(values) == 1:
        return values[0]
    if any(v is None for v in values):
        return None
    for v in values:
        if isinstance(v, ReviewNeeded):
            return v
    return resolve_interpretations(results, detail)


# ---------------------------------------------------------------------------
# 결정표 (원문 표를 행 단위로 그대로 옮긴 것)
# ---------------------------------------------------------------------------
def _match_spec(spec: Any, value: Any) -> bool:
    """결정표 행의 열 조건: 'any' / 불리언·정수(정확히 일치) / 'A-B'(범위) / 'N+'(이상) / 그 밖의 문자열(정확히 일치)."""
    if spec == "any":
        return True
    if isinstance(spec, bool):
        return value is spec                      # 불리언은 1/0과 섞이지 않게 정확히 일치
    if isinstance(spec, int):
        return value == spec and not isinstance(value, bool)
    if isinstance(spec, str) and "-" in spec and all(x.isdigit() for x in spec.split("-"))             and len(spec.split("-")) == 2:
        lo, hi = (int(x) for x in spec.split("-"))
        return isinstance(value, int) and lo <= value <= hi
    if isinstance(spec, str) and spec.endswith("+"):
        if not spec[:-1].isdigit():
            raise RuleDataError(f"결정표 행 조건 표기가 올바르지 않습니다: {spec!r} ('N+' 형식이 아님)")
        return isinstance(value, int) and value >= int(spec[:-1])
    if isinstance(spec, str):
        return value == spec
    raise RuleDataError(f"결정표 행 조건 표기가 올바르지 않습니다: {spec!r}")


class DecisionTable:
    """원문 표를 행 단위로 그대로 옮긴 결정표.

    - 행 조건 `when`은 열마다 any / 정수 / 'N+' / 문자열. 위에서부터 처음 맞는 행이 선택된다.
    - 행의 `out`에서 '=열이름' 문자열은 그 열의 입력값을 그대로 쓴다(예: "=size").
    - 행의 `result: "NO_ROW"`는 "원문 표에 없는 조합"을 명시한다(수동 확인으로 이어짐).
      그 행에 `no_row: {code, detail}`이 있으면 표 공통 `no_row` 대신 그 사유를 쓴다(예: 입력 모순).
    - `readings`가 둘 이상이면 첫 번째가 기본 해석이고, 나머지는 **기본 해석과 다른 행이 선택될 때만**
      계산한다(표가 모호한 지점에서만 해석이 갈리고, 나머지에서는 단일 해석으로 확정).
    """

    def __init__(self, name: str, doc: Dict[str, Any], compile_input: Callable):
        self.name = name
        self.columns: List[str] = list(doc["columns"])
        self.outputs: List[str] = list(doc["outputs"])
        self.readings: List[str] = list(doc.get("readings") or [""])
        self.rows: List[Dict[str, Any]] = doc["rows"]
        self._row_no_row: Dict[int, _NoRow] = {}
        no_row = doc.get("no_row", {})
        self.no_row = _NoRow(no_row.get("code", REVIEW_AMBIGUOUS_SOURCE),
                             no_row.get("detail", "원문 표에 없는 조합"))
        self.inputs = {c: compile_input(doc["inputs"][c], f"tables.{name}.inputs.{c}")
                       for c in self.columns}
        for i, row in enumerate(self.rows):
            where = f"tables.{name}.rows[{i}]"
            for c in self.columns:
                if c not in row["when"]:
                    raise RuleDataError(f"{where}에 열 '{c}' 조건이 없습니다")
                _match_spec(row["when"][c], 0)
            if row.get("result") not in (None, "NO_ROW"):
                raise RuleDataError(f"{where}.result는 'NO_ROW'만 허용됩니다: {row['result']!r}")
            if "no_row" in row:
                if row.get("result") != "NO_ROW":
                    raise RuleDataError(f"{where}: no_row는 result가 'NO_ROW'인 행에서만 쓸 수 있습니다")
                nr = row["no_row"]
                if set(nr) != {"code", "detail"} or nr["code"] not in REVIEW_CODES:
                    raise RuleDataError(f"{where}.no_row는 code({sorted(REVIEW_CODES)})와 detail이 필요합니다")
                self._row_no_row[id(row)] = _NoRow(nr["code"], nr["detail"])
            if row.get("result") != "NO_ROW":
                if len(row["out"]) != len(self.outputs):
                    raise RuleDataError(f"{where}.out 길이가 outputs와 다릅니다")
                for o in row["out"]:
                    if isinstance(o, str) and o.startswith("=") and o[1:] not in self.columns:
                        raise RuleDataError(f"{where}.out이 없는 열을 참조합니다: {o!r}")
            for r in row.get("readings", []):
                if r not in self.readings:
                    raise RuleDataError(f"{where}가 선언되지 않은 reading '{r}'를 씁니다")

    def inputs_of(self, env: _Env):
        values = {c: self.inputs[c](env) for c in self.columns}
        return None if any(v is None for v in values.values()) else values

    def select(self, values: Optional[Dict[str, Any]], reading: str):
        """(선택된 행, 출력). 입력 미확인이면 (None, None), 맞는 행이 없으면 (None, NoRow)."""
        if values is None:
            return None, None
        for row in self.rows:
            if row.get("readings") and reading not in row["readings"]:
                continue
            if all(_match_spec(row["when"][c], values[c]) for c in self.columns):
                if row.get("result") == "NO_ROW":
                    return row, self._row_no_row.get(id(row), self.no_row)
                out = [values[o[1:]] if isinstance(o, str) and o.startswith("=") else o
                       for o in row["out"]]
                return row, dict(zip(self.outputs, out))
        return None, self.no_row


# ---------------------------------------------------------------------------
# 조건식 컴파일러
# ---------------------------------------------------------------------------
_PROFILE_FIELDS = {f.name for f in dataclasses.fields(HouseholdProfile)}


def _fn_child_bonus_count(env: _Env):
    p, ann = env.profile, env.ctx["announcement_date"]
    if p.children_birth_dates is not None:
        return bonus_child_count(p.children_birth_dates, ann)
    return p.young_child_count


def _fn_years_before(env: _Env, d, n):
    return None if d is None or isinstance(d, _NoRow) else years_before(d, n)


# 허용 목록(whitelist) 함수: 이름 → (구현, 인자 개수). 데이터는 이 목록 밖의 함수를 부를 수 없다.
def _fn_days_before(env: _Env, d, n):
    """d로부터 n일 전 날짜(예: 혼인 '7년(2,555일)'을 첫날 포함으로 센 경계 — 공고일 − 2,554일)."""
    from datetime import timedelta
    return None if d is None else d - timedelta(days=n)


def _fn_marriage_cutoff(env: _Env):
    return marriage_cutoff(env.ctx["announcement_date"])


def _fn_young_child_cutoff(env: _Env):
    return young_child_cutoff(env.ctx["announcement_date"])


def _fn_minor_cutoff(env: _Env):
    """'19세 미만 자녀' — 공고일 19년 전의 다음 날 이후 출생(LH 공공분양 다자녀 '2007.8.28~2026.8.27 기간 중 출생자')."""
    from datetime import timedelta
    return years_before(env.ctx["announcement_date"], 19) + timedelta(days=1)


def _fn_newborn_cutoff(env: _Env):
    """'2세 미만 자녀(2세가 되는 날 포함)' — 공고일 2년 전 당일 이후 출생(LH 공공분양 신생아 특별공급)."""
    return years_before(env.ctx["announcement_date"], 2)


def _fn_add(env: _Env, a, b):
    """두 금액·인원의 합. 하나라도 모르면(None) 합도 모름 — 0으로 치지 않는다."""
    if isinstance(a, ReviewNeeded) or isinstance(b, ReviewNeeded):
        return a if isinstance(a, ReviewNeeded) else b
    return None if a is None or b is None else a + b


def _fn_max(env: _Env, a, b):
    """둘 중 큰 값(예: 검증대상 가구원 자동차 중 가장 높은 차량가액). 하나라도 모르면 모름."""
    if isinstance(a, ReviewNeeded) or isinstance(b, ReviewNeeded):
        return a if isinstance(a, ReviewNeeded) else b
    return None if a is None or b is None else max(a, b)


def _fn_children_on_or_after(env: _Env, d):
    """children_birth_dates 중 d 이후(당일 포함) 출생(태아는 출산예정일) 자녀 수. 자녀 목록을 모르면 None."""
    kids = env.profile.children_birth_dates
    if kids is None or d is None:
        return None
    return sum(1 for k in kids if k >= d)


# 인자가 아니라 env.profile을 직접 읽는 함수 → 그 프로필 칸(검토 12-14 — 자녀 조건 13개의 inputs가 비어 있던 것).
# FUNCTION_READS는 조건 inputs에(화면 질문·설명도 그 칸으로 — children_on_or_after는 자녀 조건 자체), FUNCTION_DEPENDS는
# 산정 대조용 depends에만 — child_bonus_count는 결정표(소득·자산·자동차 가산) 안에서 쓰여 inputs에 넣으면 그 조건들의 질문·
# '이 계층 기준' 설명이 자녀 칸으로 번진다(검토 12-14 2차). 옛 대체 칸 young_child_count는 화면이 묻지 않아 넣지 않는다.
FUNCTION_READS = {"children_on_or_after": ("children_birth_dates",)}
FUNCTION_DEPENDS = {"child_bonus_count": ("children_birth_dates",)}

FUNCTIONS = {
    "add": (_fn_add, 2),
    "children_on_or_after": (_fn_children_on_or_after, 1),
    "max": (_fn_max, 2),
    "child_bonus_count": (_fn_child_bonus_count, 0),
    "years_before": (_fn_years_before, 2),
    "days_before": (_fn_days_before, 2),
    "marriage_cutoff": (_fn_marriage_cutoff, 0),          # 공고일 7년 전(혼인기간 7년 이내)
    "young_child_cutoff": (_fn_young_child_cutoff, 0),    # 공고일 7년 전의 다음 날(6세 이하 자녀)
    "minor_cutoff": (_fn_minor_cutoff, 0),                # 공고일 19년 전의 다음 날(19세 미만 자녀)
    "newborn_cutoff": (_fn_newborn_cutoff, 0),            # 공고일 2년 전 당일(2세 미만, 2세가 되는 날 포함)
}


# 지역 필드: `in`의 목록은 rules/reference/regions.json의 표준 이름이어야 한다(오타면 영원히 불충족이 되므로 로드 시 거부)
REGION_FIELDS = ("residence_area", "school_area", "income_base_area", "spouse_residence_area", "spouse_income_base_area",
                 "workplace_area")
REGION_NONE = "해당없음"


@lru_cache(maxsize=None)
def region_groups() -> Dict[str, tuple]:
    """지역 표준 이름을 묶음별로(화면 선택지용): {"서울·인천": (...), "경기도": (...), "그 밖의 시도": (...)}."""
    doc = json.loads((RULES_DIR / "reference" / "regions.json").read_text(encoding="utf-8"))
    return {group: tuple(names) for group, names in doc["groups"].items()}


@lru_cache(maxsize=None)
def region_names() -> frozenset:
    return frozenset(n for names in region_groups().values() for n in names)


# 거주 시·군·구(A안, docs/15): `in` 목록은 rules/reference/cities.json 정규 이름("경상북도 구미시") — 시·도 조건과 함께 쓴다
CITY_FIELD = "residence_city"


@lru_cache(maxsize=None)
def region_aliases() -> Dict[str, str]:
    """예전 지역 이름 → 지금 표준 이름(regions.json aliases — 2026-07-01 전남광주통합특별시 등). 사람·공고가 있는 곳을 읽을 때만 쓴다
    (저장된 내 조건·프로필 파일·수집 공고 지역 칸). 공고문 요건 글자에는 쓰지 않는다(cities.resolve)."""
    doc = json.loads((RULES_DIR / "reference" / "regions.json").read_text(encoding="utf-8"))
    out = {k: v for k, v in doc.get("aliases", {}).items() if k != "note"}
    bad = {k: v for k, v in out.items() if v not in region_names() or k in region_names()}
    if bad:
        raise RuleDataError(f"regions.json aliases가 표준 이름과 맞지 않습니다: {bad}")
    return out


def region_alias(name: Optional[str]) -> Optional[str]:
    """지역 이름 하나 — 예전 이름이면 지금 이름, 아니면 그대로."""
    return region_aliases().get(name, name) if isinstance(name, str) else name


class _Compiler:
    def __init__(self, table_outputs: Optional[List[str]] = None):
        self.table_outputs = table_outputs  # 이 조건이 쓰는 결정표의 출력 이름(term 검증용)
        self.used_vars: set = set()         # 조건식이 읽는 프로필 필드(화면 질문 결정용)
        self.depends: set = set()           # 그 밖에 함수가 직접 읽는 필드(산정 대조용 — RuleCondition.depends)

    def compile(self, node: Any, path: str) -> Callable[[_Env], Any]:
        if not isinstance(node, dict):
            return lambda env, v=node: v           # 상수(숫자·문자열·불리언·null·목록)
        builders = {
            "var": self._var, "ctx": self._ctx, "date": self._date, "fn": self._fn,
            "lookup": self._lookup, "term": self._term,
            "eq": self._cmp, "ne": self._cmp, "lte": self._cmp, "gte": self._cmp,
            "in": self._in, "between": self._between, "all": self._logic, "any": self._logic,
            "is": self._is, "if": self._if,
        }
        companions = {"var": {"unknown_values"}, "fn": {"args"}}
        ops = [k for k in node if k in builders]
        if len(ops) != 1:
            raise RuleDataError(
                f"{path}: 연산자는 정확히 하나여야 합니다(허용: {sorted(builders)}): {sorted(node)}")
        op = ops[0]
        extra = set(node) - {op, "review_if_true"} - companions.get(op, set())
        if extra:
            raise RuleDataError(f"{path}: '{op}'에 허용되지 않는 키 {sorted(extra)}")
        fn = builders[op](op, node, path)
        if "review_if_true" in node:
            spec = node["review_if_true"]
            inner = fn
            code, detail = spec["code"], spec["detail"]
            def fn(env, inner=inner, code=code, detail=detail):
                value = inner(env)
                return ReviewNeeded(code, detail) if value is True else value
        return fn

    # --- 값 ---
    def _var(self, op, node, path):
        name = node["var"]
        if name not in _PROFILE_FIELDS:
            raise RuleDataError(f"{path}: 프로필에 없는 변수 '{name}'")
        self.used_vars.add(name)
        unknown = list(node.get("unknown_values", []))
        def f(env):
            v = getattr(env.profile, name)
            return None if unknown and v in unknown else v
        return f

    def _ctx(self, op, node, path):
        key = node["ctx"]
        if key not in CTX_KEYS:
            raise RuleDataError(f"{path}: 알 수 없는 컨텍스트 '{key}' (허용: {CTX_KEYS})")
        return lambda env: env.ctx[key]

    def _date(self, op, node, path):
        try:
            d = date.fromisoformat(node["date"])
        except (TypeError, ValueError):
            raise RuleDataError(f"{path}: 날짜 형식이 올바르지 않습니다: {node['date']!r}")
        return lambda env: d

    def _fn(self, op, node, path):
        name = node["fn"]
        if name not in FUNCTIONS:
            raise RuleDataError(f"{path}: 허용 목록에 없는 함수 '{name}' (허용: {sorted(FUNCTIONS)})")
        impl, arity = FUNCTIONS[name]
        self.used_vars.update(FUNCTION_READS.get(name, ()))    # 인자 말고 프로필을 직접 읽는 함수 — 조건 inputs에 남긴다
        self.depends.update(FUNCTION_DEPENDS.get(name, ()))    # 산정 대조용으로만
        args = [self.compile(a, f"{path}.args[{i}]") for i, a in enumerate(node.get("args", []))]
        if len(args) != arity:
            raise RuleDataError(f"{path}: 함수 '{name}'은 인자 {arity}개가 필요합니다")
        return lambda env: impl(env, *[a(env) for a in args])

    def _lookup(self, op, node, path):
        ref_id, size_node, ratio_node = node["lookup"]
        ref = load_reference(ref_id)
        size, ratio = self.compile(size_node, path + ".size"), self.compile(ratio_node, path + ".ratio")
        def f(env):
            vals, review = _operands([size(env), ratio(env)])
            if vals is None:
                return review if review is not None else None
            return ref.lookup(vals[0], vals[1])
        return f

    def _term(self, op, node, path):
        name = node["term"]
        if self.table_outputs is None or name not in self.table_outputs:
            raise RuleDataError(f"{path}: term '{name}'은 조건이 쓰는 결정표의 출력이 아닙니다")
        def f(env):
            if env.terms is None or isinstance(env.terms, _NoRow):
                return env.terms
            return env.terms[name]
        return f

    # --- 비교/결합 ---
    def _cmp(self, op, node, path):
        fn = {"eq": operator.eq, "ne": operator.ne, "lte": operator.le, "gte": operator.ge}[op]
        a_node, b_node = node[op]
        a, b = self.compile(a_node, path + ".0"), self.compile(b_node, path + ".1")
        def f(env):
            vals, review = _operands([a(env), b(env)])
            return review if vals is None and review is not None else (
                None if vals is None else fn(vals[0], vals[1]))
        return f

    def _in(self, op, node, path):
        a_node, options = node["in"]
        a = self.compile(a_node, path + ".0")
        if isinstance(a_node, dict) and a_node.get("var") in REGION_FIELDS:
            unknown = sorted(set(options) - region_names())
            if unknown:
                raise RuleDataError(f"{path}: 지역 표준 이름이 아닙니다 {unknown} (rules/reference/regions.json)")
        if isinstance(a_node, dict) and a_node.get("var") == CITY_FIELD:
            from cities import city_names
            unknown = sorted(set(options) - city_names())
            if unknown:
                raise RuleDataError(f"{path}: 시·군 정규 이름이 아닙니다 {unknown} (rules/reference/cities.json)")
        def f(env):
            vals, review = _operands([a(env)])
            return review if vals is None and review is not None else (
                None if vals is None else vals[0] in options)
        return f

    def _between(self, op, node, path):
        a_node, lo, hi = node["between"]
        a = self.compile(a_node, path + ".0")
        def f(env):
            vals, review = _operands([a(env)])
            return review if vals is None and review is not None else (
                None if vals is None else lo <= vals[0] <= hi)
        return f

    def _is(self, op, node, path):
        """정확 일치 판정 — None을 전파하지 않는다(None/False를 구분해야 할 때 사용). 항상 참/거짓."""
        a_node, literal = node["is"]
        a = self.compile(a_node, path + ".0")
        if isinstance(literal, (dict, list)):
            raise RuleDataError(f"{path}: is의 두 번째 인자는 null/불리언/숫자/문자열 상수여야 합니다")
        def f(env):
            v = a(env)
            if literal is None:
                return v is None
            return v is not None and type(v) is type(literal) and v == literal
        return f

    def _if(self, op, node, path):
        """조건 분기: 조건이 참이면 then, 거짓이면 else, 모르면(None) None."""
        cond_node, then_node, else_node = node["if"]
        cond = self.compile(cond_node, path + ".cond")
        then, other = self.compile(then_node, path + ".then"), self.compile(else_node, path + ".else")
        def f(env):
            c = _to_review(cond(env))
            if c is True:
                return then(env)
            if c is False:
                return other(env)
            return c            # None 또는 ReviewNeeded는 그대로 전파
        return f

    def _logic(self, op, node, path):
        children = [self.compile(c, f"{path}.{op}[{i}]") for i, c in enumerate(node[op])]
        combine = _combine_all if op == "all" else _combine_any
        return lambda env: combine([_to_review(c(env)) for c in children])


# ---------------------------------------------------------------------------
# 공고 파일 로드
# ---------------------------------------------------------------------------
def _source_ref(source: Dict[str, Any]) -> str:
    ref = f"공고문 p.{source['page']}"
    return f"{ref} {source['clause']}" if source.get("clause") else ref


def _build_track_group(doc: Dict[str, Any], tables: Dict[str, DecisionTable], ann: date,
                       where: str) -> RuleCondition:
    """C4: {"id", "field", "required", "source", "note", "tracks": [{"id", "label", "conditions": [...]}]}.
    트랙 중 하나 이상 충족하면 이 조건 충족(rule_engine.combine_tracks). check 대신 evaluate()가 트랙을 판정한다."""
    cid = doc.get("id")
    for key in ("id", "field", "required", "source", "note", "tracks"):
        if key not in doc:
            raise RuleDataError(f"{where}: 트랙 묶음에 '{key}'가 없습니다 (id={cid})")
    if "check" in doc:
        raise RuleDataError(f"{where}/{cid}: 트랙 묶음은 check를 가질 수 없습니다(트랙 조건이 판정한다)")
    if not doc["tracks"]:
        raise RuleDataError(f"{where}/{cid}: 트랙이 비어 있습니다")
    tracks, seen = [], set()
    for t in doc["tracks"]:
        if set(t) - {"id", "label", "conditions"} or not {"id", "label", "conditions"} <= set(t):
            raise RuleDataError(f"{where}/{cid}: 트랙은 id·label·conditions만 가집니다: {sorted(t)}")
        if t["id"] in seen:
            raise RuleDataError(f"{where}/{cid}: 트랙 id 중복 {t['id']}")
        seen.add(t["id"])
        conds = [_build_condition(c, tables, ann, f"{where}/{cid}/{t['id']}") for c in t["conditions"]]
        if len({c.rule_id for c in conds}) != len(conds):
            raise RuleDataError(f"{where}/{cid}/{t['id']}: 조건 ID 중복")
        if any(c.tracks for c in conds):
            raise RuleDataError(f"{where}/{cid}/{t['id']}: 트랙 안에 트랙을 둘 수 없습니다")
        tracks.append(Track(t["id"], t["label"], conds))
    inputs = frozenset().union(*(c.inputs for t in tracks for c in t.conditions))
    depends = frozenset().union(*(c.depends or c.inputs for t in tracks for c in t.conditions))

    def check(profile):
        raise RuleDataError(f"{cid}: 트랙 묶음은 evaluate()가 판정한다(단독 호출 불가)")

    return RuleCondition(cid, doc["field"], doc["required"], _source_ref(doc["source"]), check,
                         note=doc["note"], timing=doc.get("timing", "NOW"), inputs=inputs, tracks=tracks, depends=depends)


def _build_condition(doc: Dict[str, Any], tables: Dict[str, DecisionTable], ann: date,
                     where: str) -> RuleCondition:
    if "tracks" in doc:
        return _build_track_group(doc, tables, ann, where)
    cid = doc.get("id")
    for key in ("id", "field", "required", "source", "note", "check"):
        if key not in doc:
            raise RuleDataError(f"{where}: 조건에 '{key}'가 없습니다 (id={cid})")
    if not isinstance(doc["required"], bool):
        raise RuleDataError(f"{where}/{cid}: required는 true/false여야 합니다")
    if "page" not in doc["source"]:
        raise RuleDataError(f"{where}/{cid}: source.page가 없습니다")

    table: Optional[DecisionTable] = None
    if "table" in doc:
        if doc["table"] not in tables:
            raise RuleDataError(f"{where}/{cid}: 정의되지 않은 결정표 '{doc['table']}'")
        table = tables[doc["table"]]
    compiler = _Compiler(table.outputs if table else None)
    check_fn = compiler.compile(doc["check"], f"{where}/{cid}.check")
    inputs = frozenset(compiler.used_vars) | (table.used_vars if table else frozenset())
    depends = inputs | frozenset(compiler.depends) | (table.depends if table else frozenset())
    ctx = {"announcement_date": ann}
    detail = doc.get("reading_detail", f"{cid} 해석 불일치")

    def check(profile):
        if table is None:
            value = check_fn(_Env(profile, ctx))
        else:
            env = _Env(profile, ctx)
            values = table.inputs_of(env)
            base, *alternatives = table.readings
            base_row, env.terms = table.select(values, base)
            results = {base: check_fn(env)}
            for reading in alternatives:
                row, terms = table.select(values, reading)
                if row is base_row:
                    continue        # 기본 해석과 같은 행 → 해석이 갈리지 않는다
                results[reading] = check_fn(_Env(profile, ctx, terms))
            value = _resolve_readings(results, detail)
        value = _to_review(value)
        if not (value is None or isinstance(value, (bool, ReviewNeeded))):
            raise RuleDataError(f"{where}/{cid}: 조건식 결과가 참/거짓이 아닙니다: {value!r}")
        return value

    timing = doc.get("timing", "NOW")
    if timing not in TIMINGS:
        raise RuleDataError(f"{where}/{cid}: timing은 {TIMINGS} 중 하나여야 합니다: {timing!r}")
    return RuleCondition(cid, doc["field"], doc["required"], _source_ref(doc["source"]),
                         check, note=doc["note"], timing=timing, inputs=inputs, depends=depends)


def build_notice(doc: Dict[str, Any]) -> NoticeRuleSet:
    for key in ("notice_id", "title", "announcement_date", "review", "layers"):
        if key not in doc:
            raise RuleDataError(f"공고 파일에 '{key}'가 없습니다")
    status = doc["review"].get("status")
    if status not in REVIEW_STATUSES:
        raise RuleDataError(f"review.status는 {REVIEW_STATUSES} 중 하나여야 합니다: {status!r}")
    ann = date.fromisoformat(doc["announcement_date"])

    tables: Dict[str, DecisionTable] = {}
    for name, tdoc in doc.get("tables", {}).items():
        base = _Compiler()
        tables[name] = DecisionTable(name, tdoc, lambda n, p, c=base: c.compile(n, p))
        tables[name].used_vars = frozenset(base.used_vars)
        tables[name].depends = frozenset(base.depends)

    layers: Dict[str, LayerRuleSet] = {}
    for layer, ldoc in doc["layers"].items():
        # 주택형 변형 계층(C5): "기본계층(설명)" — 예: "신혼부부(주거약자용)", "주거약자(26A1/B1형)". 괄호 앞이 허용 계층이어야 한다.
        if layer.split("(")[0] not in LAYERS:
            raise RuleDataError(f"알 수 없는 계층 '{layer}' (허용: {LAYERS}, 또는 '허용계층(주택형)')")
        seen_ids = set()   # 조건 ID는 계층 안에서만 유일하면 된다(설명 계층이 계층 단위로 조회)
        conditions = []
        for cdoc in ldoc["conditions"]:
            cond = _build_condition(cdoc, tables, ann, f"{doc['notice_id']}/{layer}")
            if cond.rule_id in seen_ids:
                raise RuleDataError(f"조건 ID 중복: {cond.rule_id}")
            seen_ids.add(cond.rule_id)
            conditions.append(cond)
        layers[layer] = LayerRuleSet(layer, conditions)

    for i, u in enumerate(doc.get("unsupported_layers", [])):
        if set(u) - {"name", "page", "note"} or not {"name", "note"} <= set(u):
            raise RuleDataError(f"unsupported_layers[{i}]는 name·note(·page)만 가질 수 있습니다: {u!r}")
        if u["name"] in layers:
            raise RuleDataError(f"'{u['name']}'은 구현된 계층과 미지원 계층에 동시에 있습니다")
    if "issuer" in doc and doc["issuer"] not in ISSUERS:
        raise RuleDataError(f"issuer는 {ISSUERS} 중 하나여야 합니다: {doc['issuer']!r}")

    meta = {k: doc[k] for k in ("version", "valid_from", "supersedes", "source", "review",
                                "issuer", "program", "unsupported_layers", "notes") if k in doc}
    return NoticeRuleSet(notice_id=doc["notice_id"], title=doc["title"], announcement_date=ann,
                         layers=layers, meta=meta)


def notice_ids() -> List[str]:
    """rules/notices/에 있는 공고 ID 전부(N1, N2, …, N10 순 — 숫자 부분으로 정렬)."""
    ids = [p.stem for p in (RULES_DIR / "notices").glob("*.json")]
    return sorted(ids, key=lambda i: (i.rstrip("0123456789"), int(i[len(i.rstrip("0123456789")):] or 0)))


@lru_cache(maxsize=None)
def load_notice(notice_id: str) -> NoticeRuleSet:
    path = RULES_DIR / "notices" / f"{notice_id}.json"
    if not path.exists():
        raise RuleDataError(f"공고 규칙 파일이 없습니다: {path}")
    return build_notice(json.loads(path.read_text(encoding="utf-8")))
