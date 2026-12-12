# -*- coding: utf-8 -*-
"""form_spec.py — 공고·계층 하나를 판정할 때 묻는 입력 양식(④-4). 판정 로직 없음.

    form_for(notice, layer) → {"fields": [...], "notes": [...], ...}   # 판정 API GET /form이 그대로 내려준다

화면(Next.js 공개 화면·Streamlit)은 이 정의대로 그리기만 한다 — 어떤 항목을 언제 묻는지는 여기 한 곳에 둔다.
- 늘 묻는 항목(나이·혼인·주택·가구원수·소득·자산·자동차·자녀 등) + **그 계층의 조건이 읽는 항목만**(계층 inputs).
- 항목 하나 = {name(HouseholdProfile 필드), label, type, options?, help?, section, show_if?, scope?}.
  type: age(생년월일 또는 만 나이 — 생년월일은 API가 공고일 기준으로 계산) / select / tri(예·아니오·모름) / bool / int /
  amount(원, 모름 가능) / car(원 또는 확인불가) / date / children(생년월일 목록) / region(지역 표준 이름).
  select·tri·region·amount의 '모름'은 null로 보낸다. show_if: {"field": 다른 항목, "in": [값…]} — 그 값일 때만 묻는다.
  scope: 이 계층에서 그 항목을 읽는 조건의 설명(같은 '주택 소유'라도 대학생은 본인, 신혼부부는 세대 전원).
  options_by: {"field": 다른 항목, "groups": {그 항목 값: [선택지…]}} — 그 항목 값의 묶음만 보인다(거주 시·군 — 거주지 시·도로).
  ask_only: true면 처음 입력 화면에는 그리지 않고 흥신소 추가 질문으로만 묻는다(거주 시·군, 2026-12-06 사용자 결정 (가)).
- 응답의 region_aliases: 예전 지역 이름 → 지금 이름('광주광역시' → '전남광주통합특별시') — 브라우저 저장값·불러온 파일을 바꿔 보여 준다.
"""
from typing import Dict, List

from rule_data import CITY_FIELD, REGION_NONE, region_aliases, region_groups

UNKNOWN = "모름"
MARITAL = ["미혼", "혼인중", "예비신혼", "한부모"]
STUDENT = ["재학중", "입학예정", "복학예정", "취업준비생"]

HOUSEHOLD_HELP = ("신혼부부는 부부 2인 이상입니다. 예비신혼부부는 신청자 본인과 예비배우자, 공고일 기준 동일 세대에 등재된 "
                  "직계존속·비속을 포함한 '혼인으로 구성될 세대' 기준이며 2인 이상입니다. 한부모는 본인과 자녀를 포함합니다.")
