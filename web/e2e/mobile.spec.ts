// 휴대폰 화면(1단 배치)과 서버 시동 안내. 판정 흐름 자체는 judge·find 점검이 PC·휴대폰 둘 다에서 확인한다.
import { expect, test, type Page } from "@playwright/test";
import { openNotice } from "./notice";

const API = "http://127.0.0.1:8765";

async function noSideScroll(page: Page) {
  const [scroll, client] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  expect(scroll, "가로 스크롤이 생기면 안 된다").toBeLessThanOrEqual(client);
}

test("휴대폰: 공고 판정 — 가로 넘침 없이 1단으로 쌓이고, 판정하면 결과로 스크롤한다", async ({ page, isMobile }) => {
  test.skip(!isMobile, "휴대폰 화면 전용");
  await page.goto("/court");
  await noSideScroll(page);
  await openNotice(page, "N12");
  await page.getByRole("button", { name: "청년", exact: true }).click();
  // 입력란은 1열: 두 항목의 왼쪽 끝이 같다
  const a = await page.locator('[data-field="age"]').boundingBox();
  const b = await page.locator('[data-field="marital_status"]').boundingBox();
  expect(Math.abs(a!.x - b!.x)).toBeLessThan(2);
  await page.getByRole("radio", { name: "만 나이" }).check();
  await page.getByRole("spinbutton", { name: "만 나이" }).fill("50");
  await page.getByRole("button", { name: "판정하기" }).click();
  await expect(page.getByTestId("result-title")).toContainText("지원 불가");
  await expect(page.getByTestId("result-title")).toBeInViewport();
  await noSideScroll(page);
});

test("휴대폰: 공고 찾기 — 판정하면 결과로 스크롤하고, 결과·What-if도 가로로 넘치지 않는다", async ({ page, isMobile }) => {
  test.skip(!isMobile, "휴대폰 화면 전용");
  await page.goto("/find/all");
  await noSideScroll(page);
  await page.locator('[data-field="master.birth_date"] input').fill("1996-01-01");
  await page.locator('[data-field="master.income_household"] input').fill("4000000");
  await page.getByRole("button", { name: "전체 공고 판정" }).click();
  await expect(page.getByTestId("match-result")).toBeVisible();
  await expect(page.getByText("접수 상태", { exact: true })).toBeInViewport();
  await page.getByRole("radio", { name: "전체 공고(마감 포함)" }).check();
  await page.getByTestId("match-card").first().locator("summary").click();
  await page.getByRole("button", { name: "시나리오로 비교" }).click();
  await page.getByRole("radio", { name: "혼인신고를 하면" }).check();
  await noSideScroll(page);
});

test("서버가 늦게 깨어나면 '서버 시동 중' 안내(돌아가는 모래시계)를 보이고, 응답이 오면 감춘다", async ({ page }) => {
  // 잠든 서버를 흉내 낸다: 화면을 열 때 보내는 깨우기 요청(/health)을 4초 늦춘다
  await page.route(`${API}/health`, async (route) => {
    await new Promise((r) => setTimeout(r, 4000));
    await route.continue();
  });
  await page.goto("/court");
  await expect(page.getByTestId("server-waking")).toContainText("서버 시동 중입니다. 잠시만 기다려주세요.");
  // 로딩 중임을 알리는 모래시계 — 돌아가는 애니메이션이 걸려 있다
  const anim = await page.getByTestId("hourglass").evaluate((el) => getComputedStyle(el).animationName);
  expect(anim).toBe("hourglass-turn");
  await expect(page.getByTestId("server-waking")).toHaveCount(0, { timeout: 15_000 });
  // 깨어난 뒤의 요청에는 안내하지 않는다
  await openNotice(page, "N12");
  await expect(page.getByTestId("server-waking")).toHaveCount(0);
});

test("이용 안내: 판정 범위·한계·개인정보 처리를 보이고, 화면 아래에서 갈 수 있다", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("contentinfo").getByRole("link", { name: "서비스 소개" }).click();
  await expect(page.getByRole("heading", { name: "이용 안내" })).toBeVisible();
  await expect(page.getByText("판정에 입력한 조건(나이·소득·자산 등)은 저장하지 않습니다.")).toBeVisible();
  await expect(page.getByText("최종 자격은 공고 기관(LH·SH)의 서류 심사로 확정")).toBeVisible();
  await noSideScroll(page);
});


