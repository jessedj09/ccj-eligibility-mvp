// 청약 흥신소 주 흐름(2026-11-11) — 기본 조건 → 지금 모집 중인 공고 목록(판정 API /find). 화면 결과는 API를 직접 부른 결과와 같아야 한다.
// 수집 공고는 표본(tests/fixtures/live/find_rows.json — playwright.config의 CCJ_LIVE_FIXTURE)으로, 기준일은 ?at=2026-11-10.
import { expect, test, type Page } from "@playwright/test";

const API = "http://127.0.0.1:8765";
const DAY = "2026-11-10";
const AT = `${DAY}T12:00:00+09:00`;
const field = (page: Page, name: string) => page.locator(`[data-field="${name}"]`);

async function fillYouth(page: Page) {
  await page.goto(`/find?at=${DAY}`);
  await field(page, "master.birth_date").locator("input").fill("1998-03-01");
  await field(page, "master.home_self").locator("select").selectOption("무주택");
  await field(page, "master.home_household").locator("select").selectOption("무주택");
  await field(page, "house_head_status").locator("select").selectOption("세대주");
  for (const [name, v] of [["income_household", "3000000"], ["assets_household", "50000000"], ["car_household", "0"]])
    await field(page, `master.${name}`).locator("input").fill(v);
  await field(page, "residence_area").locator("select").selectOption("서울특별시");
}

const PROFILE = {
  schema: "ccj-profile/1",
  master: { birth_date: "1998-03-01", home_self: "무주택", home_household: "무주택", income_household: 3000000, income_self: null,
    assets_household: 50000000, assets_self: null, car_household: 0, car_self: null },
  common: { marital_status: "미혼", household_size: 1, house_head_status: "세대주", residence_area: "서울특별시" },
};

const S3 = ["eligible", "check", "unlikely"] as const;
type Find = { status3_order: string[]; status3_counts: Record<string, number>; status3_keys: Record<string, string[]>; unjudged_count: number;
  items: { key: string; status3: string | null; info?: { deposit?: number[] } | null; hint: string | null; next_action: { kind: string; text: string } | null }[] };

// 3상태 칸 건수가 API와 같은지
async function expectCounts(page: Page, want: Find) {
  for (const s of S3) await expect(page.getByTestId(`count-${s}`)).toHaveText(String(want.status3_counts[s]));
  if (want.unjudged_count) await expect(page.getByTestId("count-unjudged")).toHaveText(String(want.unjudged_count));
}
// 칸을 열고 카드를 모두 펼친다('N건 더 보기')
async function openTab(page: Page, s: string) {
  await page.getByTestId(`tab-${s}`).click();
  if (await page.getByTestId("find-more").count()) await page.getByTestId("find-more").click();
}

test("찾으면 입력칸이 '내 조건' 한 줄로 접히고, 3칸 건수가 API /find와 같으며, 공고 있는 첫 칸이 열린다(B단계)", async ({ page, request }) => {
  await fillYouth(page);
  await expect(field(page, "student_status")).toHaveCount(0);                     // 첫 화면은 기본 조건만
  await page.getByRole("radio", { name: "전국" }).check();
  await page.getByTestId("find-run").click();
  await expect(page.getByTestId("find-list")).toBeVisible();
  await expect(page.getByTestId("find-basic")).toHaveCount(0);                    // 접힘
  await expect(page.getByTestId("find-summary")).toContainText("만 28세");        // 2026-11-10 기준 만 나이
  await expect(page.getByTestId("find-summary")).toContainText("세대 월소득 300만 원");

  const want: Find = await (await request.post(`${API}/find`, { data: { profile: PROFILE, at: AT } })).json();
  await expectCounts(page, want);
  const first = want.status3_order.find((s) => want.status3_counts[s] > 0)!;
  await expect(page.getByTestId(`tab-${first}`)).toHaveAttribute("aria-selected", "true");

  // 칸마다 카드 순서는 status3_keys 그대로, 카드의 칸 표시도 같다
  for (const s of S3) {
    if (!want.status3_counts[s]) {
      await expect(page.getByTestId(`tab-${s}`)).toBeDisabled();
      continue;
    }
    await openTab(page, s);
    const keys = await page.getByTestId(`panel-${s}`).locator('[data-testid="find-card"]').evaluateAll((els) => els.map((e) => e.getAttribute("data-key")));
    expect(keys).toEqual(want.status3_keys[s]);
  }
  // 마이홈 보조 정보(묶음 C) — 정보가 있는 카드의 칸을 열어 본다
  const withInfo = want.items.find((c) => c.info?.deposit && c.status3);
  if (withInfo) {
    await openTab(page, withInfo.status3!);
    await expect(page.locator(`[data-testid="find-card"][data-key="${withInfo.key}"]`).getByTestId("card-info")).toContainText("보증금");
  }

  // 조건 수정 → 입력칸이 펼쳐지고 값이 남아 있다, 다시 찾으면 접힌다
  await page.getByTestId("find-edit").click();
  await expect(field(page, "master.birth_date").locator("input")).toHaveValue("19980301");
  await page.getByTestId("find-run").click();
  await expect(page.getByTestId("find-basic")).toHaveCount(0);
});