# 입력란 아래 help는 한 줄(40자 안팎), 나머지는 '자세히'(detail)로 접는다(2026-12-10 베타 UX A단계 — "총자산 설명이 너무 길어 다 읽지
# 못함"). 문구만 옮겼다: 판정·항목·순서 불변. HOUSEHOLD_HELP·OWNERSHIP_EXCEPTIONS·ASSET_EXCLUSIONS는 판정자 문맥(judge_context.basis —
# API 판정자에게 보내는 판정 틀 설명)도 읽으므로 이름·내용을 그대로 두고, 입력란에는 짧은 문구(HOUSEHOLD_SHORT 등)를 쓴다.
HOUSEHOLD_SHORT = "본인·배우자·같은 등본의 직계가족 수(태아 포함)"   # '세대 인원'은 등본 인원(형제자매 포함)으로 읽혀 기준이 올라감(검토·사용자 승인 12-10)
CHILD_HELP = "출생자녀 가산은 공고문 기준대로 자동 계산합니다."
CHILD_DETAIL = (
    "2023.3.28. 이후 출생(입양·태아 포함) 자녀가 1명이라도 있으면 그 이전에 태어난 기존 미성년 자녀도 합산해 최대 2명입니다.",
    "이후 출생 자녀가 없으면 0명입니다.",
    "가산 기준일 이후 출생 여부와 미성년 여부는 선택한 공고의 공고일로 판단합니다.",
)
SUBSCRIPTION_HELP = "주택청약종합저축·청약저축 모두 해당돼요. 공고일 기준으로 봐요."   # 흥신소·재판소 같은 문장(12-13 사용자 결정)
REGION_HELP = "주민등록상 사는 곳(경기는 시·군까지)을 고르세요."     # 거주지 칸에만(대학·근무처 칸은 라벨이 설명)
REGION_DETAIL = ("'해당없음'은 그런 곳이 없다는 뜻입니다(예: 소득이 없어 소득 근거지가 없음, 대학생이 아님).",)
# 전국 공통 예외(2026-11-16 사용자 결정 (i) — 피드백 세션 전달): 공고문의 이 문장들은 조항 장부에서 '무관'(OWNERSHIP_EXCEPTION·정의)으로
# 두는 대신 입력할 때 알려 준다. 모르고 그대로 입력하면 틀린 '지원 불가'가 나올 수 있어서(예: 종중 토지를 총자산에 넣음).
# 목록은 장부 범주와 짝(tests/test_form_exceptions.py가 대조) — 장부에 예외를 더하면 여기에도 더할 것.
OWNERSHIP_EXCEPTIONS = (
    ("선착순의방법으로공급받아", "청약 미달로 선착순 공급된 주택·분양권을 처음 취득한 경우"),
    ("주택으로보지않", "주택공급규칙 시행일('18.12.11.) 전 모집공고 주택의 분양권 등 공고문이 '주택으로 보지 않는다'고 한 분양권"),
    ("도시지역이아닌지역또는면의행정구역", "도시지역이 아닌 지역 또는 면 행정구역의 주택(공고문의 요건을 갖춘 경우)"),
    ("경매또는공매로매수", "보증금을 돌려받지 못한 임차인이 경매·공매로 매수한 그 임차주택(공고문의 가격·면적 이하)"),
    ("임차인으로서거주하던임차주택", "살던 임차주택을 생애최초로 취득한 경우(공고문의 기간·가격·면적 이하)"),
    ("20m2이하의주택", "전용 20㎡ 이하 주택 1호(1세대)"),
    ("60세이상의직계존속", "60세 이상 직계존속이 소유한 주택"),
)
ASSET_EXCLUSIONS = (
    ("종중소유토지", "종중 소유 토지(건축물 포함)·문화재(국가유산)가 건립된 토지 등 사용·처분이 금지되거나 현저히 제한된 부동산(신청자가 입증)"),
    ("공공용지로사용", "공부상 도로·구거·하천 등 공공용지로 쓰이는 땅"),
    ("농지원부", "농지원부(농지대장)에 같은 농업인·소유자로 등재된 농지"),
    ("초지로서소유자", "축산업 허가를 받은 소유자의 사업장 주소 초지"),
    ("산지로서소유자", "소유자와 농업확인서상 농업인이 같은 산지"),
)
OWNERSHIP_HELP = "집 지분·분양권도 '주택보유'입니다. 무주택으로 보는 예외는 '자세히'."
OWNERSHIP_DETAIL = ("아래 경우는 공고문에서 '주택을 소유하지 않은 것'으로 보기도 합니다 — 가진 주택이 이것뿐이고 신청할 공고문에 같은 "
                    "규정이 있으면 '무주택'을 고르세요: " + " · ".join(t for _, t in OWNERSHIP_EXCEPTIONS) +
                    ". 단, 그 주택과 부속토지는 총자산에는 넣습니다.")
ASSETS_HELP = "부동산·자동차 등 재산 가액입니다(공고마다 금융자산·부채 포함 여부 다름)."
ASSET_EXCLUSION_DETAIL = ("부동산은 건물+토지입니다. 다음 부동산은 빼고 입력하세요: " +
                          " · ".join(t for _, t in ASSET_EXCLUSIONS) + ".",
                          "'주택으로 보지 않는' 주택이라도 그 주택과 부속토지는 넣습니다.")
