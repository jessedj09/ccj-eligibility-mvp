// 과제 ③(2026-12-08 사용자 결정) — 조건 입력의 날짜 칸은 달력 대신 숫자 8자리 한 칸(19980301).
// 맞는 날짜면 아래에 '1998년 3월 1일'로 확인하고 YYYY-MM-DD로 보낸다(보내는 형식은 그대로). 없는 날짜·앞날짜는 바로 안내하고 보내지 않는다.
import { expect, test, type Page } from "@playwright/test";

const field = (page: Page, name: string) => page.locator(`[data-field="${name}"]`);
const isApi = (path: string) => (u: URL) => u.port === "8765" && u.pathname === path;
const ymd = (d: Date) => `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}${String(d.getDate()).padStart(2, "0")}`;

test("조건 입력의 날짜 칸은 모두 숫자 칸(달력 아님)이고, 8자리를 치면 날짜로 확인해 YYYY-MM-DD로 보낸다", async ({ page }) => {
  const sent: Record<string, unknown>[] = [];
  await page.route(isApi("/find"), async (route) => {
    sent.push(route.request().postDataJSON().profile);
    await route.continue();
  });
  await page.goto("/find");
  const birth = page.locator("#step-birth");                                         // 흥신소 첫 질문(v5 F3-1 4단계)
  await expect(birth).toHaveAttribute("inputmode", "numeric");                     // 휴대폰은 숫자 키패드
  await expect(birth).toHaveAttribute("autocomplete", "bday");
  await birth.fill("19980301");
  await expect(page.getByTestId("date-note")).toHaveText("✓ 1998년 3월 1일");
  await page.getByTestId("step-next").click();
  await page.getByTestId("step-next").click();
  await page.getByRole("radio", { name: "250 ~ 400만 원" }).click();
  await page.getByTestId("step-next").click();
  await page.getByTestId("step-next").click();                                       // 공고 찾기
  await expect.poll(() => sent.length).toBe(1);
  expect((sent[0].master as Record<string, unknown>).birth_date).toBe("1998-03-01");

  await page.goto("/find/all");                                                      // 전체 조건: 혼인신고일·자녀·졸업일까지
  await field(page, "marital_status").locator("select").selectOption("혼인중");
  await field(page, "children_birth_dates").getByRole("radio", { name: "있음" }).check();
  await page.evaluate(() => document.querySelectorAll("details").forEach((d) => (d.open = true)));
  for (const name of ["master.birth_date", "marriage_date", "children_birth_dates", "grad_or_dropout_date"])
    await expect(field(page, name).locator('input[inputmode="numeric"]').first()).toBeVisible();
  await expect(page.locator('[data-field] input[type="date"]')).toHaveCount(0);
});

test("없는 날짜·앞날짜·모자란 자릿수는 바로 안내하고, 붙여 넣은 1998-03-01·1998.03.01도 읽는다", async ({ page }) => {
  await page.goto("/find");
  const birth = page.locator("#step-birth");
  const note = page.getByTestId("date-note");

  await birth.fill("19980230");
  await expect(note).toHaveText(/없는 날짜입니다/);
  await expect(birth).toHaveAttribute("aria-invalid", "true");
  await page.getByTestId("step-next").click();                                       // 맞는 날짜가 아니면 비운 것과 같다
  await expect(page.getByRole("alert").filter({ hasText: "생년월일" })).toBeVisible();

  const tomorrow = new Date(Date.now() + 2 * 864e5);
  await birth.fill(ymd(tomorrow));
  await expect(note).toHaveText(/오늘보다 늦은 생년월일/);

  await birth.fill("1998");                                                          // 치는 중에는 조용히, 칸을 떠나면 안내
  await expect(note).toHaveCount(0);
  await birth.blur();
  await expect(note).toHaveText(/숫자 8자리로/);

  await birth.fill("1998.03.01");
  await expect(note).toHaveText("✓ 1998년 3월 1일");
  await birth.blur();
  await expect(birth).toHaveValue("19980301");                                       // 떠나면 8자리로 맞춰 보인다
  await birth.fill("1998-03-01");
  await expect(note).toHaveText("✓ 1998년 3월 1일");
});

test("자녀 생년월일은 출산예정일(앞으로 10개월 안)까지 받고, 그보다 먼 날짜는 안내한다", async ({ page }) => {
  await page.goto("/find/all");
  await field(page, "children_birth_dates").getByRole("radio", { name: "있음" }).check();
  const child = page.getByRole("textbox", { name: "자녀 1 생년월일" });
  await expect(child).toHaveAttribute("inputmode", "numeric");
  await expect(child).toHaveAttribute("autocomplete", "off");
  const note = field(page, "children_birth_dates").getByTestId("date-note");
  await child.fill(ymd(new Date(Date.now() + 60 * 864e5)));
  await expect(note).toHaveText(/^✓ /);
  await child.fill(ymd(new Date(Date.now() + 400 * 864e5)));
  await expect(note).toHaveText(/출산예정일은 앞으로 10개월 안/);
});
