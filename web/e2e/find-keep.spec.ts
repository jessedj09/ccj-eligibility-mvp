// 과제 ②-B(2026-12-06 사용자 결정) — 같은 탭에서 재판소에 다녀와도 흥신소 입력·거르기가 남고, 찾았던 조회면 다시 찾는다.
// 보관은 sessionStorage(탭을 닫으면 지워짐) — 새 탭에는 이어지지 않는다. 결과는 보관하지 않고 다시 찾아 API와 같아야 한다.
// v5 F3-1: 첫 입력은 4단계 — 찾은 조회는 같은 탭 보관값(seedFind)으로 만들고, 되살린 값은 4단계 칸에서 본다.
import { expect, test, type Page } from "@playwright/test";
import { seedFind } from "./steps";

const API = "http://127.0.0.1:8765";
const DAY = "2026-11-10";

const PROFILE = {
  schema: "ccj-profile/1",
  master: { birth_date: "1998-03-01", home_self: "무주택", home_household: "무주택", income_household: 3000000,
    assets_household: 50000000, car_household: 0 },
  common: { marital_status: "미혼", household_size: 1, house_head_status: "세대주", residence_area: "서울특별시",
    has_subscription_account: false, children_birth_dates: [] },
};

async function fillAndFind(page: Page) {
  await seedFind(page, `/find?at=${DAY}`, { profile: PROFILE, kind: "임대", area: "all" });
}

// 되살리는 렌더에서 보관 효과가 옛 값(빈 칸)과 '찾았음'을 함께 써 두면, 그 틈에 새로고침·이동할 때 빈 입력으로 다시 찾는다(CI에서 본 실패)
test("되살릴 때 보관값을 빈 입력으로 한 번도 덮지 않는다 — 흥신소가 쓰는 보관값은 모두 되살린 조건", async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as { __kept: string[] };
    w.__kept = [];
    const set = Storage.prototype.setItem;
    Storage.prototype.setItem = function (k: string, v: string) {
      if (k === "ccj.find/1") w.__kept.push(v);
      return set.call(this, k, v);
    };
  });
  await fillAndFind(page);
  const writes = await page.evaluate(() => (window as unknown as { __kept: string[] }).__kept);
  expect(writes.length).toBeGreaterThan(0);
  for (const w of writes) {
    const k = JSON.parse(w);
    expect(k.profile.master?.birth_date, w).toBe(PROFILE.master.birth_date);
    expect(k.kind).toBe("임대");
  }
});

// '확인 필요' 칸의 첫 '공고문 올리기' 글자 링크(B단계 — 단추 대신 다음 할 일 문구가 재판소 링크)
async function uploadLink(page: Page) {
  await page.getByTestId("tab-check").click();
  if (await page.getByTestId("find-more").count()) await page.getByTestId("find-more").click();
  return page.getByTestId("card-upload").first();
}

async function expectRestored(page: Page, request: import("@playwright/test").APIRequestContext) {
  await expect(page.getByTestId("find-list")).toBeVisible();                       // 찾았던 조회는 다시 찾고, 입력 단계는 접힌다
  await expect(page.getByTestId("find-summary")).toContainText("만 28세");
  await expect(page.getByTestId("find-summary")).toContainText("전국 임대");      // 되살린 지역·임대/분양
  const want = await (await request.post(`${API}/find`, {
    data: { profile: PROFILE, at: `${DAY}T12:00:00+09:00`, kind: "임대" },
  })).json();
  for (const s of want.status3_order) await expect(page.getByTestId(`count-${s}`)).toHaveText(String(want.status3_counts[s]));
  await page.getByTestId("find-edit").click();                                     // 4단계 칸에 값이 그대로
  await expect(page.locator("#step-birth")).toHaveValue("19980301");
  await page.getByTestId("step-next").click();
  await page.getByTestId("step-next").click();
  await expect(page.getByTestId("income-exact")).toHaveValue("3,000,000");
  await page.getByTestId("step-next").click();
  await expect(page.getByTestId("step-region")).toHaveValue("서울특별시");
  await expect(page.getByTestId("step-area").getByRole("radio", { name: "전국" })).toHaveAttribute("aria-checked", "true");
  await expect(page.getByTestId("step-kind").getByRole("radio", { name: "임대", exact: true })).toHaveAttribute("aria-checked", "true");
  await page.getByRole("button", { name: "이전 질문" }).click();                   // (돌아가는 길) 첫 질문에서 결과로
  await page.getByRole("button", { name: "이전 질문" }).click();
  await page.getByRole("button", { name: "이전 질문" }).click();
  await page.getByRole("button", { name: "결과로 돌아가기" }).click();
  await expect(page.getByTestId("find-list")).toBeVisible();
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
  await page.locator("#step-birth").fill("19900707");
  await page.locator("#step-birth").blur();                                         // 휴대폰은 글자를 넣는 동안 아래 메뉴가 숨는다 — 입력을 마친 뒤(키보드를 내린 뒤) 메뉴로
  await page.getByRole("navigation", { name: "대표 메뉴" }).getByRole("link", { name: /재판소/ }).click();
  await page.getByRole("navigation", { name: "대표 메뉴" }).getByRole("link", { name: "흥신소", exact: true }).click();
  await expect(page.locator("#step-birth")).toHaveValue("19900707");
  await expect(page.getByTestId("find-list")).toHaveCount(0);

  const other = await context.newPage();                                           // 새 탭 = 새 sessionStorage
  await other.goto("/find");
  await expect(other.locator("#step-birth")).toHaveValue("");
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
  await expect(page.locator("#step-birth")).toHaveValue("19850202");
  await page.getByTestId("step-next").click();
  await page.getByTestId("step-next").click();
  await page.getByRole("radio", { name: /잘 모르겠어요/ }).click();
  await page.getByTestId("step-next").click();
  await expect(page.getByTestId("step-region")).toHaveValue(NEW);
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