# 입력 도움말 '자세히'(2026-12-02 사용자 승인 초안 B-2, 피드백 세션 전달) — 공고 전체 훑기 측정(실공고 4건, 274줄 중 전국 공통 266)에서
# 공고마다 되풀이되는 산정 규정을 기존 입력란 아래 접힌 목록으로 알린다(질문 수 불변). 판정에는 쓰지 않는다 — 사용자가 맞게 입력하도록.
HOME_DETAIL = (
    "이것도 '주택보유'입니다: 집의 일부 지분만 가진 경우, 상가주택처럼 집이 섞인 건물, 아파트 분양권·입주권.",
    "여럿이 함께 상속받은 집은 지분이 아무리 작아도 지분을 가진 사람 모두 '주택보유'입니다.",
    "공고문에 같은 내용이 있으면 '무주택'으로 볼 수 있는 경우: 상속받은 집 지분을 부적격 통보 후 3개월 안에 판 경우 · "
    "사업자가 팔려고 지은 집이나 직원 숙소로 지은 집 · 사람이 살 수 없는 폐가, 없어진 집, 집이 아닌 용도로 쓰는 건물 · "
    "무허가 건물 · 상속·증여로 받은 분양권.",
    OWNERSHIP_DETAIL,
    "기준일은 공고가 나온 날(입주자모집공고일)입니다.",
)
HOUSEHOLD_DETAIL = (
    "신혼부부는 부부 2인 이상, 한부모는 본인과 자녀를 포함합니다.",
    "예비신혼부부는 본인·예비배우자와 공고일 기준 같은 세대에 등재된 직계존속·비속을 포함한 '혼인으로 구성될 세대' 기준이며 "
    "2인 이상입니다.",
    "넣는 사람: 본인, 배우자(따로 살아 등본이 달라도), 같은 등본의 부모·조부모(배우자 쪽 포함), 같은 등본의 자녀·손자녀와 "
    "그 배우자(며느리·사위), 배 속의 태아.",
    "배우자가 등본을 따로 두고 있으면, 그 등본에 있는 배우자의 부모·조부모와 두 사람의 자녀도 넣습니다"
    "(배우자가 전에 낳은 자녀는 신청자 등본에 있을 때만).",
    "외국인 배우자·외국인 가족도 넣습니다.",
    "넣지 않는 사람: 형제자매(같은 등본이어도), 실종선고 절차 중인 사람, 가출·행방불명 신고 후 1개월이 지난 사람, "
    "따로 산다고 시·군·구청이 확인한 사람.",
)
CAR_DETAIL = (
    "영업용이 아닌 승용차만 넣습니다. 여러 대면 가장 비싼 한 대 값만 넣으세요.",
    "빼는 차: 장애인 사용 자동차, 상이 국가유공자의 보철용 차.",
    "전기차 같은 저공해차를 보조금 받고 샀다면 보조금을 뺀 값입니다.",
    "총자산에는 승합차·화물차·오토바이까지 세대의 차 값을 모두 더합니다.",
)
ASSET_DETAIL = (
    *ASSET_EXCLUSION_DETAIL,
    "땅은 면적 × 개별공시지가, 건물은 공시가격(없으면 시가표준액)으로 계산합니다.",
    "입출금 통장은 최근 3개월 평균 잔액, 예금·적금은 지금 잔액입니다.",
    "주식·펀드는 시세, 보험은 지금 해지하면 받을 돈, 연금저축은 잔액입니다.",
    "내가 맡긴 전세·월세 보증금도 자산에 넣습니다.",
    "빚은 공고가 '부채를 뺀다'고 할 때만 뺍니다: 은행 등 금융회사·공공기관·공제회·서민금융진흥원 대출, 법원이 확인한 빚, "
    "세입자에게 받은 보증금(그 집 값까지). 마이너스통장·카드 연체는 빼지 않는 공고가 있습니다.",
)
SINGLE_PARENT_DETAIL = ("한부모는 자녀와 같은 등본에 있어야 합니다. 혼인신고 없이 함께 사는 배우자(사실혼)가 있으면 한부모가 아닙니다.",)
STUDENT_DETAIL = ("방송통신대 같은 원격대학, 사내대학, 대학원은 여기서 말하는 대학이 아닙니다.",
                  "입학·복학 예정이면 공고일 현재 합격하거나 복학이 정해져 있어야 합니다.")
ROOKIE_DETAIL = ("예술활동증명을 받은 예술인도 사회초년생이 될 수 있습니다.",)
EXTRA_HELP = "모르면 '모름'으로 두세요. 그 공고는 결과에서 따로 안내합니다."