test("상단: 로고와 대표 메뉴(흥신소·재판소 — 텍스트만, v5), 로그인 전에는 로그인만 있고 '내 조건'이 없으며 /me는 로그인 화면으로", async ({ page }) => {
  await page.goto("/court");
  await expect(page).toHaveTitle("청약 포청천 — 청약 지원자격 판정 AI");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("재판소");
  await expect(page.getByRole("navigation", { name: "대표 메뉴" })).not.toContainText("⚖️");
  const menu = page.getByRole("navigation", { name: "대표 메뉴" }).getByRole("link");     // 순서: 흥신소 → 재판소(v5, 12-12)
  await expect(menu).toHaveCount(2);                                                         // 내 조건은 로그인 뒤 계정 영역에만(베타 A단계)
  await expect(menu.nth(0)).toHaveAttribute("href", "/find");
  await expect(menu.nth(1)).toHaveAttribute("href", "/court");
  await expect(menu.nth(1)).toHaveAttribute("aria-current", "page");                        // 지금 보는 메뉴
  await expect(page.getByTestId("account-nav")).toBeVisible();
  await expect(page.getByTestId("account-nav").getByRole("link")).toHaveText(["로그인"]);   // 회원가입은 로그인 화면에서(12-12)
  await expect(page.getByTestId("nav-profile")).toHaveCount(0);
  await expect(page.locator('a[href="/me"]')).toHaveCount(0);
  await page.getByRole("navigation", { name: "대표 메뉴" }).getByRole("link", { name: "흥신소", exact: true }).click();
  await expect(page.getByTestId("find-steps")).toBeVisible();                              // 흥신소는 첫 입력 단계부터(v5 F3-1)
  await page.goto("/me");                                                                   // 주소로 바로 오면 로그인으로
  await expect(page).toHaveURL(/\/login\?next=/);
  await expect(page.getByRole("heading", { name: "로그인" })).toBeVisible();
  await noSideScroll(page);
});

// v5 F3-3c(12-12 사용자 결정): 휴대폰은 앱처럼 아래 메뉴(흥신소·재판소·로그인) — 머리띠에는 로고만, 넓은 화면은 그대로 머리띠 메뉴
test("휴대폰: 메뉴는 화면 아래 3칸(흥신소·재판소·로그인)에 붙어 있고, 머리띠에는 로고만 — 바닥글과 입력 단계 버튼을 가리지 않는다", async ({ page, isMobile }) => {
  await page.goto("/court");
  const nav = page.getByTestId("site-nav");
  const vh = page.viewportSize()!.height;
  const box = (await nav.boundingBox())!;
  if (!isMobile) {                                                                   // 넓은 화면: 머리띠 안
    const head = (await page.locator("header").boundingBox())!;
    expect(box.y + box.height).toBeLessThanOrEqual(head.y + head.height);
    return;
  }
  expect(Math.round(box.y + box.height)).toBe(vh);                                  // 화면 맨 아래
  await expect(nav.getByRole("link")).toHaveText(["흥신소", "재판소", "로그인"]);
  await expect(nav.getByRole("link", { name: "재판소" })).toHaveAttribute("aria-current", "page");
  expect((await page.locator("header").boundingBox())!.height).toBeLessThanOrEqual(60);   // 머리띠는 로고 한 줄
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));          // 바닥글 마지막 줄이 메뉴 위에 보인다
  await page.waitForTimeout(200);
  const last = (await page.getByRole("link", { name: "개인정보처리방침" }).boundingBox())!;
  expect(last.y + last.height).toBeLessThanOrEqual((await nav.boundingBox())!.y);
  expect(await page.evaluate(() => {                                                 // 메뉴 자리도 바닥글(흑적) — 아래에 밝은 띠가 남지 않게
    const f = document.querySelector("footer")!;
    return document.documentElement.scrollHeight - (f.getBoundingClientRect().bottom + window.scrollY);
  })).toBeLessThanOrEqual(1);

  await nav.getByRole("link", { name: "흥신소" }).click();                           // 입력 단계의 '다음'은 메뉴 바로 위
  await expect(nav.getByRole("link", { name: "흥신소" })).toHaveAttribute("aria-current", "page");
  const next = (await page.getByTestId("step-next").boundingBox())!;
  expect(next.y + next.height).toBeLessThanOrEqual((await nav.boundingBox())!.y);
  // 글자를 넣는 동안(키보드가 올라온 동안)은 메뉴를 숨기고 버튼 줄을 맨 아래로 — 키보드 위로 올라와 입력칸을 가리지 않게(검토 권고)
  const bar = page.getByTestId("step-next").locator("..");
  const bottom = () => bar.evaluate((el) => getComputedStyle(el).bottom);
  expect(await bottom()).toBe("70px");
  await page.locator("#step-birth").focus();
  await expect(nav).toBeHidden();
  expect(await bottom()).toBe("0px");
  await page.locator("#step-birth").blur();                                         // 다시 보이는 것은 0.3초 뒤(누른 단추를 메뉴가 가로채지 않게)
  await expect(nav).toBeVisible();
  await expect.poll(bottom).toBe("70px");
  await nav.getByRole("link", { name: "로그인" }).click();
  await expect(page).toHaveURL(/\/login\?next=%2Ffind/);
  await expect(nav.getByRole("link", { name: "로그인" })).toHaveAttribute("aria-current", "page");
});
