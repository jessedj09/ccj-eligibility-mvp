// 첫 화면(v5 F2): 제목 · 문 두 개(흥신소 /find, 재판소 /court — 검색 칸 없이 PDF 올리기만) · 결과 예시 · 이용 방법 · 판정 방식.
// 예전 주소 '/?from=…'(흥신소 카드의 공고문 올리기 링크)는 재판소로 넘긴다.
import { expect, test, type Page } from "@playwright/test";

async function noSideScroll(page: Page) {
  const [scroll, client] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  expect(scroll, "가로 스크롤이 생기면 안 된다").toBeLessThanOrEqual(client);
}

test("첫 화면: 제목과 문 두 개, 결과 예시, 이용 방법·판정 방식을 보이고 가로로 넘치지 않는다", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("지원 가능한 공고,");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("가려 드립니다");
  await expect(page.getByTestId("door-find")).toHaveAttribute("href", "/find");
  await expect(page.getByTestId("door-find")).toContainText("내 조건으로 찾기");
  await expect(page.getByTestId("door-court")).toHaveAttribute("href", "/court");
  await expect(page.getByTestId("door-court")).toContainText("공고문 PDF 올리기");
  await expect(page.getByRole("searchbox")).toHaveCount(0);                                  // 검색 칸은 두지 않는다(12-12 사용자 결정)
  await expect(page.getByTestId("landing-sample")).toContainText("결과 예시");
  await expect(page.getByTestId("landing-sample")).toContainText("가상 공고");                 // 실제 공고 이름에 지어낸 판정을 붙이지 않는다(12-12)
  await expect(page.getByRole("img", { name: "판결 완료 인장" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "이용 방법" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "공고문 원문을 기준으로 판정해요" })).toBeVisible();
  await expect(page.getByRole("list", { name: "판정 순서" }).getByRole("listitem")).toHaveText(
    [/1공고문 받기/, /2글자·표 읽기/, /3자격 조건 찾기/, /4원문과 대조/, /5기타 조항 확인/]);
  await expect(page.getByText("정보가 부족하면 '확인 필요'로 표시")).toBeVisible();
  await expect(page.getByText("판정 근거에 공고문 쪽수 표시")).toBeVisible();
  await expect(page.getByText("조건 4가지")).toHaveCount(0);
  // 첫 화면은 대표 메뉴 어느 것도 '지금 보는 메뉴'가 아니다
  await expect(page.getByRole("navigation", { name: "대표 메뉴" }).locator('[aria-current="page"]')).toHaveCount(0);
  await noSideScroll(page);
  await page.getByTestId("door-find").click();
  await expect(page).toHaveURL(/\/find$/);
  await expect(page.getByTestId("find-steps")).toBeVisible();                              // 흥신소는 첫 입력 단계부터(v5 F3-1)
});

test("첫 화면: 재판소 문을 누르면 재판소(/court)로 간다", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("door-court").click();
  await expect(page).toHaveURL(/\/court$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("재판소");
  await expect(page.getByTestId("pdf-input")).toBeAttached();
});

test("첫 화면: 기기에서 '동작 줄이기'를 켜면 제목·도장 움직임이 멈춘다", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const anim = (sel: string) => page.locator(sel).first().evaluate((el) => getComputedStyle(el).animationName);
  expect(await anim(".ccj-brush")).toBe("none");
  expect(await anim(".ccj-stamp")).toBe("none");
  expect(await anim(".ccj-in")).toBe("none");
  await expect(page.getByTestId("door-find")).toBeVisible();
});

// v8 금박(.ccj-gold)은 글자를 투명하게 하고 배경을 글자 모양으로 잘라 그린다 — 인쇄는 배경을 빼는 것이 기본이라 먹 글자로 바꾼다(검토 1d20518 ①)
test("첫 화면: 금박 글씨는 화면에서는 투명 글자 + 금 그라데이션, 인쇄하면 먹 글자로 보인다", async ({ page }) => {
  await page.goto("/");
  const gold = page.locator("h1 .ccj-gold").first();
  await expect(gold).toBeVisible();
  const look = () => gold.evaluate((el) => { const s = getComputedStyle(el); return { color: s.color, bg: s.backgroundImage }; });
  expect(await look()).toEqual({ color: "rgba(0, 0, 0, 0)", bg: expect.stringContaining("linear-gradient") });
  await page.emulateMedia({ media: "print" });
  expect(await look()).toEqual({ color: "rgb(30, 14, 15)", bg: "none" });
});

test("예전 주소 '/?from=…'은 재판소로 넘기고 안내를 그대로 보인다", async ({ page }) => {
  await page.goto(`/?from=${encodeURIComponent("시험 공고")}`);
  await expect(page).toHaveURL(/\/court\?from=/);
  await expect(page.getByTestId("from-notice")).toContainText("공고문 PDF를 공식 공고 페이지에서 내려받아 올리면");
});