REGION_LABELS = {
    "residence_area": "본인 거주지(주민등록상)",
    "school_area": "재학 중(또는 다음 학기 입·복학 예정)인 대학 캠퍼스 소재지",
    "income_base_area": "본인 소득 근거지(사업자등록증 소재지, 실제 근무지 증빙 시 근무지)",
    "spouse_residence_area": "배우자(예비신혼은 예비배우자) 거주지",
    "spouse_income_base_area": "배우자(예비신혼은 예비배우자) 소득 근거지",
    "workplace_area": "근무처(산업단지·경제자유구역) 소재지",
}
# 계층 전용 선택 항목(C3: 산업단지근로자·주거급여수급자·지역전략산업종사자·주거약자)
CHOICE_FIELDS = {
    "industrial_workplace": ("근무처 유형(입주예정 포함)",
                             ["산업단지 입주기업", "산업단지 교육·연구기관", "경제자유구역 입주 중소기업", "해당없음"]),
    "industrial_affiliation": ("그 근무처 소속 여부",
                               ["소속", "비소속 1년 이상 근무(예정)", "비소속 1년 미만"]),
    "housing_benefit_status": ("주거급여(「주거급여법」) 수급 여부", ["수급자", "수급권자", "해당없음"]),
    "regional_industry_type": ("지역전략산업종사자 유형(부천)",
                               ["콘텐츠산업 종사자", "전문예술법인·단체 종사자", "등록 예술인", "부천시 추천자", "해당없음"]),
    "housing_weak_type": ("주거약자 유형(신청자 본인) — 65세 이상은 나이로 판단",
                          ["장애인", "국가유공자(상이 1~7급)", "보훈보상대상자(상이 1~7급)", "5·18민주화운동부상자(장해 1~14급)",
                           "고엽제후유의증환자(경도 이상)", "국가유공자에 준하는 군경(상이 1~7급)", "해당없음"]),
}
REGIONAL_INDUSTRY_NOTE = "콘텐츠산업 종사자·부천시 추천자는 부천시가 확인해 '수동 확인'으로 표시됩니다."
# C4(매입임대 등): 복지 자격·부모 정보·취업 여부 — 순위·유형 판정에 쓰는 항목
WELFARE_OPTIONS = ["생계·의료·주거급여 수급자", "교육급여만 수급", "차상위계층", "해당없음"]
C4_CHOICES = {
    "welfare_status": ("본인(가구) 복지 자격", WELFARE_OPTIONS),
    "parent_welfare_status": ("부모의 복지 자격", WELFARE_OPTIONS),
}
C4_BOOLS = {
    "is_supported_single_parent": "지원대상 한부모가족(본인 이름으로 한부모가족 증명서 발급 가능)",
    "registered_with_parents": "부모와 같은 주민등록표에 등재돼 있음",
    "is_employed": "현재 취업 중",
    "owned_home_in_5y": "신청자·배우자(예비배우자)가 공고일 기준 최근 5년 안에 주택을 소유한 적 있음",
    "disabled_spouse_qualifies": "배우자가 지적·정신장애인 또는 장애 정도가 심한 뇌병변장애인",
    "supports_elderly_parent_1y": "만 65세 이상 부모(배우자 부모 포함)를 같은 등본에서 1년 이상 부양 — 부모와 그 배우자도 무주택",
    "veteran_priority_notified": "국가보훈부로부터 장기전세 우선공급 대상자로 통보받음(국가유공자·유족 등)",
    "livelihood_medical_recipient": "생계급여 또는 의료급여 수급자(본인 또는 세대) — 주거·교육급여만 받으면 '아니오'",
    "merit_person": "국가유공자·보훈보상대상자·5·18민주유공자·특수임무유공자(또는 그 유족)·참전유공자",
    "north_korean_defector": "북한이탈주민",
    "comfort_women_victim": "일본군위안부 피해자로 등록되어 있음",
    "child_facility_leaver": "아동복지시설에서 퇴소하며 시설장 추천을 받음",
    "supports_elderly_parent": "만 65세 이상 부모(배우자 부모 포함)를 같은 등본에서 부양(기간 무관)",
    "rewin_restricted": "재당첨 제한 기간 중(본인·세대원이 과거 분양주택·분양전환 공공임대 등에 당첨되어 제한 기간이 남음)",
    "past_special_supply": "본인·세대원이 과거에 특별공급(신혼희망타운·신혼부부·생애최초·다자녀·노부모부양 등)을 받은 적 있음",
    "household_ever_owned_home": "세대 전원 중 과거에 주택을 소유한 적 있는 사람이 있음(배우자의 혼인 전 소유·처분 포함)",
    "income_tax_5y": "신청자 본인이 5년 이상 소득세(근로·사업소득)를 냈음(현재 근로자·자영업자이거나 과거 1년 안에 납부)",
    "supports_elderly_parent_3y": "만 65세 이상 부모(배우자 부모 포함)를 같은 등본에서 3년 이상 계속 부양",
    "self_ever_owned_home": "신청자 본인이 과거에 주택을 소유한 적 있음",
    "job_criterion_met": "이 공고의 직업기준(지자체·기관이 인정하는 지역전략산업 종사자 등)을 충족함 — 공고문 직업기준과 사전 상담으로 확인",
    "has_earned_income": "근로소득 또는 사업소득이 있음(일자리연계형 '사업·근로소득자' 직업기준)",
    "household_won_5y": "세대 전원 중 과거 5년 안에 다른 주택(분양 등)에 당첨된 사람이 있음",
}
SUBSCRIPTION_INTS = {
    "subscription_months": "청약통장 가입 기간(개월, 순위확인서 기준)",
    "subscription_payment_count": "청약통장 납입 인정 횟수(회, 순위확인서 기준)",
}
C4_AMOUNTS = {
    "real_estate_value": "세대 부동산(건물+토지) 공시가격 합계(원, 없으면 0)",
    "subscription_deposit": "청약통장 저축액(선납금 포함, 원)",
    "parents_monthly_income": "부모 월평균소득 합계(원)",
    "parents_total_assets": "부모 총자산 합계(원)",
    "parents_car_value": "부모 보유 자동차 중 가장 높은 차량가액(원, 없으면 0)",
}
PARENTS_COUNT = ("소득·자산 검증대상 부모 수", [0, 1, 2])
# 엔진이 자녀 생년월일 목록(children_birth_dates)에서 계산하는 항목 — 따로 묻지 않는다
DERIVED = {"has_children": "children_birth_dates", "youngest_child_birth_date": "children_birth_dates"}

