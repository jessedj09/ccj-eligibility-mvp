# -*- coding: utf-8 -*-
"""
Eligibility Rule Engine — MVP0
==============================
역할: 저장된 사용자 프로필(HouseholdProfile) + 검증된 정책 조건(NoticeRuleSet)을 입력받아
     결정론적으로 ELIGIBLE / INELIGIBLE / NEEDS_INFO / NOT_OFFERED 를 판정한다.
     LLM은 여기 관여하지 않는다 — 이 파일은 순수 조건식 평가기다.

이 파일에 들어있는 3개 공고(N1 공릉, N2 관악봉천, N3 번동3)의 조건은
워크북 rules/reference_values/income_basis 시트를 그대로 코드로 옮긴 것이다.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional, Literal, List, Dict, Any

Verdict = Literal["ELIGIBLE", "INELIGIBLE", "NEEDS_INFO", "MANUAL_REVIEW", "NOT_OFFERED"]


# ---------------------------------------------------------------------------
# MANUAL_REVIEW — "사용자 정보 부족(NEEDS_INFO)"과 구분되는 "정책 해석 미확정" 상태.
# 사용자에게 정보를 더 받아도 해결되지 않고, 원문 재확인·사람 검토가 필요하다는 뜻이다.
# check 함수가 True/False/None 대신 ReviewNeeded를 반환하면 이 상태로 집계된다.
# ---------------------------------------------------------------------------
REVIEW_AMBIGUOUS_SOURCE = "AMBIGUOUS_SOURCE"            # 원문 표에 없는 조합이거나 해석이 갈림
REVIEW_SELF_REPORT_UNVERIFIED = "SELF_REPORT_UNVERIFIED"  # 자기신고로만 처리하는 세부요건에 의존
REVIEW_INPUT_INCONSISTENT = "INPUT_INCONSISTENT"        # 입력끼리 모순(가구원수 < 부부+자녀 등): 입력 확인 필요
REVIEW_CODES = frozenset({REVIEW_AMBIGUOUS_SOURCE, REVIEW_SELF_REPORT_UNVERIFIED, REVIEW_INPUT_INCONSISTENT})


@dataclass(frozen=True)
class ReviewNeeded:
    code: str
    detail: str


def resolve_interpretations(results: Dict[str, Any], detail: str):
    """같은 조건을 여러 해석으로 계산한 결과를 하나로 합친다.

    - 하나라도 None(정보 부족)이면 None.
    - 모든 해석이 같은 True/False로 일치하면 그 값(해석이 갈려도 결과가 같으면 확정).
    - 해석에 따라 True/False가 갈리면 ReviewNeeded(AMBIGUOUS_SOURCE).
    """
    values = list(results.values())
    if any(v is None for v in values):
        return None
    if all(v == values[0] for v in values):
        return values[0]
    shown = ", ".join(f"{name}={'충족' if v else '불충족'}" for name, v in results.items())
    return ReviewNeeded(REVIEW_AMBIGUOUS_SOURCE, f"{detail} [{shown}]")
Layer = Literal["대학생", "청년", "신혼부부", "한부모", "고령자", "산업단지근로자", "주거급여수급자", "지역전략산업종사자",
                "취업준비생", "신혼·신생아", "일반", "신혼부부Ⅰ", "신혼부부Ⅱ"]


# ---------------------------------------------------------------------------
# 0. 날짜 계산 헬퍼 — 혼인기간·자녀 연령·졸업(중퇴) 경과기간은 전부
#    "기준일로부터 정확히 N년 전 날짜(컷오프)와의 직접 비교"로 판정한다(MVP0.1 신규).
#    주의: "경과 연수 = (on.year - start.year), 생일 미도래시 -1" 같은 만 나이 floor
#    공식은 "N년 이내"(<=N년) 경계에서 최대 364일까지 오차가 생긴다(예: 2년+1일 경과를
#    '2년 이내'로 잘못 통과시킴) — 그래서 여기서는 쓰지 않는다.
# ---------------------------------------------------------------------------
def years_before(on: date, n_years: int) -> date:
    """on으로부터 정확히 n_years년 전 날짜(2/29 기준일은 2/28로 보정)."""
    try:
        return on.replace(year=on.year - n_years)
    except ValueError:
        return on.replace(year=on.year - n_years, day=28)


def marriage_cutoff(on: date) -> date:
    """'혼인기간 7년 이내' — 공고일 정확히 7년 전 날짜(당일 포함) 이후 혼인신고."""
    return years_before(on, 7)


def young_child_cutoff(on: date) -> date:
    """'6세 이하 자녀' — 만 6세 이하 = 아직 만 7세가 되지 않음 = 공고일 7년 전 날짜의 '다음 날' 이후 출생.
    N1 원문 리터럴(공고일 2026.7.29 → 혼인 2019.7.29 / 출생 2019.7.30)을 이 공식이 그대로
    재현한다(tests/test_mvp0_2_manual_review.py). 하루 차이는 원문의 특이값이 아니라 만 나이 정의다."""
    from datetime import timedelta
    return years_before(on, 7) + timedelta(days=1)


# 출생자녀 가산 기준일 — 3개 공고(N1 p.4, N2 p.5, N3 p.7) 모두 "'23.3.28. 이후 출산(입양·태아 포함)"이다.
# "이후"는 이 문서의 다른 컷오프(혼인 7년 '2019.7.29. 이후' 등)와 같이 당일 포함으로 읽는다.
CHILD_BONUS_CUTOFF = date(2023, 3, 28)
CHILD_BONUS_MAX = 2


def bonus_child_count(birth_dates: List[date], announcement_date: date) -> int:
    """출생자녀 가산 대상 자녀 수 (원문: N1 p.4/N2 p.5/N3 p.7 각주).

    기준일(2023.3.28.) 이후 출생(태아는 출산예정일)한 자녀가 1명이라도 있으면 기준일 이전에 출생한
    기존 미성년 자녀(공고일 기준 만 19세 미만)도 합산하고, 최대 2명까지 인정한다. 기준일 이후 출생
    자녀가 없으면 기존 미성년 자녀가 있어도 0명이다. (세대별 주민등록표 등재 자녀만 입력한다는 전제)
    """
    after = [d for d in birth_dates if d >= CHILD_BONUS_CUTOFF]
    if not after:
        return 0
    adult_line = years_before(announcement_date, 19)  # 이 날짜 이전 출생이면 공고일에 이미 만 19세 이상
    minor_before = [d for d in birth_dates if d < CHILD_BONUS_CUTOFF and d > adult_line]
    return min(CHILD_BONUS_MAX, len(after) + len(minor_before))


def is_within_years(event_date: date, on: date, n_years: int) -> bool:
    """event_date가 on 기준 최근 n_years년 이내(컷오프 이후, 컷오프 당일 포함)인지."""
    return event_date >= years_before(on, n_years)

# ---------------------------------------------------------------------------
# 1. reference_values — 도시근로자 가구원수별 가구당 월평균소득(2025년도 기준)은 코드가 아니라
#    rules/reference/income_standard.json이 유일한 원본이다(3개 공고문 전부 교차검증되어 일치).
# ---------------------------------------------------------------------------
def income_threshold(household_size: int, ratio_pct: int) -> Optional[int]:
    """가구원수·비율로 소득 상한액 조회. 표에 없는 조합이면 None(=확인불가)."""
    from rule_data import load_reference  # rule_data가 rule_engine을 import하므로 순환을 피해 지연 import
    return load_reference("income_standard").lookup(household_size, ratio_pct)


# ---------------------------------------------------------------------------
# 2. HouseholdProfile — 사용자 입력. house_head_status 등은 "등본 사실값"으로
#    그대로 받는다(Rule Engine이 추론하지 않는다 — income_basis 시트 결론).
# ---------------------------------------------------------------------------
@dataclass
class HouseholdProfile:
    profile_id: str
    age: Optional[int]                  # None = 모름(생년월일 미입력) → 나이 조건은 정보 부족(2026-12-05)
    marital_status: str                 # "미혼" / "혼인중" / "예비신혼" / "한부모"
    home_ownership: str                 # "무주택" / "주택보유"
    house_head_status: Optional[str] = None   # "세대주" / "세대원" / None(정보 없음 — 대학생 등 무관 계층 포함)
    household_size: int = 1             # 판정 대상 가구원수 (계층별로 산정 기준이 다름 — 호출부에서 맞춰 넣음)
    # monthly_income/total_assets는 "미입력(모름)"과 "실제 0원"을 구분하기 위해 Optional이다.
    # None이면 확인불가(NEEDS_INFO)로 처리되고, 0은 실제 무소득/무자산으로 처리된다.
    monthly_income: Optional[int] = None   # 판정 대상 소득 (세대 전체 또는 본인만 — 계층별로 다름)
    total_assets: Optional[int] = None
    car_value: Any = 0                  # int 또는 "확인불가"
    has_subscription_account: bool = False
    subscription_months: int = 0
    subscription_payment_count: int = 0
    has_child_under_2: bool = False
    dual_income: bool = False           # 맞벌이 여부(신혼부부 소득비율 분기용)
    young_child_count: int = 0          # 2023.3.28 이후 출생(태아포함) 자녀 수 — 소득·자산 가산기준용
    residence_region: Optional[str] = None    # 우선공급 배점용(예: "노원구", "서울시(노원구외)")
    residence_years: float = 0.0        # 우선공급 배점용 — 해당 지역 거주기간(년)

    # --- MVP0.1 신규 필드 ---
    is_social_rookie: Optional[bool] = None
    # 청년계층 ①-㉯(사회초년생) 해당 여부 — 소득활동기간 5년 이내 등 세부요건은 자기신고 사실로만
    # 처리하며 엔진이 세부 증빙(예술인 인증, 구직급여 수급 등)을 검증하지 않는다(지원 범위 밖).

    student_status: Optional[str] = None
    # 대학생계층 ①-㉮/㉯ 해당 상태: "재학중" / "입학예정" / "복학예정" / "취업준비생" / None(미확인)
    grad_or_dropout_date: Optional[date] = None
    # student_status == "취업준비생"일 때만 사용 — 대학 또는 고등학교 졸업·중퇴일

    marriage_date: Optional[date] = None
    # 신혼부부(혼인중)의 혼인신고일 — 혼인기간 7년 이내 요건 판정용(예비신혼부부는 이 요건 자체가 없음)
    has_children: Optional[bool] = None
    # 자녀(6세 이하 여부와 무관)가 있는지: True/False/None(모름). False면 "6세 이하 자녀 없음"이
    # 확정된다. 이 필드가 없으면 '자녀 없음'과 '아직 입력 안 함'을 구분할 수 없어 혼인 7년 초과
    # 신혼부부·한부모가 영원히 NEEDS_INFO에 머문다(MVP0.2에서 발견).
    children_birth_dates: Optional[List[date]] = None
    # 세대별 주민등록표에 등재된 미성년 자녀 전원의 생년월일(태아는 출산예정일). None=미입력,
    # []=자녀 없음 확정. 주어지면 has_children/youngest_child_birth_date를 여기서 파생하고
    # 출생자녀 가산 수도 공고별 기준일로 엔진이 직접 계산한다(young_child_count는 무시됨).
    # None이면 기존 입력(young_child_count, has_children, youngest_child_birth_date)을 그대로 쓴다.
    youngest_child_birth_date: Optional[date] = None
    # 막내 자녀 생년월일(태아 포함 시 예정일) — 신혼부부의 "6세 이하 자녀" 대체요건,
    # 한부모가족의 "6세 이하 자녀를 둔 자" 필수요건 판정용. young_child_count(출생자녀 가산용)와는
    # 별개 개념이다 — 가산은 2023.3.28 이후 출생아 수, 이 요건은 현재 6세 이하인지 여부다.

    # --- C2: 지역(순위 지역이 자격을 가르는 공고용). 값은 rules/reference/regions.json의 표준 이름,
    #     None = 모름, "해당없음" = 그런 장소가 없음(예: 소득이 없어 소득 근거지가 없음 → 그 경로는 불충족).
    residence_area: Optional[str] = None          # 본인 주민등록상 거주지
    school_area: Optional[str] = None             # 재학 중(또는 다음 학기 입·복학 예정)인 대학 캠퍼스 소재지
    income_base_area: Optional[str] = None        # 본인 소득 근거지(사업자등록증 소재지, 실제 근무지 증빙 시 근무지)
    spouse_residence_area: Optional[str] = None   # 배우자(예비신혼은 예비배우자) 거주지
    spouse_income_base_area: Optional[str] = None # 배우자(예비신혼은 예비배우자) 소득 근거지
    residence_city: Optional[str] = None          # 본인 거주 시·군·구(광역 단위 아래 — rules/reference/cities.json 정규 이름
                                                  # "경상북도 구미시"). 비수도권 시·군 거주 요건(영구임대 등)만 읽는다. A안 docs/15

    # --- C3: 행복주택 새 계층. None = 모름, "해당없음" = 해당하지 않음.
    industrial_workplace: Optional[str] = None
    # 산업단지근로자: "산업단지 입주기업" / "산업단지 교육·연구기관" / "경제자유구역 입주 중소기업"(입주예정 포함) / "해당없음"
    workplace_area: Optional[str] = None          # 그 근무처(산업단지·경제자유구역)의 소재지 — 지역 표준 이름
    industrial_affiliation: Optional[str] = None
    # "소속" / "비소속 1년 이상 근무(예정)" / "비소속 1년 미만" — 해당 기업에 소속되지 않고 근무하는 경우 1년 요건
    housing_benefit_status: Optional[str] = None  # 주거급여수급자: "수급자" / "수급권자" / "해당없음"
    regional_industry_type: Optional[str] = None
    # 지역전략산업종사자(부천): "콘텐츠산업 종사자" / "전문예술법인·단체 종사자" / "등록 예술인" / "부천시 추천자" / "해당없음"

    # --- C4: 매입임대·든든전세(순위·유형 트랙). None = 모름.
    welfare_status: Optional[str] = None
    # 신청자(가구) 복지 자격: "생계·의료·주거급여 수급자" / "교육급여만 수급" / "차상위계층" / "해당없음"
    parent_welfare_status: Optional[str] = None   # 부모의 복지 자격(같은 선택지) — 청년매입임대 1순위
    registered_with_parents: Optional[bool] = None  # 부모와 같은 주민등록표에 등재돼 있는지
    is_supported_single_parent: Optional[bool] = None
    # 「한부모가족 지원법 시행규칙」 제3조의 지원대상 한부모가족(본인 이름으로 한부모가족 증명서 발급 가능)인지
    is_employed: Optional[bool] = None            # 현재 취업 중인지(청년매입임대 취업준비생 = 미취업)
    parents_count: Optional[int] = None           # 소득·자산 검증대상 부모 수(0~2) — 청년매입임대 2순위 가구원수 = 본인+부모
    parents_monthly_income: Optional[int] = None  # 부모 월평균소득 합계
    parents_total_assets: Optional[int] = None    # 부모 총자산 합계
    parents_car_value: Optional[int] = None       # 부모가 보유한 자동차 중 가장 높은 차량가액(없으면 0)

    # --- C5: 주거약자용 주택. 65세 이상(고령자)은 age로 판정하므로 여기에는 넣지 않는다.
    housing_weak_type: Optional[str] = None
    # 신청자 본인: "장애인" / "국가유공자(상이 1~7급)" / "보훈보상대상자(상이 1~7급)" / "5·18민주화운동부상자(장해 1~14급)" /
    # "고엽제후유의증환자(경도 이상)" / "국가유공자에 준하는 군경(상이 1~7급)" / "해당없음"
    owned_home_in_5y: Optional[bool] = None
    # --- C5c: 장기전세 우선공급(서울시 매입형). 증빙으로 확인되는 사실 — None = 모름.
    disabled_spouse_qualifies: Optional[bool] = None
    # 배우자가 지적장애인·정신장애인 또는 장애의 정도가 심한 뇌병변장애인(장애인 우선공급은 그 배우자도 포함)
    supports_elderly_parent_1y: Optional[bool] = None
    # 만 65세 이상 직계존속(배우자의 직계존속 포함)을 같은 세대별 주민등록표에서 1년 이상 부양, 피부양자·그 배우자도 무주택
    veteran_priority_notified: Optional[bool] = None
    # 국가보훈부가 장기전세 우선공급 대상자로 선정·통보한 국가유공자 등(유족 포함)
    # --- G2: 영구임대 입주자격(「공공주택 특별법 시행규칙」 별표3). None = 모름.
    livelihood_medical_recipient: Optional[bool] = None   # 가목: 생계급여 또는 의료급여 수급자(주거·교육급여만은 아님)
    merit_person: Optional[bool] = None
    # 나목: 국가유공자·보훈보상대상자·5·18민주유공자·특수임무유공자(또는 그 유족)·참전유공자
    north_korean_defector: Optional[bool] = None          # 마목: 북한이탈주민
    comfort_women_victim: Optional[bool] = None           # 다목: 일본군위안부 피해자(성평등가족부 등록) — 2026-12-03 추가
    child_facility_leaver: Optional[bool] = None          # 아목: 아동복지시설 퇴소자로 시설장 추천
    supports_elderly_parent: Optional[bool] = None
    # 사목: 만 65세 이상 직계존속(배우자 직계존속 포함)을 같은 세대별 주민등록표에서 부양(기간 무관)
    # G4(공공임대 10년·분양전환): 「주택공급에 관한 규칙」 제54조 재당첨 제한 기간 중인지(본인·세대원이 과거 분양주택·분양전환
    # 공공임대 등에 당첨되어 제한 기간이 남음). None = 모름. 없어야(False) 충족
    rewin_restricted: Optional[bool] = None
    # G3(분양): 본인·세대원이 과거에 특별공급(신혼희망타운·신혼부부·생애최초·다자녀·노부모부양 등, 옛 3자녀·노부모 우선공급
    # 포함)을 받은 적이 있는지. 특별공급은 1회 한정 — 없어야(False) 충족. None = 모름
    past_special_supply: Optional[bool] = None
    # G3(LH 공공분양): 부동산(건물+토지) 가액 합계(세대, 원), 생애최초(세대 전원 과거 주택 소유 사실 / 청약 저축액(선납금 포함) /
    # 신청자 본인 5년 이상 소득세 납부), 노부모부양(65세 이상 직계존속 3년 이상 같은 등본 부양). None = 모름
    real_estate_value: Optional[int] = None
    household_ever_owned_home: Optional[bool] = None
    subscription_deposit: Optional[int] = None
    income_tax_5y: Optional[bool] = None
    supports_elderly_parent_3y: Optional[bool] = None
    # G3(SH 토지임대부 분양): 청년 본인이 과거 주택을 소유한 적 있는지 / 투기과열지구 1순위 — 세대 전원 과거 5년 안에 다른 주택에 당첨된
    # 적 있는지. None = 모름. 둘 다 없어야(False) 충족
    self_ever_owned_home: Optional[bool] = None
    # 통합공공임대 일자리연계형(2026-11-09): 그 공고의 직업기준(지자체·기관이 인정하는 지역전략산업 종사자 등)을 충족하는지 /
    # 근로소득 또는 사업소득이 있는지(직업기준이 '사업·근로소득자'인 공고). None = 모름
    job_criterion_met: Optional[bool] = None
    has_earned_income: Optional[bool] = None
    household_won_5y: Optional[bool] = None
    # C5b(SH 장기전세2): 신청자·배우자(예비배우자)가 공고일 기준 최근 5년 안에 주택을 소유한 적이 있는지 — 없어야(False) 충족

    def __post_init__(self):
        if self.children_birth_dates is not None:
            self.has_children = len(self.children_birth_dates) > 0
            self.youngest_child_birth_date = (
                max(self.children_birth_dates) if self.children_birth_dates else None)


# ---------------------------------------------------------------------------
# 3. RuleCondition — rules 시트 한 행에 대응
# ---------------------------------------------------------------------------
@dataclass
class RuleCondition:
    rule_id: str
    field: str
    required: bool
    source_ref: str
    check: Any        # callable(profile) -> True/False/None(확인불가)/ReviewNeeded
    note: str = ""
    timing: str = "NOW"   # "NOW": 지금 충족해야 함 / "BEFORE_MOVE_IN": 입주 전까지 이행(현재 자격과 구분)
    inputs: frozenset = frozenset()   # 이 조건이 읽는 프로필 필드(화면이 필요한 질문만 묻는 데 쓴다)
    tracks: Optional[List["Track"]] = None
    # inputs + 규칙 함수·결정표가 프로필에서 직접 읽는 칸(예: 출생자녀 가산 → children_birth_dates). 판정·질문·양식은 쓰지 않고
    # 산정 문장 대조(grading._failed_inputs)만 — 질문·설명은 inputs 그대로 두려고 따로 둔다(검토 12-14). 비면 inputs만.
    depends: frozenset = frozenset()
    # C4: 순위·유형 묶음. 값이 있으면 이 조건은 "트랙 중 하나 이상 충족"이다 — 트랙마다 조건 목록을 따로 판정하고
    # any와 같은 우선순위(충족 > 수동 확인 > 정보 부족 > 불충족)로 합친다. 트랙별 결과는 EvaluationResult.tracks.


@dataclass
class Track:
    """순위·유형 하나(예: 청년매입임대 2순위 = 본인+부모 소득·자산). 조건이 모두 충족되면 그 트랙 충족."""
    track_id: str
    label: str
    conditions: List[RuleCondition]


@dataclass
class LayerRuleSet:
    layer: Layer
    conditions: List[RuleCondition]

    @property
    def inputs(self) -> frozenset:
        """이 계층의 조건들이 읽는 프로필 필드 전체."""
        return frozenset().union(*(c.inputs for c in self.conditions))


@dataclass
class NoticeRuleSet:
    notice_id: str
    title: str
    announcement_date: Optional[date] = None   # 입주자모집공고일 — 혼인기간/자녀연령/졸업경과 계산 기준일
    layers: Dict[Layer, LayerRuleSet] = field(default_factory=dict)
    meta: Dict[str, Any] = field(default_factory=dict)   # 버전·출처 문서·검수 상태 등(데이터 파일에서 로드)


# ---------------------------------------------------------------------------
# 4. 판정 엔진
# ---------------------------------------------------------------------------
@dataclass
class EvaluationResult:
    profile_id: str
    notice_id: str
    layer: Layer
    verdict: Verdict
    score: Optional[float]
    matched: List[str]
    failed: List[str]
    unknown: List[str]
    notes: List[str]
    review: List[str] = field(default_factory=list)              # 정책 해석 미확정 조건 rule_id
    review_reasons: Dict[str, ReviewNeeded] = field(default_factory=dict)
    tracks: Dict[str, "EvaluationResult"] = field(default_factory=dict)   # 트랙 id -> 그 트랙만의 판정(C4)
    # 정보 부족 조건 id -> 그 조건을 가른 항목(맞벌이 모름·소득 범위로 경우를 나눠 판정했을 때만 — src/income_range.combine).
    # 추가 질문은 그 조건의 입력 전부가 아니라 이 항목만 묻는다(matcher.missing_fields). 엔진 evaluate()는 채우지 않는다.
    split: Dict[str, List[str]] = field(default_factory=dict)

    @property
    def eligible_tracks(self) -> List[str]:
        return [tid for tid, r in self.tracks.items() if r.verdict == "ELIGIBLE"]


def evaluate(profile: HouseholdProfile, notice: NoticeRuleSet, layer: Layer) -> EvaluationResult:
    if layer not in notice.layers:
        return EvaluationResult(
            profile.profile_id, notice.notice_id, layer,
            verdict="NOT_OFFERED", score=None,
            matched=[], failed=[], unknown=[],
            notes=[f"{notice.title}에는 '{layer}' 계층 자체가 공급되지 않음"],
        )

    ruleset = notice.layers[layer]
    track_results: Dict[str, EvaluationResult] = {}
    result = _judge(profile, notice, layer, ruleset.conditions, track_results)
    result.tracks = track_results
    return result


def combine_tracks(subs):
    """트랙 결과를 하나의 조건 값으로: 하나라도 충족이면 True, 아니면 수동 확인 > 정보 부족 > 불충족."""
    verdicts = [r.verdict for r in subs.values()]
    if "ELIGIBLE" in verdicts:
        return True
    for tid, r in subs.items():
        if r.verdict == "MANUAL_REVIEW":
            first = next(iter(r.review_reasons.values()))
            return ReviewNeeded(first.code, f"[{tid}] {first.detail}")
    if "NEEDS_INFO" in verdicts:
        return None
    return False


def _judge(profile, notice, layer, conditions, track_results) -> "EvaluationResult":
    matched, failed, unknown, review = [], [], [], []
    review_reasons: Dict[str, ReviewNeeded] = {}

    for cond in conditions:
        if not cond.required:
            continue  # 가점/배점 항목은 verdict에 영향 없음 (score도 별도 관리)
        if cond.tracks:
            subs = {t.track_id: _judge(profile, notice, layer, t.conditions, {}) for t in cond.tracks}
            track_results.update(subs)
            result = combine_tracks(subs)
        else:
            result = cond.check(profile)
        if isinstance(result, ReviewNeeded):
            review.append(cond.rule_id)
            review_reasons[cond.rule_id] = result
        elif result is True:
            matched.append(cond.rule_id)
        elif result is False:
            failed.append(cond.rule_id)
        else:  # None = 확인 불가
            unknown.append(cond.rule_id)

    total_required = len(matched) + len(failed) + len(unknown) + len(review)
    score = round(len(matched) / total_required * 100, 1) if total_required else None

    # 우선순위: 확정 불충족 > 정책 해석 미확정 > 정보 부족 > 충족.
    # 해석 미확정이 남아 있으면 사용자가 정보를 더 입력해도 최종 확정이 안 되므로
    # 정보 부족(NEEDS_INFO)보다 먼저 알린다(정보 부족 조건은 unknown 목록에 그대로 남는다).
    if failed:
        verdict: Verdict = "INELIGIBLE"
    elif review:
        verdict = "MANUAL_REVIEW"
    elif unknown:
        verdict = "NEEDS_INFO"
    else:
        verdict = "ELIGIBLE"

    return EvaluationResult(
        profile.profile_id, notice.notice_id, layer, verdict, score,
        matched, failed, unknown, notes=[],
        review=review, review_reasons=review_reasons,
    )


# ---------------------------------------------------------------------------
# 5. 입력 검증 — evaluate() 진입 전에 자료형·범위·모순을 걸러낸다.
#    (MVP0.1: "엔진에 소득 None을 전달하면 예외가 발생하는 문제" 등 방지)
#    반환값이 비어있지 않으면 evaluate()를 호출하지 말고 이 오류를 그대로 사용자에게 보여준다.
# ---------------------------------------------------------------------------
def validate_profile(profile: HouseholdProfile) -> List[str]:
    errors: List[str] = []

    if profile.age is not None and not (0 <= profile.age <= 120):
        errors.append("나이는 0~120 사이여야 합니다.")
    if profile.household_size < 1:
        errors.append("가구원수는 1 이상이어야 합니다.")
    if profile.monthly_income is not None and profile.monthly_income < 0:
        errors.append("월소득은 음수일 수 없습니다.")
    if profile.total_assets is not None and profile.total_assets < 0:
        errors.append("총자산은 음수일 수 없습니다.")
    if isinstance(profile.car_value, (int, float)) and profile.car_value < 0:
        errors.append("자동차가액은 음수일 수 없습니다.")
    if profile.young_child_count < 0:
        errors.append("출생자녀 수는 음수일 수 없습니다.")

    today = date.today()
    if profile.marriage_date is not None and profile.marriage_date > today:
        errors.append("혼인일이 미래 날짜입니다.")
    # 자녀 생년월일은 태아(출산예정일)를 포함하므로 미래 날짜를 허용하되 임신 기간을 넘는 날짜는 오류.
    latest_due = today + timedelta(days=300)
    child_dates = list(profile.children_birth_dates or [])
    if profile.youngest_child_birth_date is not None:
        child_dates.append(profile.youngest_child_birth_date)
    if any(d > latest_due for d in child_dates):
        errors.append("자녀 생년월일(출산예정일)이 너무 먼 미래입니다.")
    if profile.grad_or_dropout_date is not None and profile.grad_or_dropout_date > today:
        errors.append("졸업/중퇴일이 미래 날짜입니다.")

    if profile.has_children is False and (
            profile.youngest_child_birth_date is not None or profile.young_child_count > 0):
        errors.append("자녀가 없다고 입력했는데 자녀 생년월일 또는 출생자녀 가산 수가 입력되어 있습니다.")
    from rule_data import REGION_FIELDS, REGION_NONE, region_names  # 순환 import 회피(지연 import)
    for name in REGION_FIELDS:
        value = getattr(profile, name)
        if value is not None and value != REGION_NONE and value not in region_names():
            errors.append(f"지역 값이 표준 이름이 아닙니다: {name}={value!r}")
    if profile.residence_city is not None:
        from cities import city_names
        if profile.residence_city not in city_names():
            errors.append(f"거주 시·군 값이 표준 이름이 아닙니다: residence_city={profile.residence_city!r}")
    if profile.house_head_status not in (None, "세대주", "세대원"):
        errors.append("세대주/세대원 값이 올바르지 않습니다.")

    return errors
