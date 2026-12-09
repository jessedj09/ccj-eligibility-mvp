// 서비스 관리(/admin, 12-08 사용자 결정) — 관리자 계정에만 보이고, 아니면 없는 페이지(404)와 같다. 탭 셋: 공고 현황·사업 판정·이용 집계.
// 관리자 = playwright.config.ts의 CCJ_ADMIN_EMAILS(프로젝트마다 하나). API는 저장소 없이(CCJ_STORE=off) 띄우므로 store=false 화면을 보고,
// 멈춤·켜기 흐름은 중계 응답을 바꿔 끼워 확인한다. 회원 목록은 처리방침 문구 뒤에 열므로 아직 중계하지 않는다.
import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const MAIL_FILE = path.join(__dirname, "..", "test-results", "mail.txt");
const PW = "abcd1234";

async function codeFor(email: string): Promise<string> {
  for (let i = 0; i < 60; i++) {
    const text = fs.existsSync(MAIL_FILE) ? fs.readFileSync(MAIL_FILE, "utf-8") : "";
    const m = text.startsWith(`to=${email}`) ? text.match(/코드는 (\d{6})/) : null;
    if (m) return m[1];
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error("인증 코드 메일이 오지 않았습니다");
}

async function signup(page: Page, email: string) {
  await page.goto("/signup");
  const form = page.getByTestId("signup-form");
  await form.getByLabel("이메일").fill(email);
  const pw = form.locator('input[type="password"]');
  await pw.nth(0).fill(PW);
  await pw.nth(1).fill(PW);
  await form.getByLabel("모두 동의(필수)").check();
  await form.getByRole("button", { name: "인증 코드 받기" }).click();
  await page.getByLabel("인증 코드").fill(await codeFor(email));
  await page.getByRole("button", { name: "가입 완료" }).click();
  await expect(page).toHaveURL(/\/me$/);
}

/** 이 프로젝트의 관리자 계정으로 로그인(처음이면 가입) */
async function asAdmin(page: Page, project: string) {
  const email = `e2e-admin-${project}@example.com`;
  await page.goto("/login");
  const form = page.getByTestId("login-form");
  await form.getByLabel("이메일").fill(email);
  await form.getByLabel("비밀번호").fill(PW);
  await page.getByRole("button", { name: "로그인" }).click();
  if (!(await page.waitForURL(/\/me$/, { timeout: 5000 }).then(() => true).catch(() => false))) await signup(page, email);
}

test("관리자가 아니면 /admin은 없는 페이지(404)이고 '서비스 관리' 링크도 없다", async ({ page }, info) => {
  expect((await page.goto("/admin"))!.status()).toBe(404);                         // 로그인 안 함
  await signup(page, `e2e-plain-${info.project.name}-${Date.now()}@example.com`);
  await expect(page.getByTestId("nav-profile")).toBeVisible();
  await expect(page.getByTestId("nav-admin")).toHaveCount(0);
  expect((await page.goto("/admin"))!.status()).toBe(404);                         // 로그인했지만 관리자 아님
});

test("관리자: 계정 영역 '서비스 관리' → 공고 현황·사업 판정·이용 집계(저장소 없음이면 안내 한 줄, 멈춤·켜기 막음)", async ({ page }, info) => {
  await asAdmin(page, info.project.name);
  await page.getByTestId("nav-admin").click();
  await expect(page).toHaveURL(/\/admin$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("서비스 관리");
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", /noindex/);

  await expect(page.getByTestId("admin-notice-counts")).toContainText("모집 중");
  await expect(page.getByTestId("admin-nostore")).toBeVisible();

  await page.getByRole("tab", { name: "사업 판정" }).click();
  const programs = page.getByTestId("admin-program");
  await expect(programs.first()).toBeVisible();
  expect(await programs.count()).toBeGreaterThan(1);
  await expect(programs.first().getByTestId("admin-program-state")).toHaveText("켜짐");
  await expect(programs.first().getByRole("button", { name: "멈추기" })).toBeDisabled();
  await expect(page.getByTestId("admin-nostore")).toBeVisible();

  await page.getByRole("tab", { name: "이용 집계" }).click();
  await expect(page.getByTestId("admin-usage")).toContainText("최근 14일");
  await expect(page.getByTestId("admin-nostore")).toBeVisible();

  const [scroll, client] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  expect(scroll, "가로 스크롤이 생기면 안 된다").toBeLessThanOrEqual(client);

  // 이 사이트에서 보낸 멈춤 요청은 출처 확인을 지나 API까지 간다 — 저장소가 없어 API가 503(바꾸지 못함)
  const status = await page.evaluate(async () =>
    (await fetch("/api/account/admin/programs/lh.youth_rental/pause", { method: "POST" })).status);
  expect(status).toBe(503);
});

test("멈추기는 한 번 묻고, 취소하면 보내지 않으며, 확인하면 바뀐 상태를 그린다", async ({ page }, info) => {
  await asAdmin(page, info.project.name);
  const item = (paused: boolean) => ({ template: "lh.youth_rental", name: "LH 청년매입임대", compared: 3, same: 3, cautious: 0, danger: 0,
    paused, paused_at: paused ? "2026-12-10T09:00:00+09:00" : null });
  const posts: string[] = [];
  await page.route("**/api/account/admin/programs", (route) => route.fulfill({ json: { store: true, items: [item(false)] } }));
  await page.route("**/api/account/admin/programs/*/pause", (route) => {
    posts.push(route.request().url());
    return route.fulfill({ json: { template: "lh.youth_rental", paused: true, items: [item(true)] } });
  });
  await page.goto("/admin");
  await page.getByRole("tab", { name: "사업 판정" }).click();
  const row = page.getByTestId("admin-program");
  await expect(row.getByTestId("admin-program-state")).toHaveText("켜짐");

  page.once("dialog", (d) => d.dismiss());
  await row.getByRole("button", { name: "멈추기" }).click();
  await expect(row.getByTestId("admin-program-state")).toHaveText("켜짐");
  expect(posts).toHaveLength(0);

  let asked = "";
  page.once("dialog", (d) => { asked = d.message(); return d.accept(); });
  await row.getByRole("button", { name: "멈추기" }).click();
  await expect(row.getByTestId("admin-program-state")).toHaveText("멈춤 (2026-12-10)");
  await expect(row.getByRole("button", { name: "다시 켜기" })).toBeEnabled();
  expect(asked).toContain("LH 청년매입임대");
  expect(posts).toHaveLength(1);
});

test("중계: 관리 기능을 바꾸는 요청은 이 사이트에서 보낸 것만(다른 출처 403), 회원 목록은 아직 열지 않는다(404)", async ({ request }) => {
  const evil = await request.post("/api/account/admin/programs/lh.youth_rental/pause", { headers: { Origin: "https://evil.example" } });
  expect(evil.status()).toBe(403);
  expect((await request.get("/api/account/admin/members")).status()).toBe(404);
  expect((await request.get("/api/account/admin/notices")).status()).toBe(404);  // 로그인 안 함 — API가 404
});