SCOPE_MAX_INPUTS = 3      # 입력란 아래 '이 계층 기준' 설명을 붙일 조건 — 읽는 항목이 이 수 이하인 조건만
BASIC, MONEY, REGION, LAYER_EXTRA, EXTRA ="기본", "소득·자산", "지역", "계층 요건", "추가 자격 정보"


def _f(name, label, type_, section, **kw) -> Dict:
    if "detail" in kw:
        kw["detail"] = list(kw["detail"])
    return dict(name=name, label=label, type=type_, section=section, **kw)


def region_options() -> List[str]:
    return [REGION_NONE] + [n for names in region_groups().values() for n in names]


CITY_LABEL = "거주 시·군·구(주민등록상)"
CITY_HELP = "시·군 거주 요건이 있는 공고에만 묻습니다. 모르면 '모름'으로 두세요."
CITY_DETAIL = ("비수도권 영구임대 등 시·군 단위 거주 요건이 있는 공고에만 씁니다. 경기도는 위 거주지(시·군)로 충분해 묻지 않습니다.",
               "'모름'이면 그 공고는 결과에서 따로 안내합니다.")


def city_field(section: str) -> Dict:
    """거주 시·군(A안, docs/15 4-6 — 사용자 결정 12-06 (가): 흥신소 '추가정보 요청'에서 필요할 때만 묻는다).
    select(값 = cities.json 정규 이름 "경상북도 구미시"). options_by: 거주지(residence_area) 값마다 그 시·도의 시·군만 보이게(화면이 좁힌다 —
    없으면 options 전체). show_if: 거주지가 시·군 목록이 있는 시·도일 때만. ask_only: 처음 입력 화면에는 그리지 않고 추가 질문으로만."""
    from cities import city_groups
    groups = city_groups()
    return _f(CITY_FIELD, CITY_LABEL, "select", section, options=[n for names in groups.values() for n in names],
              unknown=True, options_by={"field": "residence_area", "groups": groups},
              show_if={"field": "residence_area", "in": list(groups)}, ask_only=True, help=CITY_HELP, detail=CITY_DETAIL)


def _regions_meta() -> Dict:
    """양식 응답 공통 — 지역 선택지·묶음·예전 이름 별칭(화면이 브라우저 저장값·불러온 파일의 예전 이름을 바꿔 보여 준다)."""
    return {"region_options": region_options(),
            "region_groups": {g: list(names) for g, names in region_groups().items()},
            "region_aliases": dict(region_aliases())}


