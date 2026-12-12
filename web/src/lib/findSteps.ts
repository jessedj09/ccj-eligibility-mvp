// 흥신소 첫 입력 4단계(v5 F3-1, 2026-12-12 사용자 결정) — 생년월일 → 결혼 → 한 달 소득 → 사는 곳·집 소유.
// 나머지(가구원수·청약통장·자녀·자산·차 등)는 결과의 '추가 질문'으로만 묻는다.
// 소득 '대략 고르기'(B2, master 5de0456 — '판정 및 UX 개선'과 맞춘 계약): master.income_household_min/max, 원 단위, max는 미포함,
// 열린 끝은 키를 뺀다. '잘 모르겠어요'는 두 키 모두 뺀다. 정확한 금액(master.income_household)이 있으면 범위 키는 보내지 않는다.

export const INCOME_MIN = "master.income_household_min";
export const INCOME_MAX = "master.income_household_max";
export const INCOME_EXACT = "master.income_household";

export const INCOME_RANGES: readonly { label: string; min?: number; max?: number }[] = [
  { label: "250만 원 미만", max: 2_500_000 },
  { label: "250 ~ 400만 원", min: 2_500_000, max: 4_000_000 },
  { label: "400 ~ 550만 원", min: 4_000_000, max: 5_500_000 },
  { label: "550 ~ 700만 원", min: 5_500_000, max: 7_000_000 },
  { label: "700만 원 이상", min: 7_000_000 },
];

/** 소득을 어떻게 답했나 — null은 아직 고르지 않음 */
export type Income = { mode: "range"; i: number } | { mode: "exact" } | { mode: "unknown" } | null;

/** 첫 입력에서 묻지 않아 추가 질문으로 답하기 전까지 '모름'(null)으로 보내는 항목. 키를 빼면 서버가 엔진 기본값(1인·청약통장 없음·
 * 자녀 없음)으로 판정해 '지원 어려움'이 틀리게 나온다('판정 및 UX 개선' 확인 12-12). 자산·차(master.*)는 빼면 모름이라 여기 없다. */
export const LATER = ["household_size", "has_subscription_account", "children_birth_dates"] as const;

/** 양식 값(toProfile 결과) → 보낼 조건: 아직 답하지 않은 LATER는 null, 소득 범위 키, 세대 무주택이면 본인도 무주택 */
export function withSteps(profile: Record<string, unknown>, income: Income, later: ReadonlySet<string>): Record<string, unknown> {
  const p: Record<string, unknown> = { ...profile };
  for (const k of later) p[k] = null;
  delete p[INCOME_MIN];
  delete p[INCOME_MAX];
  if ((p[INCOME_EXACT] === null || p[INCOME_EXACT] === undefined) && income?.mode === "range") {
    const r = INCOME_RANGES[income.i];
    if (r?.min !== undefined) p[INCOME_MIN] = r.min;
    if (r?.max !== undefined) p[INCOME_MAX] = r.max;
  }
  // 세대 전원 무주택이면 본인도 무주택이다(본인 주택 소유는 따로 묻지 않는다)
  if ((p["master.home_self"] === null || p["master.home_self"] === undefined) && p["master.home_household"] === "무주택")
    p["master.home_self"] = "무주택";
  return p;
}

/** 보관값·저장 조건에서 소득 답 되살리기 */
export function incomeFrom(profile: Record<string, unknown>): Income {
  if (typeof profile[INCOME_EXACT] === "number") return { mode: "exact" };
  const min = profile[INCOME_MIN], max = profile[INCOME_MAX];
  if (typeof min !== "number" && typeof max !== "number") return null;
  const i = INCOME_RANGES.findIndex((r) => (r.min ?? null) === (typeof min === "number" ? min : null)
    && (r.max ?? null) === (typeof max === "number" ? max : null));
  return i >= 0 ? { mode: "range", i } : null;
}

/** 보관값·저장 조건에서 아직 답하지 않은 LATER 항목 — 값(null 아님)이 있으면 답한 것 */
export function laterFrom(profile: Record<string, unknown>): Set<string> {
  return new Set(LATER.filter((k) => profile[k] === null || profile[k] === undefined));
}

/** 접힌 '내 조건' 한 줄의 소득 — 정확한 금액이 없을 때 범위로 */
export function incomeText(profile: Record<string, unknown>): string | null {
  const exact = profile[INCOME_EXACT];
  if (typeof exact === "number") return `세대 월소득 ${Math.round(exact / 10000).toLocaleString("ko-KR")}만 원`;
  const min = profile[INCOME_MIN], max = profile[INCOME_MAX];
  const man = (n: number) => Math.round(n / 10000).toLocaleString("ko-KR");
  if (typeof min === "number" && typeof max === "number") return `세대 월소득 ${man(min)}~${man(max)}만 원`;
  if (typeof max === "number") return `세대 월소득 ${man(max)}만 원 미만`;
  if (typeof min === "number") return `세대 월소득 ${man(min)}만 원 이상`;
  return null;
}
