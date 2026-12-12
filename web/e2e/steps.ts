// 흥신소 시험 도우미(v5 F3-1) — 첫 입력 4단계를 지나가거나, 자세한 조건으로 바로 결과를 연다.
import { expect, type Page } from "@playwright/test";

export const MARITAL_LABEL: Record<string, string> = { 미혼: "미혼", 혼인중: "결혼했어요(혼인신고)", 예비신혼: "결혼할 예정이에요(예비신혼)", 한부모: "한부모" };
export const HOME_LABEL: Record<string, string> = { 무주택: "세대 전원 집이 없어요", 주택보유: "집이 있어요", 모름: "잘 모르겠어요" };

export type Walk = {
  birth?: string;                      // 숫자 8자리
  marital?: string;                    // 미혼·혼인중·예비신혼·한부모
  marriage?: string;                   // 혼인중이면 혼인신고일 8자리
  income?: number | string;            // 숫자 = 정확히 입력(원), 글자 = 대략 고르기 칸 이름 또는 '잘 모르겠어요'
  region?: string | null;              // null = 고르지 않음(모름)
  home?: "무주택" | "주택보유" | "모름" | null;
  area?: string;                       // 4번째 질문 아래 지역 칸 이름(수도권·전국·'부산만' 등) — 없으면 기본값(사는 곳을 따름)
  kind?: string;                       // 임대·분양 칸 이름(둘 다·임대·분양)
};

/** 4단계를 지나 마지막 단계(사는 곳·집)까지 채운다 — '공고 찾기'는 누르지 않는다 */
export async function walkSteps(page: Page, w: Walk = {}) {
  const next = page.getByTestId("step-next");
  await page.locator("#step-birth").fill(w.birth ?? "19980301");
  await next.click();
  await page.getByRole("radio", { name: MARITAL_LABEL[w.marital ?? "미혼"], exact: true }).click();
  if (w.marital === "혼인중") await page.locator("#step-marriage").fill(w.marriage ?? "20240501");
  await next.click();
  const income = w.income ?? "250 ~ 400만 원";
  if (typeof income === "number") {
    await page.getByRole("tab", { name: "정확히 입력" }).click();
    await page.getByTestId("income-exact").fill(String(income));
  } else {
    await page.getByRole("radio", { name: income === "잘 모르겠어요" ? /잘 모르겠어요/ : income, exact: income !== "잘 모르겠어요" }).click();
  }
  await next.click();
  await expect(page.getByTestId("step-progress")).toHaveAttribute("aria-valuenow", "4");
  if (w.region !== null) await page.getByTestId("step-region").selectOption(w.region ?? "서울특별시");
  if (w.home !== null) {
    const label = HOME_LABEL[w.home ?? "무주택"];
    await page.getByRole("radiogroup", { name: "집 소유" }).getByRole("radio", { name: label === "잘 모르겠어요" ? /잘 모르겠어요/ : label }).click();
  }
  if (w.area) await page.getByTestId("step-area").getByRole("radio", { name: w.area, exact: true }).click();
  if (w.kind) await page.getByTestId("step-kind").getByRole("radio", { name: w.kind, exact: true }).click();
}

/** 결과 아래 한 줄 안내의 '질문 답하기'로 추가 질문 칸을 연다(이미 열려 있으면 그대로, v5 F3-3b) — 물을 것이 없으면 null */
export async function openQuestions(page: Page) {
  const q = page.getByTestId("find-questions");
  if (await q.count()) return q;
  const open = page.getByTestId("find-ask-open");
  if (!(await open.count())) return null;
  await open.click();
  await expect(q).toBeVisible();
  return q;
}

/** 결과에서 '조건 수정'을 눌러 마지막 질문(사는 곳·어떤 공고)까지 간다 — 값은 그대로 */
export async function editToLast(page: Page) {
  await page.getByTestId("find-edit").click();
  for (let i = 0; i < 3; i++) await page.getByTestId("step-next").click();
  await expect(page.getByTestId("step-scope")).toBeVisible();
}

/** 자세한 조건으로 바로 결과를 연다 — 같은 탭에서 쓰던 조회(sessionStorage 'ccj.find/1')를 넣어 두고 연다(찾았던 조회면 바로 다시 찾는다).
 *  보관값은 흥신소가 아닌 화면(/about)에서 넣는다 — 흥신소를 먼저 열면 그 화면의 보관과 넣는 순서가 엇갈릴 수 있다. */
export async function seedFind(page: Page, url: string, kept: { profile: unknown; kind?: string; area?: string; ran?: boolean; at?: string | null }) {
  await page.goto("/about");
  await page.evaluate((k) => window.sessionStorage.setItem("ccj.find/1", JSON.stringify(k)),
    { kind: "둘 다", area: "all", ran: true, at: null, ...kept });
  await page.goto(url);
  if (kept.ran !== false) await expect(page.getByTestId("find-list")).toBeVisible({ timeout: 30_000 });   // 서버가 처음 판정할 때는 느릴 수 있다
}