def fields_for(inputs) -> List[Dict]:
    """계층이 읽는 항목(inputs)에 따라 묻는 항목 목록 — 순서는 화면에 보이는 순서."""
    out = [
        _f("age", "나이", "age", BASIC, help="생년월일로 넣으면 공고일 기준 만 나이로 계산합니다."),
        _f("marital_status", "혼인 상태", "select", BASIC, options=MARITAL, default="미혼", detail=SINGLE_PARENT_DETAIL),
        _f("home_ownership", "주택 소유", "select", BASIC, options=["무주택", "주택보유"], default="무주택", help=OWNERSHIP_HELP,
           detail=HOME_DETAIL),
        _f("household_size", "가구원수(판정 대상)", "int", BASIC, min=1, max=10, default=1, help=HOUSEHOLD_SHORT,
           detail=HOUSEHOLD_DETAIL),
    ]
    # 맞벌이·청약통장은 계층이 읽을 때만 묻는다(12-13 사용자 승인 — 검토 review/eval-r5). 청약통장은 딸린 칸(기간·횟수)이 있으면
    # 그 칸의 show_if가 가리킬 곳이 사라지지 않게 함께 묻는다
    if "dual_income" in inputs:
        out.append(_f("dual_income", "맞벌이 여부", "bool", BASIC, default=False))
    if "house_head_status" in inputs:
        out.append(_f("house_head_status", "세대주/세대원 (등본 기준)", "select", BASIC, options=["세대주", "세대원"],
                      unknown=True))
    if "is_social_rookie" in inputs:
        out.append(_f("is_social_rookie", "사회초년생 해당 여부(19~39세가 아닐 때만 의미 있음)", "tri", BASIC,
                      detail=ROOKIE_DETAIL))
    if "student_status" in inputs:
        out.append(_f("student_status", "재학 상태", "select", BASIC, options=STUDENT, unknown=True, detail=STUDENT_DETAIL))
    if "grad_or_dropout_date" in inputs:
        kw = {"show_if": {"field": "student_status", "in": ["취업준비생"]}} if "student_status" in inputs else {}
        out.append(_f("grad_or_dropout_date", "대학·고등학교 졸업(또는 중퇴)일", "date", BASIC, **kw))
    if "marriage_date" in inputs:
        out.append(_f("marriage_date", "혼인신고일", "date", BASIC, nullable=True,
                      show_if={"field": "marital_status", "in": ["혼인중"]}))
    out.append(_f("children_birth_dates", "자녀(태아 포함) — 세대별 주민등록표에 등재된 미성년 자녀 생년월일", "children", BASIC,
                  help=CHILD_HELP, detail=CHILD_DETAIL, max=8))
    out += [
        _f("monthly_income", "월소득(원)", "amount", MONEY),
        _f("total_assets", "총자산(원)", "amount", MONEY, help=ASSETS_HELP, detail=ASSET_DETAIL),
        _f("car_value", "자동차가액(원)", "car", MONEY, default=0, detail=CAR_DETAIL),
    ]
    if "has_subscription_account" in inputs or any(f in inputs for f in SUBSCRIPTION_INTS):
        out.append(_f("has_subscription_account", "청약통장 가입 여부(현재)", "bool", MONEY, default=False, help=SUBSCRIPTION_HELP))
    out += [_f(f, label, "int", MONEY, min=0, max=600, default=0, show_if={"field": "has_subscription_account", "in": [True]})
            for f, label in SUBSCRIPTION_INTS.items() if f in inputs]
    regions = [f for f in REGION_LABELS if f in inputs]
    for i, f in enumerate(regions):
        out.append(_f(f, REGION_LABELS[f], "region", REGION, unknown=True,
                      **({"help": REGION_HELP} if f == "residence_area" else {}),
                      **({"detail": REGION_DETAIL} if i == 0 else {})))
        if f == "residence_area" and CITY_FIELD in inputs:
            out.append({**city_field(REGION), "ask_only": False})     # 공고 하나의 양식 — 그 공고가 읽으므로 바로 묻는다
    for f, (label, opts) in CHOICE_FIELDS.items():
        if f in inputs:
            kw = {"help": REGIONAL_INDUSTRY_NOTE} if f == "regional_industry_type" else {}
            out.append(_f(f, label, "select", LAYER_EXTRA, options=opts, unknown=True, **kw))
    extra = [f for f in list(C4_CHOICES) + list(C4_BOOLS) + ["parents_count"] + list(C4_AMOUNTS) if f in inputs]
    for i, f in enumerate(extra):
        kw = {"help": EXTRA_HELP} if i == 0 else {}
        if f in C4_CHOICES:
            out.append(_f(f, C4_CHOICES[f][0], "select", EXTRA, options=C4_CHOICES[f][1], unknown=True, **kw))
        elif f in C4_BOOLS:
            out.append(_f(f, C4_BOOLS[f], "tri", EXTRA, **kw))
        elif f == "parents_count":
            out.append(_f(f, PARENTS_COUNT[0], "select", EXTRA, options=PARENTS_COUNT[1], unknown=True, **kw))
        else:
            out.append(_f(f, C4_AMOUNTS[f], "amount", EXTRA, **kw))
    return out


MASTER = "master."         # 찾기 양식에서 저장 파일(ccj-profile/1)의 master 항목 — 그 밖의 이름은 common 항목
CHILDREN = "자녀"