test("확인 필요 카드: 다음 할 일 문구가 API와 같고, 공고문 올리기만 재판소 글자 링크(단추 없음)", async ({ page, request }) => {
  await fillYouth(page);
  await page.getByRole("radio", { name: "전국" }).check();
  await page.getByTestId("find-run").click();
  const want: Find = await (await request.post(`${API}/find`, { data: { profile: PROFILE, at: AT } })).json();
  test.skip(!want.status3_counts.check, "표본에 확인 필요 카드가 없다");
  await openTab(page, "check");
  const byKey = new Map(want.items.map((c) => [c.key, c]));
  for (const k of want.status3_keys.check) {
    const card = page.locator(`[data-testid="find-card"][data-key="${k}"]`);
    const n = byKey.get(k)!.next_action!;
    await expect(card.getByTestId("card-status")).toContainText(n.text);
    await expect(card.getByTestId("card-upload")).toHaveCount(n.kind === "upload" ? 1 : 0);
  }
  await expect(page.getByRole("button", { name: /분석 요청|올리면 바로 확정/ })).toHaveCount(0);
  const up = want.items.find((c) => c.next_action?.kind === "upload");
  test.skip(!up, "표본에 공고문 올리기 카드가 없다");
  await page.locator(`[data-testid="find-card"][data-key="${up!.key}"]`).getByTestId("card-upload").click();
  await expect(page).toHaveURL(/\/court\?from=/);
  await expect(page.getByTestId("from-notice")).toContainText("공고문 PDF를 공식 공고 페이지에서 내려받아 올리면");
});

test("충족 표시(hint)는 그 카드에만 붙고 '지원 가능'이라는 말은 쓰지 않는다", async ({ page }) => {
  let hinted = "";
  await page.route((u) => u.port === "8765" && u.pathname === "/find", async (route) => {
    const res = await route.fetch();
    const body = await res.json();
    const k = body.status3_keys.check[0];
    const card = body.items.find((c: { key: string }) => c.key === k);
    card.hint = "recent_ok";
    card.hint_text = "최근 같은 사업 공고 기준 조건 충족";
    hinted = k;
    await route.fulfill({ response: res, json: body });
  });
  await fillYouth(page);
  await page.getByRole("radio", { name: "전국" }).check();
  await page.getByTestId("find-run").click();
  await page.getByTestId("tab-check").click();
  await expect(page.getByTestId("card-hint")).toHaveCount(1);
  const card = page.locator(`[data-testid="find-card"][data-key="${hinted}"]`);
  await expect(card.getByTestId("card-hint")).toHaveText("최근 같은 사업 공고 기준 조건 충족");
  await expect(card.getByTestId("card-status")).not.toContainText("지원 가능");
});

test("공고가 모두 판정 대상이 아니면 3칸이 막히고 한 줄로 알린다", async ({ page }) => {
  await page.route((u) => u.port === "8765" && u.pathname === "/find", async (route) => {
    const res = await route.fetch();
    const body = await res.json();
    for (const c of body.items) c.status3 = null;
    body.status3_counts = { eligible: 0, check: 0, unlikely: 0 };
    body.status3_keys = { eligible: [], check: [], unlikely: [] };
    body.unjudged_count = body.items.length;
    await route.fulfill({ response: res, json: body });
  });
  await fillYouth(page);
  await page.getByRole("radio", { name: "전국" }).check();
  await page.getByTestId("find-run").click();
  await expect(page.getByTestId("find-all-unjudged")).toBeVisible();
  for (const s of S3) await expect(page.getByTestId(`tab-${s}`)).toBeDisabled();
  await expect(page.getByTestId("group-unjudged")).toBeVisible();
});

