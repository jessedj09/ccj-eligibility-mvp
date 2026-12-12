// 과제 ②-B(2026-12-06 사용자 결정) — 같은 탭에서 재판소에 다녀와도 흥신소 입력·거르기가 남고, 찾았던 조회면 다시 찾는다.
// 보관은 sessionStorage(탭을 닫으면 지워짐) — 새 탭에는 이어지지 않는다. 결과는 보관하지 않고 다시 찾아 API와 같아야 한다.
import { expect, test, type Page } from "@playwright/test";

const API = "http://127.0.0.1:8765";
const DAY = "2026-11-10";
const field = (page: Page, name: string) => page.locator(`[data-field="${name}"]`);

async function fillAndFind(page: Page) {
  await page.goto(`/find?at=${DAY}`);
  await field(page, "master.birth_date").locator("input").fill("1998-03-01");
  await field(page, "master.home_self").locator("select").selectOption("무주택");
  await field(page, "master.home_household").locator("select").selectOption("무주택");
  await field(page, "house_head_status").locator("select").selectOption("세대주");
  for (const [name, v] of [["income_household", "3000000"], ["assets_household", "50000000"], ["car_household", "0"]])
    await field(page, `master.${name}`).locator("input").fill(v);
  await field(page, "residence_area").locator("select").selectOption("서울특별시");
  await page.getByRole("radio", { name: "임대", exact: true }).check();
  await page.getByRole("radio", { name: "전국" }).check();
  await page.getByTestId("find-run").click();
  await expect(page.getByTestId("find-list")).toBeVisible();
}

// '확인 필요' 칸의 첫 '공고문 올리기' 글자 링크(B단계 — 단추 대신 다음 할 일 문구가 재판소 링크)
async function uploadLink(page: Page) {
  await page.getByTestId("tab-check").click();
  if (await page.getByTestId("find-more").count()) await page.getByTestId("find-more").click();
  return page.getByTestId("card-upload").first();
}

async function expectRestored(page: Page, request: import("@playwright/test").APIRequestContext) {
  await expect(page.getByTestId("find-list")).toBeVisible();                       // 찾았던 조회는 다시 찾고, 입력칸은 접힌다
  await expect(page.getByTestId("find-summary")).toContainText("만 28세");
  await page.getByTestId("find-edit").click();
  await expect(field(page, "master.birth_date").locator("input")).toHaveValue("19980301");
  await expect(field(page, "master.income_household").locator("input")).toHaveValue("3,000,000");
  await expect(field(page, "residence_area").locator("select")).toHaveValue("서울특별시");
  await expect(page.getByRole("radio", { name: "임대", exact: true })).toBeChecked();
  await expect(page.getByRole("radio", { name: "전국" })).toBeChecked();
  const profile = {
    schema: "ccj-profile/1",
    master: { birth_date: "1998-03-01", home_self: "무주택", home_household: "무주택", income_household: 3000000,
      assets_household: 50000000, car_household: 0 },
    common: { marital_status: "미혼", household_size: 1, house_head_status: "세대주", residence_area: "서울특별시" },
  };
  const want = await (await request.post(`${API}/find`, {
    data: { profile, at: `${DAY}T12:00:00+09:00`, kind: "임대" },
  })).json();
  for (const s of want.status3_order) await expect(page.getByTestId(`count-${s}`)).toHaveText(String(want.status3_counts[s]));
}

test("재판소에 다녀와도('흥신소 결과로 돌아가기') 입력·거르기가 남고 다시 찾는다 — 결과가 API와 같다", async ({ page, request }) => {
  await fillAndFind(page);
  await (await uploadLink(page)).click();
  await expect(page.getByTestId("from-notice")).toBeVisible();
  await page.getByTestId("back-to-find").click();
  await expect(page).toHaveURL(/\/find$/);
  await expectRestored(page, request);
});

test("브라우저 '뒤로 가기'·메뉴로 돌아와도 남는다", async ({ page, request }) => {
  await fillAndFind(page);
  await page.getByRole("navigation", { name: "대표 메뉴" }).getByRole("link", { name: /재판소/ }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("재판소");
  await page.goBack();
  await expectRestored(page, request);
  await page.getByRole("navigation", { name: "대표 메뉴" }).getByRole("link", { name: /재판소/ }).click();
  await page.getByRole("navigation", { name: "대표 메뉴" }).getByRole("link", { name: "흥신소", exact: true }).click();
  await expectRestored(page, request);
});

test("찾기 전에 다녀오면 입력만 남고(목록은 찾지 않음), 새 탭에는 이어지지 않는다", async ({ page, context }) => {
  await page.goto(`/find?at=${DAY}`);
  await field(page, "master.birth_date").locator("input").fill("1990-07-07");
  await page.getByRole("navigation", { name: "대표 메뉴" }).getByRole("link", { name: /재판소/ }).click();
  await page.getByRole("navigation", { name: "대표 메뉴" }).getByRole("link", { name: "흥신소", exact: true }).click();
  await expect(field(page, "master.birth_date").locator("input")).toHaveValue("19900707");
  await expect(page.getByTestId("find-list")).toHaveCount(0);

  const other = await context.newPage();                                           // 새 탭 = 새 sessionStorage
  await other.goto("/find");
  await expect(other.locator('[data-field="master.birth_date"] input')).toHaveValue("");
  await other.close();
});

test("보관값의 옛 지역 이름(광주광역시)은 되살릴 때 새 이름(전남광주통합특별시)으로 채운다(A안 region_aliases)", async ({ page }) => {
  const NEW = "전남광주통합특별시";
  for (const path of ["/match/form", "/find/form"]) {
    await page.route((u) => u.port === "8765" && u.pathname === path, async (route) => {
      const res = await route.fetch();
      const body = await res.json();
      const other = body.region_groups["그 밖의 시도"] as string[];
      if (!other.includes(NEW)) other.push(NEW);                                     // A안 병합 전 API에도 새 이름을 넣어 둔다
      body.region_aliases = { 광주광역시: NEW, 전라남도: NEW };
      await route.fulfill({ response: res, json: body });
    });
  }
  await page.addInitScript(() => window.sessionStorage.setItem("ccj.find/1", JSON.stringify({
    profile: { schema: "ccj-profile/1", master: { birth_date: "1985-02-02" }, common: { residence_area: "광주광역시" } },
    kind: "둘 다", area: "all", ran: false, at: null,
  })));
  await page.goto("/find");
  await expect(field(page, "master.birth_date").locator("input")).toHaveValue("19850202");
  await expect(field(page, "residence_area").locator("select")).toHaveValue(NEW);
});

test("이 탭에 흥신소 조회가 없으면(새 탭으로 연 재판소·받은 주소) '결과로 돌아가기' 링크를 보이지 않는다 — 빈 화면으로 보내지 않게", async ({ page, context }) => {
  await fillAndFind(page);
  const href = await (await uploadLink(page)).getAttribute("href");
  const other = await context.newPage();                                           // Ctrl+클릭·길게 눌러 새 탭·받은 주소와 같다(새 sessionStorage)
  await other.goto(href!);
  await expect(other.getByTestId("from-notice")).toBeVisible();                    // 안내 상자는 그대로
  await expect(other.getByTestId("back-to-find")).toHaveCount(0);
  await other.close();
  await page.goto(href!);                                                          // 찾았던 탭이면 링크가 있다
  await expect(page.getByTestId("back-to-find")).toBeVisible();
});