def master_form() -> Dict:
    """'내 조건으로 공고 찾기'(전 공고 판정, POST /match)의 입력 양식. 항목 이름이 'master.'로 시작하면 저장 파일의 master,
    그 밖은 common 항목이다. 같은 질문도 계층마다 뜻이 달라(주택 소유: 본인 / 세대 전원) 범위별로 따로 묻는다(src/matcher.py)."""
    yes_no = lambda f, label, **kw: _f(f, label, "tri", EXTRA, **kw)  # noqa: E731
    fields = [
        _f(MASTER + "birth_date", "생년월일", "date", BASIC, help="공고마다 공고일 기준 만 나이로 계산합니다."),
        _f("marital_status", "혼인 상태", "select", BASIC, options=MARITAL, default="미혼", detail=SINGLE_PARENT_DETAIL),
        _f("marriage_date", "혼인신고일", "date", BASIC, show_if={"field": "marital_status", "in": ["혼인중"]}),
        _f("household_size", "가구원수(무주택세대구성원 전원, 태아 포함)", "int", BASIC, min=1, max=10, default=1,
           help=HOUSEHOLD_SHORT, detail=HOUSEHOLD_DETAIL),
        _f("house_head_status", "세대주/세대원(등본 기준)", "select", BASIC, options=["세대주", "세대원"], unknown=True),
        _f("dual_income", "맞벌이(본인·배우자 모두 근로·사업소득)", "bool", BASIC, default=False),
        _f(MASTER + "home_self", "본인 주택 소유", "select", BASIC, options=["무주택", "주택보유"], unknown=True),
        _f(MASTER + "home_household", "세대 전원 주택 소유(세대원 중 한 명이라도 보유하면 '주택보유')", "select", BASIC,
           options=["무주택", "주택보유"], unknown=True, help=OWNERSHIP_HELP, detail=HOME_DETAIL),
        _f(MASTER + "income_household", "세대 월평균소득 합계(원)", "amount", MONEY),
        _f(MASTER + "income_self", "본인 월평균소득(원)", "amount", MONEY,
           help="1인 가구면 세대 소득과 같으므로 비워 둬도 됩니다."),
        _f(MASTER + "assets_household", "세대 총자산(원)", "amount", MONEY, help=ASSETS_HELP, detail=ASSET_DETAIL),
        _f(MASTER + "assets_self", "본인 총자산(원)", "amount", MONEY),
        _f(MASTER + "car_household", "세대 보유 자동차 중 가장 높은 차량가액(원, 없으면 0)", "amount", MONEY,
           detail=CAR_DETAIL),
        _f(MASTER + "car_self", "본인 자동차가액(원, 없으면 0)", "amount", MONEY),
        _f("has_subscription_account", "청약통장 가입(현재)", "bool", MONEY, default=False),
        *[_f(f, label, "int", MONEY, min=0, max=600, default=0, show_if={"field": "has_subscription_account", "in": [True]})
          for f, label in SUBSCRIPTION_INTS.items()],
        _f("children_birth_dates", "세대별 주민등록표에 등재된 미성년 자녀 생년월일(태아는 출산예정일)", "children", CHILDREN,
           help=CHILD_HELP, detail=CHILD_DETAIL, max=8),
    ]
    fields += [_f(f, REGION_LABELS[f], "region", REGION, unknown=True)
               for f in ("residence_area", "income_base_area", "school_area", "spouse_residence_area",
                         "spouse_income_base_area")]
    fields.insert(next(i for i, f in enumerate(fields) if f["name"] == "residence_area") + 1, city_field(REGION))
    fields += [
        _f("student_status", "재학 상태", "select", EXTRA, options=STUDENT + ["해당없음"], unknown=True, help=EXTRA_HELP,
           detail=STUDENT_DETAIL),
        _f("grad_or_dropout_date", "대학·고등학교 졸업(중퇴)일", "date", EXTRA, nullable=True),
        yes_no("is_employed", C4_BOOLS["is_employed"]),
        yes_no("is_social_rookie", "사회초년생(소득활동 5년 이내 등) 해당", detail=ROOKIE_DETAIL),
        yes_no("owned_home_in_5y", C4_BOOLS["owned_home_in_5y"]),
        *[_f(f, label, "select", EXTRA, options=opts, unknown=True) for f, (label, opts) in C4_CHOICES.items()],
        yes_no("registered_with_parents", C4_BOOLS["registered_with_parents"]),
        yes_no("is_supported_single_parent", C4_BOOLS["is_supported_single_parent"]),
        _f("parents_count", PARENTS_COUNT[0], "select", EXTRA, options=PARENTS_COUNT[1], unknown=True),
        *[_f(f, label, "amount", EXTRA) for f, label in C4_AMOUNTS.items()
          if f not in ("real_estate_value", "subscription_deposit")],
        *[_f(f, CHOICE_FIELDS[f][0], "select", EXTRA, options=CHOICE_FIELDS[f][1], unknown=True)
          for f in ("housing_benefit_status", "housing_weak_type", "industrial_workplace")],
        _f("workplace_area", REGION_LABELS["workplace_area"], "region", EXTRA, unknown=True),
        _f("industrial_affiliation", CHOICE_FIELDS["industrial_affiliation"][0], "select", EXTRA,
           options=CHOICE_FIELDS["industrial_affiliation"][1], unknown=True),
        _f("regional_industry_type", CHOICE_FIELDS["regional_industry_type"][0], "select", EXTRA,
           options=CHOICE_FIELDS["regional_industry_type"][1], unknown=True, help=REGIONAL_INDUSTRY_NOTE),
        *[yes_no(f, C4_BOOLS[f]) for f in ("disabled_spouse_qualifies", "supports_elderly_parent_1y",
                                            "veteran_priority_notified")],
        *[yes_no(f, C4_BOOLS[f]) for f in ("livelihood_medical_recipient", "merit_person", "comfort_women_victim",
                                            "north_korean_defector",
                                            "child_facility_leaver", "supports_elderly_parent", "rewin_restricted",
                                            "past_special_supply", "household_ever_owned_home", "income_tax_5y",
                                            "supports_elderly_parent_3y", "self_ever_owned_home", "household_won_5y",
                                            "job_criterion_met", "has_earned_income")],
        *[_f(f, C4_AMOUNTS[f], "amount", EXTRA) for f in ("real_estate_value", "subscription_deposit")],
    ]
    fields += all_fact_fields()
    return {"announcement_date": None, "layer": None, "notes": [], "sections": [BASIC, MONEY, CHILDREN, REGION, FACTS, EXTRA],
            "section_titles": {EXTRA: "추가 정보(해당하는 것만) — 대학생·취업준비생, 복지 자격, 부모 정보, 주거약자, 특수 자격(영구임대 신분 포함)",
                               FACTS: FACTS_TITLE_ALL},
            "collapsed": [EXTRA], "all_none": {FACTS: ALL_NONE}, **_regions_meta(), "unknown": UNKNOWN,
            "fields": fields}