test("서버가 끝내 답하지 않으면 90초 뒤 안내하고 끝없이 기다리지 않는다", async ({ page }) => {
  await page.clock.install();
  await page.route((u) => u.port === "8765" && u.pathname === "/find", () => {});   // 응답하지 않는 서버
  await fillYouth(page);
  await page.getByTestId("find-run").click();
  await expect(page.getByTestId("find-run")).toHaveText("찾는 중…");
  await page.clock.fastForward(91_000);
  await expect(page.getByRole("alert").filter({ hasText: "90초 동안 응답하지 않았습니다" })).toBeVisible();
  await expect(page.getByTestId("find-run")).toBeEnabled();                          // 원래 버튼으로 다시 누른다
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("지역·임대/분양을 바꾸면 다시 찾고, 생년월일 없이 찾으면 안내한다", async ({ page, request }) => {
  await page.goto(`/find?at=${DAY}`);
  await page.getByTestId("find-run").click();
  await expect(page.getByRole("alert").filter({ hasText: "생년월일" })).toBeVisible();
  await fillYouth(page);
  await page.getByRole("radio", { name: "전국" }).check();
  await page.getByTestId("find-run").click();
  await expect(page.getByTestId("find-list")).toBeVisible();
  await page.getByTestId("find-edit").click();                                     // 거르기는 '조건 수정'에서 — 바꾸면 바로 다시 찾는다
  await page.getByRole("radio", { name: "분양", exact: true }).check();
  const want: Find = await (await request.post(`${API}/find`, { data: { profile: PROFILE, at: AT, kind: "분양" } })).json();
  await expectCounts(page, want);
  await expect(page.getByTestId("find-basic")).toBeVisible();                     // 거르기를 바꿔도 펼친 채로
});

test("추가 질문은 '확인 필요' 칸 카드 위에 있고, 값을 넣어도 사라지지 않다가 다시 판정하면 답한 항목만 빠진다", async ({ page, request }) => {
  await fillYouth(page);
  await field(page, "master.car_household").locator("input").fill("");          // 자동차 가액 모름 → 그 항목을 묻는다
  await page.getByRole("radio", { name: "전국" }).check();
  await page.getByTestId("find-run").click();
  await page.getByTestId("tab-check").click();
  const q = page.getByTestId("find-questions");
  await expect(q).toBeVisible();
  await expect(q.getByRole("heading")).toContainText("더 알려 주시면");
  expect(await page.evaluate(() => {                                             // 카드 목록보다 위
    const box = document.querySelector('[data-testid="find-questions"]')!, panel = document.querySelector('[data-testid="panel-check"]')!;
    return Boolean(box.compareDocumentPosition(panel) & Node.DOCUMENT_POSITION_FOLLOWING);
  })).toBe(true);
  const car = q.locator('[data-field="master.car_household"] input');
  await car.fill("0");
  await expect(q.locator('[data-field="master.car_household"]')).toBeVisible();  // 넣는 순간 사라지지 않는다
  await q.getByTestId("find-rejudge").click();
  const want: Find = await (await request.post(`${API}/find`, { data: { profile: PROFILE, at: AT } })).json();
  await expectCounts(page, want);
  await expect(page.locator('[data-testid="find-questions"] [data-field="master.car_household"]')).toHaveCount(0);  // 답한 항목만 빠진다
  await expect(page.getByTestId("find-basic")).toHaveCount(0);                   // 다시 판정해도 접힌 채
  // 다른 칸에는 추가 질문이 없다
  for (const s of ["eligible", "unlikely"]) {
    if (!want.status3_counts[s]) continue;
    await page.getByTestId(`tab-${s}`).click();
    await expect(page.getByTestId("find-questions")).toHaveCount(0);
  }
});

test("흥신소에는 '자세히' 링크가 없고(액션 최소화), /find/all은 주소로 그대로 열린다", async ({ page }) => {
  await page.goto("/find");
  await expect(page.getByTestId("find-run")).toBeVisible();
  await expect(page.getByRole("link", { name: "자세히" })).toHaveCount(0);
  await expect(page.locator('a[href="/find/all"]')).toHaveCount(0);
  await page.goto("/find/all");
  await expect(page.getByRole("button", { name: "전체 공고 판정" })).toBeVisible();
});

test("휴대폰: 목록이 가로로 넘치지 않고, 찾으면 목록으로 스크롤한다", async ({ page, isMobile }) => {
  test.skip(!isMobile, "휴대폰 화면 전용");
  await fillYouth(page);
  await page.getByRole("radio", { name: "전국" }).check();
  await page.getByTestId("find-run").click();
  await expect(page.getByTestId("find-list")).toBeInViewport();
  const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(over).toBeLessThanOrEqual(1);
});
