// 청약 흥신소 주 흐름(2026-11-11) — 기본 조건 → 지금 모집 중인 공고 목록(판정 API /find). 화면 결과는 API를 직접 부른 결과와 같아야 한다.
// 수집 공고는 표본(tests/fixtures/live/find_rows.json — playwright.config의 CCJ_LIVE_FIXTURE)으로, 기준일은 ?at=2026-11-10.
// v5 F3-1: 첫 입력은 4단계(e2e/find-steps.spec.ts)라, 자세한 조건으로 보는 시험은 같은 탭에서 쓰던 조회를 넣어 두고 연다(seedFind).
import { expect, test, type Page } from "@playwright/test";
import { editToLast, seedFind, walkSteps } from "./steps";

const API = "http://127.0.0.1:8765";
const DAY = "2026-11-10";
const AT = `${DAY}T12:00:00+09:00`;

// 가구원수·청약통장·자녀는 답한 값으로 넣는다(4단계에서 묻지 않아 비워 두면 null로 보낸다 — 여기서는 API에 보낸 PROFILE과 같게)
const PROFILE = {
  schema: "ccj-profile/1",
  master: { birth_date: "1998-03-01", home_self: "무주택", home_household: "무주택", income_household: 3000000, income_self: null,
    assets_household: 50000000, assets_self: null, car_household: 0, car_self: null },
  common: { marital_status: "미혼", household_size: 1, house_head_status: "세대주", residence_area: "서울특별시",
    has_subscription_account: false, children_birth_dates: [] },
};

// 자세한 조건(PROFILE)·전국으로 찾은 결과를 연다
async function openYouth(page: Page, profile: unknown = PROFILE) {
  await seedFind(page, `/find?at=${DAY}`, { profile, area: "all", at: AT });
}

const S3 = ["eligible", "check", "unlikely"] as const;
type Find = { questions: { field: string; label: string; notices: number }[]; status3_order: string[]; status3_counts: Record<string, number>; status3_keys: Record<string, string[]>; unjudged_count: number;
  items: { key: string; status3: string | null; info?: { deposit?: number[] } | null; hint: string | null; next_action: { kind: string; text: string; fields: { field: string; label: string }[] } | null }[] };
const ASK_SHORT = "추가 질문에 답하면 다시 판정해요";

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
  await openYouth(page);
  await expect(page.getByTestId("find-steps")).toHaveCount(0);                    // 입력 단계는 접히고 결과만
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

  // 조건 수정 → 4단계 첫 질문에 값이 남아 있다, 뒤로 가면 결과로
  await page.getByTestId("find-edit").click();
  await expect(page.locator("#step-birth")).toHaveValue("19980301");
  await page.getByRole("button", { name: "결과로 돌아가기" }).click();
  await expect(page.getByTestId("find-list")).toBeVisible();
});