FACTS = "추가 확인"
FACT_PREFIX = "fact."
ALL_NONE = "모두 해당 없음"


FACTS_TITLE_ALL = "추가 확인 — 일부 공고에만 있는 제한입니다. 해당하지 않으면 '모두 해당 없음'을 누르세요"


def all_fact_fields() -> List[Dict]:
    """처음 조건 입력(흥신소·전체 조건·내 조건 등록)에서 한 번 받아 두는 추가 확인 사실 — 저장 파일의 facts."""
    import extra_facts as XF
    return [_f(FACT_PREFIX + f.id, f.question, "tri", FACTS, help=f.help) for f in XF.FACTS]


def fact_fields(found, layer: str, inputs) -> List[Dict]:
    """판정 전 추가 확인 사실(src/extra_facts) — 그 공고 원문에 그 문장이 있고 그 계층에 걸릴 때만. 이름은 'fact.<id>'(profile이 아니라
    요청의 facts로 보낸다), 답하지 않으면 모름."""
    import extra_facts as XF
    return [_f(FACT_PREFIX + f.id, f.question, "tri", FACTS, help=f.help) for f in XF.for_layer(found or {}, layer, inputs)]


def form_for(notice, layer: str, facts=None) -> Dict:
    """공고(NoticeRuleSet — 등록 공고 또는 자동 분석 초안)·계층 하나의 입력 양식. facts = {추가 확인 사실 id: 쪽}(extra_facts.find)."""
    ls = notice.layers[layer]
    scope: Dict[str, List[str]] = {}
    for c in ls.conditions:
        if len(c.inputs) > SCOPE_MAX_INPUTS:      # 순위 묶음처럼 항목을 많이 읽는 조건 — 모든 입력란에 같은 설명이 반복되지 않게
            continue
        for name in c.inputs:
            if c.note not in scope.setdefault(name, []):
                scope[name].append(c.note)
    fields = fields_for(ls.inputs) + fact_fields(facts, layer, ls.inputs)
    for f in fields:
        if scope.get(f["name"]):
            f["scope"] = scope[f["name"]]
    return {"announcement_date": notice.announcement_date.isoformat(), "layer": layer,
            "notes": list(notice.meta.get("notes", [])), "sections": [BASIC, MONEY, REGION, LAYER_EXTRA, EXTRA, FACTS],
            "section_titles": {LAYER_EXTRA: f"{layer} 요건",
                               FACTS: "추가 확인 — 이 공고문에 있는 제한입니다(답하지 않으면 '모름'으로 봅니다)"},
            "fact_prefix": FACT_PREFIX, "all_none": {FACTS: ALL_NONE}, **_regions_meta(), "unknown": UNKNOWN,
            "fields": fields}


# 흥신소 첫 화면의 기본 자격조건(2026-11-10 결정, PRD v3.7 8절) — 이름은 찾기 양식(master_form)과 같아 저장 파일·회원 '내 조건'과 호환
BASIC_FIND = ("master.birth_date", "marital_status", "marriage_date", "household_size", "house_head_status", "children_birth_dates",
              "master.home_self", "master.home_household", "master.income_household", "master.income_self",
              "master.assets_household", "master.car_household", "residence_area",
              "has_subscription_account", "subscription_months", "subscription_payment_count")
FIND_KINDS = ["둘 다", "임대", "분양"]


def basic_form() -> Dict:
    """'지금 지원 가능한 공고' 첫 화면 양식(GET /find/form). 나머지 항목은 목록의 추가 질문으로 묻는다."""
    full = master_form()
    fields = [f for f in full["fields"] if f["name"] in BASIC_FIND or f["section"] == FACTS]
    for f in fields:
        if f["name"] == "residence_area":
            f.update(label="거주지(주민등록상, 시·군)", section=BASIC, help="지역 거르기 기본값과 해당 지역 조건에 씁니다.")
        if f["name"] == "master.income_self":
            f["help"] = "1인 가구면 비워 두세요(세대 소득과 같습니다)."
    sections = [s for s in full["sections"] if any(f["section"] == s for f in fields)]
    return {**full, "fields": fields, "sections": sections, "collapsed": [],
            "filters": {"kind": {"label": "관심 공고", "options": FIND_KINDS, "default": "둘 다"}}}