test("확인 필요 카드: 다음 할 일이 API와 같고(정보가 더 필요하면 남은 조건 칩 + 짧은 안내), 공고문 올리기만 재판소 글자 링크(단추 없음)", async ({ page, request }) => {
  await openYouth(page);
  const want: Find = await (await request.post(`${API}/find`, { data: { profile: PROFILE, at: AT } })).json();
  test.skip(!want.status3_counts.check, "표본에 확인 필요 카드가 없다");
  await openTab(page, "check");
  const asked = new Set(want.questions.map((q) => q.field));                     // 남은 조건이 모두 추가 질문 칸에 있을 때만 짧은 문장
  const byKey = new Map(want.items.map((c) => [c.key, c]));
  for (const k of want.status3_keys.check) {
    const card = page.locator(`[data-testid="find-card"][data-key="${k}"]`);
    const n = byKey.get(k)!.next_action!;
    if (n.kind === "info") {                                                       // 남은 조건 이름은 칩에, 문장은 짧게
      await expect(card.getByTestId("card-left").getByRole("listitem")).toHaveText(n.fields.map((f) => f.label));
      await expect(card.getByTestId("card-next")).toHaveText(n.fields.every((f) => asked.has(f.field)) ? ASK_SHORT : n.text);
    } else {
      await expect(card.getByTestId("card-status")).toContainText(n.text);
      await expect(card.getByTestId("card-left")).toHaveCount(0);
    }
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
  await openYouth(page);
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
  await openYouth(page);
  await expect(page.getByTestId("find-all-unjudged")).toBeVisible();
  for (const s of S3) await expect(page.getByTestId(`tab-${s}`)).toBeDisabled();
  await expect(page.getByTestId("group-unjudged")).toBeVisible();
});

test("서버가 끝내 답하지 않으면 90초 뒤 안내하고 끝없이 기다리지 않는다", async ({ page }) => {
  await page.clock.install();
  await page.route((u) => u.port === "8765" && u.pathname === "/find", () => {});   // 응답하지 않는 서버
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page);
  await page.getByTestId("step-next").click();
  await expect(page.getByTestId("find-wait")).toBeVisible();                       // 기다림 화면(F3-2)
  await expect(page.getByTestId("wait-step-2")).toHaveAttribute("data-state", "now");
  await page.clock.fastForward(91_000);
  await expect(page.getByRole("alert").filter({ hasText: "90초 동안 응답하지 않았습니다" })).toBeVisible();
  await expect(page.getByTestId("find-wait")).toHaveCount(0);                      // 기다림 화면을 닫고 마지막 질문으로
  await expect(page.getByTestId("step-next")).toBeEnabled();                         // 원래 버튼으로 다시 누른다
  await expect(page.getByTestId("step-next")).toHaveText("공고 찾기");
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("결과 화면에는 거르기가 없고, 지역·임대/분양은 4번째 질문 아래에서 골라 '공고 찾기'로 반영한다(v5 F3-3a B안)", async ({ page, request }) => {
  await openYouth(page);
  await expect(page.getByTestId("find-filters")).toHaveCount(0);
  await expect(page.getByRole("radio", { name: "분양", exact: true })).toHaveCount(0);  // 결과 화면에 고르는 칸이 없다
  await expect(page.getByTestId("find-summary")).toContainText("전국 임대·분양");      // 조건 한 줄에 찾은 범위
  let calls = 0;
  page.on("request", (r) => { if (r.url().endsWith("/find") && r.method() === "POST") calls++; });
  await editToLast(page);
  await expect(page.getByTestId("step-area").getByRole("radio", { name: "전국" })).toHaveAttribute("aria-checked", "true");
  await page.getByTestId("step-kind").getByRole("radio", { name: "분양", exact: true }).click();
  await page.getByTestId("step-area").getByRole("radio", { name: "수도권" }).click();
  expect(calls).toBe(0);                                                            // 고르기만 해서는 찾지 않는다
  const sent = page.waitForRequest((r) => r.url().endsWith("/find") && r.method() === "POST");
  await page.getByTestId("step-next").click();
  const body = (await sent).postDataJSON();
  expect(body).toMatchObject({ kind: "분양", regions: ["서울특별시", "경기도", "인천광역시"] });
  const cap: Find = await (await request.post(`${API}/find`, { data: { profile: PROFILE, at: AT, kind: "분양", regions: ["서울특별시", "경기도", "인천광역시"] } })).json();
  await expectCounts(page, cap);
  await expect(page.getByTestId("find-summary")).toContainText("수도권 분양");
});

// v5 F3-3b(12-12 사용자 결정): 추가 질문은 모든 탭 아래 한 줄 안내 — '질문 답하기'를 누르면 그 자리에 질문 칸이 열린다
test("추가 질문은 모든 칸 아래 한 줄 안내의 '질문 답하기'로 열고, 값을 넣어도 사라지지 않다가 다시 판정하면 답한 항목만 빠진다", async ({ page, request }) => {
  const noCar = { ...PROFILE, master: { ...PROFILE.master, car_household: null } };                  // 자동차 가액 모름 → 그 항목을 묻는다
  await openYouth(page, noCar);
  const before: Find = await (await request.post(`${API}/find`, { data: { profile: noCar, at: AT } })).json();
  const ask = page.getByTestId("find-ask");
  for (const s of S3) {
    if (!before.status3_counts[s]) continue;
    await page.getByTestId(`tab-${s}`).click();
    await expect(ask).toContainText(`추가 질문 ${before.questions.length}개에 답하면 ‘확인 필요’ ${before.status3_counts.check}건을 다시 판정해요`);
    expect(await page.evaluate((s) => {                                             // 카드 목록 아래
      const panel = document.querySelector(`[data-testid="panel-${s}"]`)!, box = document.querySelector('[data-testid="find-ask"]')!;
      return Boolean(panel.compareDocumentPosition(box) & Node.DOCUMENT_POSITION_FOLLOWING);
    }, s)).toBe(true);
  }
  await expect(page.getByTestId("find-questions")).toHaveCount(0);                 // 누르기 전에는 닫혀 있다
  await page.getByTestId("find-ask-open").click();
  const q = page.getByTestId("find-questions");
  await expect(q).toBeVisible();
  await expect(ask).toHaveCount(0);                                                  // 안내 자리에 질문 칸
  await expect(q.getByRole("heading")).toContainText("더 알려 주시면");
  const car = q.locator('[data-field="master.car_household"] input');
  await car.fill("0");
  await expect(q.locator('[data-field="master.car_household"]')).toBeVisible();  // 넣는 순간 사라지지 않는다
  await q.getByTestId("find-rejudge").click();
  const want: Find = await (await request.post(`${API}/find`, { data: { profile: PROFILE, at: AT } })).json();
  await expectCounts(page, want);
  await expect(page.locator('[data-testid="find-questions"] [data-field="master.car_household"]')).toHaveCount(0);  // 답한 항목만 빠진다
  await expect(page.getByTestId("find-steps")).toHaveCount(0);                   // 다시 판정해도 결과 화면 그대로
});

// '판결문 보기'는 재판소가 열 수 있는 공고에만(12-12 결정) — 등록 공고는 notice_id, 올려서 분석한 공고는 sha256(판정 세션 find-sha).
// 충족한 조건 칩은 서버 met(find-met)이 있을 때만 — 비었거나 없으면 그리지 않는다
test("'판결문 보기'는 재판소가 열 수 있는 공고에만 있고, 충족한 조건은 서버가 준 것만 칩으로 보인다", async ({ page }) => {
  const SHA = "ab".repeat(32);
  let tab = "", keys: string[] = [];
  await page.route((u) => u.port === "8765" && u.pathname === "/find", async (route) => {
    const res = await route.fetch();
    const body = await res.json();
    tab = body.status3_order.find((s: string) => body.status3_keys[s].length >= 3);
    keys = body.status3_keys[tab].slice(0, 3);
    const [a, b, c] = keys.map((k) => body.items.find((x: { key: string }) => x.key === k));
    Object.assign(a, { registered_id: "N1", sha256: null, met: ["무주택", "소득"] });
    Object.assign(b, { registered_id: null, sha256: SHA, met: [] });
    Object.assign(c, { registered_id: null, sha256: null });
    delete c.met;
    await route.fulfill({ response: res, json: body });
  });
  await openYouth(page);
  expect(tab).not.toBe("");
  await page.getByTestId(`tab-${tab}`).click();
  const card = (k: string) => page.locator(`[data-testid="find-card"][data-key="${k}"]`);
  await expect(card(keys[0]).getByTestId("card-court")).toHaveAttribute("href", "/court?notice_id=N1");
  await expect(card(keys[0]).getByTestId("card-met").getByRole("listitem")).toHaveText(["무주택", "소득"]);
  await expect(card(keys[1]).getByTestId("card-court")).toHaveAttribute("href", `/court?sha256=${SHA}`);
  await expect(card(keys[1]).getByTestId("card-met")).toHaveCount(0);
  await expect(card(keys[2]).getByTestId("card-court")).toHaveCount(0);
  await expect(card(keys[2]).getByTestId("card-met")).toHaveCount(0);
  await card(keys[0]).getByTestId("card-court").click();
  await expect(page).toHaveURL(/\/court\?notice_id=N1$/);
});

// 확인 필요 카드의 칩 줄: ✓ 맞는 조건(met) · ? 남은 조건(next_action 'info'의 fields) — 확인할 것이 무엇인지 한눈에(12-12 사용자 승인)
test("확인 필요 카드는 맞는 조건(✓)과 남은 조건(?)을 한 줄 칩으로 보이고, 남은 조건이 모두 추가 질문에 있을 때만 아래 문장을 짧게", async ({ page }) => {
  let keys: string[] = [];
  await page.route((u) => u.port === "8765" && u.pathname === "/find", async (route) => {
    const res = await route.fetch();
    const body = await res.json();
    const check = body.status3_keys.check as string[];
    const others = (["eligible", "unlikely"] as const).flatMap((s) => body.status3_keys[s] as string[]);
    keys = [...check.slice(0, 5)];
    const at = (k: string) => body.items.find((x: { key: string }) => x.key === k);
    while (keys.length < 5 && others.length) {                                       // 표본 확인 필요 카드가 모자라면 다른 칸 카드를 옮겨 쓴다
      const k = others.shift()!;
      for (const s of ["eligible", "unlikely"]) body.status3_keys[s] = body.status3_keys[s].filter((x: string) => x !== k);
      body.status3_keys.check.push(k);
      Object.assign(at(k), { status3: "check", hint: null, hint_text: null });
      keys.push(k);
    }
    for (const s of ["eligible", "check", "unlikely"]) body.status3_counts[s] = body.status3_keys[s].length;
    const [a, b, c, d, e] = keys.map(at);
    Object.assign(a, { met: ["무주택", "소득"], hint: null, hint_text: null,
      next_action: { kind: "info", text: "총자산·자동차를 알려 주시면 판정합니다.", fields: [{ field: "total_assets", label: "총자산" }, { field: "car_value", label: "자동차" }] } });
    Object.assign(b, { met: [], hint: null, hint_text: null,
      next_action: { kind: "info", text: "가구원수를 알려 주시면 판정합니다.", fields: [{ field: "household_size", label: "가구원수" }] } });
    Object.assign(c, { met: ["무주택"], hint: null, hint_text: null, next_action: { kind: "source", text: "공고문 7쪽 조건을 확인하세요.", fields: [] } });
    Object.assign(d, { met: [], hint: null, hint_text: null,                       // 남은 조건이 질문 칸에 없음 → 답해도 이 카드는 다시 판정되지 않으니 서버 문장
      next_action: { kind: "info", text: "주거급여 수급 여부를 알려 주시면 판정합니다.", fields: [{ field: "housing_benefit_status", label: "주거급여 수급 여부" }] } });
    Object.assign(e, { met: [], hint: null, hint_text: null,                       // 일부만 질문 칸에 있음 → 서버 문장
      next_action: { kind: "info", text: "총자산·청약통장을 알려 주시면 판정합니다.", fields: [{ field: "total_assets", label: "총자산" }, { field: "has_subscription_account", label: "청약통장" }] } });
    body.questions = [{ field: "total_assets", label: "총자산", notices: 2 }, { field: "car_value", label: "자동차", notices: 1 },
      { field: "household_size", label: "가구원수", notices: 1 }];
    await route.fulfill({ response: res, json: body });
  });
  await openYouth(page, { ...PROFILE, common: { ...PROFILE.common, household_size: null } });   // 가구원수는 비워 둔다 — 질문 칸에 나온다
  expect(keys).toHaveLength(5);
  await expect(page.getByTestId("find-ask")).toBeVisible();
  await openTab(page, "check");
  const card = (k: string) => page.locator(`[data-testid="find-card"][data-key="${k}"]`);
  const [a, b, c, d, e] = keys.map(card);
  await expect(a.getByTestId("card-met").getByRole("listitem")).toHaveText(["무주택", "소득"]);
  await expect(a.getByTestId("card-left").getByRole("listitem")).toHaveText(["총자산", "자동차"]);
  await expect(a.getByRole("list", { name: "남은 조건" })).toBeVisible();
  await expect(a.getByTestId("card-next")).toHaveText(ASK_SHORT);
  const mBox = (await a.getByTestId("card-met").boundingBox())!;                     // ✓ 다음에 ? (같은 줄이거나 다음 줄)
  const lBox = (await a.getByTestId("card-left").boundingBox())!;
  expect(lBox.y > mBox.y + 2 || lBox.x > mBox.x).toBe(true);
  await expect(b.getByTestId("card-met")).toHaveCount(0);                           // 맞는 조건이 없으면 남은 조건만
  await expect(b.getByTestId("card-left").getByRole("listitem")).toHaveText(["가구원수"]);
  await expect(b.getByTestId("card-next")).toHaveText(ASK_SHORT);
  await expect(c.getByTestId("card-met").getByRole("listitem")).toHaveText(["무주택"]);   // 원문 확인 등은 칩 없이 문장 그대로
  await expect(c.getByTestId("card-left")).toHaveCount(0);
  await expect(c.getByTestId("card-next")).toHaveText("공고문 7쪽 조건을 확인하세요.");
  await expect(d.getByTestId("card-left").getByRole("listitem")).toHaveText(["주거급여 수급 여부"]);
  await expect(d.getByTestId("card-next")).toHaveText("주거급여 수급 여부를 알려 주시면 판정합니다.");
  await expect(e.getByTestId("card-left").getByRole("listitem")).toHaveText(["총자산", "청약통장"]);
  await expect(e.getByTestId("card-next")).toHaveText("총자산·청약통장을 알려 주시면 판정합니다.");
});

test("흥신소에는 '자세히' 링크가 없고(액션 최소화), /find/all은 주소로 그대로 열린다", async ({ page }) => {
  await page.goto("/find");
  await expect(page.getByTestId("step-next")).toBeVisible();
  await expect(page.getByRole("link", { name: "자세히" })).toHaveCount(0);
  await expect(page.locator('a[href="/find/all"]')).toHaveCount(0);
  await page.goto("/find/all");
  await expect(page.getByRole("button", { name: "전체 공고 판정" })).toBeVisible();
});

test("휴대폰: 목록이 가로로 넘치지 않고, 찾으면 목록으로 스크롤한다", async ({ page, isMobile }) => {
  test.skip(!isMobile, "휴대폰 화면 전용");
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page);
  await page.getByTestId("step-next").click();
  await expect(page.getByTestId("find-list")).toBeInViewport();
  const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(over).toBeLessThanOrEqual(1);
});
