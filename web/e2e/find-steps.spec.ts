// 흥신소 첫 입력 4단계(v5 F3-1, 2026-12-12 사용자 결정) — 생년월일 → 혼인 → 한 달 소득 → 사는 곳·집.
// 묻지 않은 가구원수·청약통장·맞벌이·자녀는 null로 보내고(키를 빼면 엔진 기본값으로 판정), 소득 '대략 고르기'는 범위 키(B2 계약)로 보낸다.
// 추가 질문의 예·아니오(맞벌이·청약통장)는 '예 / 아니오 / 잘 모르겠어요' — 모르겠어요는 계속 null(12-13).
// 화면 결과는 화면이 보낸 요청을 API에 그대로 보낸 결과와 같아야 한다.
import { expect, test, type Page, type Request } from "@playwright/test";
import { openQuestions, seedFind, walkSteps } from "./steps";

const API = "http://127.0.0.1:8765";
const DAY = "2026-11-10";
const isFind = (r: Request) => new URL(r.url()).port === "8765" && new URL(r.url()).pathname === "/find" && r.method() === "POST";

type Body = { profile: { master: Record<string, unknown>; common: Record<string, unknown> }; [k: string]: unknown };
async function expectSameAsApi(page: Page, request: import("@playwright/test").APIRequestContext, body: Body) {
  const want = await (await request.post(`${API}/find`, { data: body })).json();
  for (const s of ["eligible", "check", "unlikely"]) await expect(page.getByTestId(`count-${s}`)).toHaveText(String(want.status3_counts[s]));
}

test("4단계: 진행 칸·안내·뒤로 가기, 마치면 찾고 — 뺀 항목은 null, 소득은 범위 키로 보내며 결과가 API와 같다", async ({ page, request }) => {
  await page.goto(`/find?at=${DAY}`);
  const next = page.getByTestId("step-next");
  const progress = page.getByTestId("step-progress");
  await expect(progress).toHaveAttribute("aria-valuenow", "1");
  await expect(page.getByTestId("step-title")).toHaveText("생년월일을 알려 주세요");
  await expect(page.getByTestId("step-back")).toBeHidden();                        // 첫 질문에는 뒤로 갈 곳이 없다
  await expect(page.locator("[data-field]")).toHaveCount(0);                       // 예전 한 화면 양식은 없다
  await next.click();
  await expect(page.getByRole("alert").filter({ hasText: "생년월일" })).toBeVisible();
  await page.locator("#step-birth").fill("19980301");
  await next.click();

  await expect(progress).toHaveAttribute("aria-valuenow", "2");
  await expect(page.getByRole("radio", { name: "미혼", exact: true })).toHaveAttribute("aria-checked", "true");   // 서버 기본값
  await page.getByRole("radio", { name: "결혼했어요(혼인신고)" }).click();
  await next.click();
  await expect(page.getByRole("alert").filter({ hasText: "혼인신고일" })).toBeVisible();
  await page.getByRole("radio", { name: "미혼", exact: true }).click();
  await expect(page.locator("#step-marriage")).toHaveCount(0);
  await next.click();

  await expect(progress).toHaveAttribute("aria-valuenow", "3");
  await expect(page.getByTestId("step-title")).toHaveText("한 달 소득은 어느 정도예요?");
  await expect(page.getByRole("radiogroup", { name: "월소득 범위" }).getByRole("radio"))
    .toHaveText(["250만 원 미만", "250 ~ 400만 원", "400 ~ 550만 원", "550 ~ 700만 원", "700만 원 이상", /잘 모르겠어요/]);
  await next.click();
  await expect(page.getByRole("alert").filter({ hasText: "하나를 골라" })).toBeVisible();
  await page.getByRole("button", { name: "이전 질문" }).click();                   // 뒤로 가도 고른 값은 남는다
  await expect(progress).toHaveAttribute("aria-valuenow", "2");
  await page.getByRole("button", { name: "이전 질문" }).click();
  await expect(page.locator("#step-birth")).toHaveValue("19980301");
  await next.click();
  await next.click();
  await page.getByRole("radio", { name: "400 ~ 550만 원" }).click();
  await expect(page.getByRole("radio", { name: "400 ~ 550만 원" })).toHaveAttribute("aria-checked", "true");
  await next.click();

  await expect(progress).toHaveAttribute("aria-valuenow", "4");
  await page.getByTestId("step-region").selectOption("서울특별시");
  await page.getByRole("radio", { name: "세대 전원 집이 없어요" }).click();
  await expect(next).toHaveText("공고 찾기");
  const sent = page.waitForRequest(isFind);
  await next.click();
  const body = (await sent).postDataJSON() as Body;
  expect(body.profile.master).toMatchObject({ birth_date: "1998-03-01", income_household_min: 4000000, income_household_max: 5500000,
    home_household: "무주택", home_self: "무주택" });
  expect(body.profile.master).not.toHaveProperty("income_household");
  expect(body.profile.common).toMatchObject({ marital_status: "미혼", residence_area: "서울특별시",
    household_size: null, has_subscription_account: null, dual_income: null, children_birth_dates: null });
  expect(body.regions).toEqual(["서울특별시", "경기도", "인천광역시"]);             // 서울에 살면 처음 지역은 수도권

  await expect(page.getByTestId("find-list")).toBeVisible();
  await expect(page.getByTestId("find-steps")).toHaveCount(0);
  const summary = page.getByTestId("find-summary");
  await expect(summary).toContainText("만 28세");
  await expect(summary).toContainText("세대 월소득 400~550만 원");
  await expect(summary).toContainText("서울특별시 거주");
  await expect(summary).toContainText("수도권 임대·분양");                          // 찾은 범위(4번째 질문 아래에서 고름)
  await expect(page.getByTestId("find-filters")).toHaveCount(0);                   // 결과 화면에는 거르기가 없다(v5 F3-3a B안)
  await expectSameAsApi(page, request, body);
});

test("소득 '정확히 입력'은 금액만, '잘 모르겠어요'는 소득 키 없이 보내고 — 조건 수정은 고른 값을 그대로 보여 준다", async ({ page }) => {
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page, { income: 5200000, region: "부산광역시" });
  const first = page.waitForRequest(isFind);
  await page.getByTestId("step-next").click();
  const a = (await first).postDataJSON() as Body;
  expect(a.profile.master.income_household).toBe(5200000);
  expect(a.profile.master).not.toHaveProperty("income_household_min");
  expect(a.profile.master).not.toHaveProperty("income_household_max");
  expect(a.regions).toEqual(["부산광역시"]);                                       // 수도권이 아니면 처음 지역은 내 시·도
  await expect(page.getByTestId("find-summary")).toContainText("세대 월소득 520만 원");

  await page.getByTestId("find-edit").click();                                      // 조건 수정 = 4단계를 처음부터, 값은 그대로
  await expect(page.getByTestId("find-list")).toHaveCount(0);
  await expect(page.locator("#step-birth")).toHaveValue("19980301");
  await page.getByTestId("step-next").click();
  await page.getByTestId("step-next").click();
  await expect(page.getByRole("tab", { name: "정확히 입력" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByTestId("income-exact")).toHaveValue("5,200,000");
  await expect(page.getByText("약 520만 원")).toBeVisible();
  await page.getByRole("tab", { name: "대략 고르기" }).click();
  await page.getByRole("radio", { name: /잘 모르겠어요/ }).click();
  await page.getByTestId("step-next").click();
  const again = page.waitForRequest(isFind);
  await page.getByTestId("step-next").click();
  const b = (await again).postDataJSON() as Body;
  for (const k of ["income_household", "income_household_min", "income_household_max"]) expect(b.profile.master).not.toHaveProperty(k);
  expect(b.regions).toEqual(["부산광역시"]);                                       // 다시 찾을 때는 고른 지역 그대로
  await expect(page.getByTestId("find-summary")).not.toContainText("월소득");
});

test("조건 수정 첫 질문에서 뒤로 가면 다시 찾지 않고 결과로 돌아간다", async ({ page }) => {
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page);
  await page.getByTestId("step-next").click();
  await expect(page.getByTestId("find-list")).toBeVisible();
  let calls = 0;
  page.on("request", (r) => { if (isFind(r)) calls++; });
  await page.getByTestId("find-edit").click();
  await page.getByRole("button", { name: "결과로 돌아가기" }).click();
  await expect(page.getByTestId("find-list")).toBeVisible();
  expect(calls).toBe(0);
});

// 고치다 그만두면 고친 값은 버린다 — 새로고침으로 다시 찾을 때도 처음 조건·범위 그대로(검토 review/eval-r5 7ec6d23 ①, F3-3a는 지역·임대/분양까지)
test("조건 수정에서 값과 지역·임대/분양을 고치다 '결과로 돌아가기'로 그만두면, 고친 값은 버리고 새로고침도 처음 조건으로 찾는다", async ({ page }) => {
  const bodies: Body[] = [];
  page.on("request", (r) => { if (isFind(r)) bodies.push(r.postDataJSON()); });
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page, { income: "400 ~ 550만 원" });
  await page.getByTestId("step-next").click();
  await expect(page.getByTestId("find-list")).toBeVisible();
  const first = bodies[bodies.length - 1];

  await page.getByTestId("find-edit").click();
  await page.locator("#step-birth").fill("19800101");                              // 생년월일을 고치고
  await page.getByTestId("step-next").click();
  await page.getByTestId("step-next").click();
  await page.getByRole("radio", { name: /잘 모르겠어요/ }).click();                  // 소득도 고치고
  await page.getByTestId("step-next").click();
  await page.getByTestId("step-area").getByRole("radio", { name: "전국" }).click();  // 지역·임대/분양도 고친 뒤
  await page.getByTestId("step-kind").getByRole("radio", { name: "분양", exact: true }).click();
  for (let i = 0; i < 3; i++) await page.getByTestId("step-back").click();
  const n = bodies.length;
  await page.getByRole("button", { name: "결과로 돌아가기" }).click();             // 그만둔다
  await expect(page.getByTestId("find-summary")).toContainText("만 28세");
  await expect(page.getByTestId("find-summary")).toContainText("수도권 임대·분양");
  expect(bodies.length).toBe(n);                                                    // 그만두면 찾지 않는다

  await page.reload();
  await expect(page.getByTestId("find-list")).toBeVisible({ timeout: 30_000 });
  await expect.poll(() => bodies.length).toBe(n + 1);
  expect(bodies[n].profile).toEqual(first.profile);                                 // 고친 값이 섞이지 않는다
  expect(bodies[n].regions).toEqual(first.regions);
  expect(bodies[n].kind ?? null).toEqual(first.kind ?? null);
  await page.getByTestId("find-edit").click();
  await expect(page.locator("#step-birth")).toHaveValue("19980301");
});

// 지역 기본값은 사는 곳을 따른다(B안) — 직접 고르면 그 값, 사는 곳을 모르면 전국
test("지역은 직접 고르기 전까지 사는 곳을 따르고, 사는 곳을 모르면 전국으로 찾는다", async ({ page }) => {
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page, { region: "부산광역시" });
  const area = page.getByTestId("step-area");
  const picked = (name: string) => expect(area.getByRole("radio", { name, exact: true })).toHaveAttribute("aria-checked", "true");
  await expect(area.getByRole("radio")).toHaveText(["수도권", "부산만", "전국"]);
  await picked("부산만");
  await page.getByTestId("step-region").selectOption("서울특별시");                  // 사는 곳을 바꾸면 따라간다
  await picked("수도권");
  await expect(area.getByRole("radio")).toHaveText(["수도권", "서울만", "전국"]);
  await area.getByRole("radio", { name: "전국" }).click();                         // 직접 고르면
  await page.getByTestId("step-region").selectOption("부산광역시");
  await picked("전국");                                                             // 사는 곳을 바꿔도 그대로
  await page.getByTestId("step-region").selectOption("전남광주통합특별시");          // 지금 이름(2026-07-01 출범)도 줄여서
  await expect(area.getByRole("radio")).toHaveText(["수도권", "전남광주만", "전국"]);

  await page.evaluate(() => window.sessionStorage.clear());                        // 처음부터(이 탭 보관값 없이) — 사는 곳을 모르면
  await page.reload();
  await walkSteps(page, { region: null });
  await expect(area.getByRole("radio")).toHaveText(["수도권", "전국"]);             // '내 시·도'는 고를 수 없다
  await picked("전국");
  const sent = page.waitForRequest(isFind);
  await page.getByTestId("step-next").click();
  expect(((await sent).postDataJSON() as Body).regions ?? null).toBeNull();
  await expect(page.getByTestId("find-summary")).toContainText("전국 임대·분양");
});

test("고르기 묶음·결과 탭은 화살표로 옮겨 고르고, Tab 키는 묶음마다 고른 칸 하나만 들른다", async ({ page }) => {
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page, { region: "부산광역시" });
  const area = page.getByTestId("step-area");
  const radio = (name: string) => area.getByRole("radio", { name, exact: true });
  await radio("부산만").focus();
  await page.keyboard.press("ArrowRight");
  await expect(radio("전국")).toBeFocused();
  await expect(radio("전국")).toHaveAttribute("aria-checked", "true");
  await page.keyboard.press("ArrowRight");                                          // 끝에서 처음으로
  await expect(radio("수도권")).toHaveAttribute("aria-checked", "true");
  await page.keyboard.press("End");
  await expect(radio("전국")).toHaveAttribute("aria-checked", "true");
  await expect(area.locator('[tabindex="0"]')).toHaveCount(1);
  await page.keyboard.press("Tab");                                                 // 지역의 다른 칸은 건너뛰고 임대·분양의 고른 칸으로
  await expect(page.getByTestId("step-kind").getByRole("radio", { checked: true })).toBeFocused();

  await page.getByTestId("step-next").click();                                      // 결과 탭 — 막힌 칸(0건)은 건너뛴다
  await expect(page.getByTestId("find-list")).toBeVisible();
  const box = page.getByTestId("find-counts");
  const open = await box.locator("[role=tab]:not([disabled])").evaluateAll((els) => els.map((e) => e.getAttribute("data-testid")!));
  test.skip(open.length < 2, "고를 수 있는 탭이 하나뿐");
  const at = open.indexOf((await box.getByRole("tab", { selected: true }).getAttribute("data-testid"))!);
  const want = open[(at + 1) % open.length];
  await box.getByRole("tab", { selected: true }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByTestId(want)).toBeFocused();
  await expect(page.getByTestId(want)).toHaveAttribute("aria-selected", "true");
  await expect(page.getByTestId(`panel-${want.slice(4)}`)).toBeVisible();
  await expect(box.locator('[tabindex="0"]')).toHaveCount(1);
});

test("묻지 않은 항목은 추가 질문으로 돌아오고, 답한 항목만 값으로 보낸다(답하며 몇 번 되풀이)", async ({ page }) => {
  const bodies: Body[] = [];
  page.on("request", (r) => { if (isFind(r)) bodies.push(r.postDataJSON()); });
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page, { income: "잘 모르겠어요", home: "모름", area: "전국" });
  await page.getByTestId("step-next").click();
  await expect(page.getByTestId("find-list")).toBeVisible();
  expect(bodies[0].regions ?? null).toBeNull();

  const asked: string[] = [];
  for (let round = 0; round < 8; round++) {
    const q = await openQuestions(page);                                            // 결과 아래 '질문 답하기'(F3-3b)
    if (!q) break;
    const names = await q.locator("[data-field]").evaluateAll((els) => els.map((e) => e.getAttribute("data-field")!));
    for (const n of names) {
      expect(asked).not.toContain(n);                                              // 답한 항목은 다시 묻지 않는다
      asked.push(n);
      const box = q.locator(`[data-field="${n}"]`);
      // 그럴듯한 값으로 답한다 — 소득·자산을 0으로 답하면 모든 기준을 넘어 가구원수가 필요 없어진다
      const amount = n.includes("income") ? "3000000" : n.includes("assets") ? "50000000" : n.includes("car") ? "0" : null;
      if (n === "household_size") await box.locator("input").fill("2");
      else if (amount !== null && await box.locator('input[inputmode="numeric"]').count()) await box.locator('input[inputmode="numeric"]').first().fill(amount);
      else if (await box.getByRole("radio", { name: "아니오", exact: true }).count()) await box.getByRole("radio", { name: "아니오", exact: true }).click();
      else if (await box.locator("select").count()) await box.locator("select").selectOption({ index: 1 });
      // 예·아니오(청약통장·맞벌이)는 '아니오'를 고른다(그대로 두면 '잘 모르겠어요' = 계속 모름). 자녀(없음)는 그대로 두면 '없음'으로 답한 것
    }
    const before = bodies.length;
    const answered = page.waitForResponse((r) => isFind(r.request()));
    await q.getByTestId("find-rejudge").click();
    await answered;
    expect(bodies.length).toBe(before + 1);
    await expect(page.locator('[data-testid="find-rejudge"]:disabled')).toHaveCount(0);   // 응답을 그린 뒤(열린 질문 칸이 새 결과로 바뀜)
    const sent = bodies[bodies.length - 1].profile;
    for (const n of names.filter((x) => ["household_size", "has_subscription_account", "dual_income", "children_birth_dates"].includes(x)))
      expect(sent.common[n], n).not.toBeNull();
  }
  // 같은 건수인 항목끼리의 차례는 서버 프로세스마다 달라질 수 있어(matcher.missing_fields), 가구원수가 몇 번째에 오는지는 보지 않는다 — 아래 시험이 따로 본다
  test.info().annotations.push({ type: "추가 질문 차례", description: asked.join(" → ") });
  expect(asked.some((n) => n.startsWith("master.income"))).toBe(true);             // '잘 모르겠어요'로 둔 소득은 돌아온다
  const last = bodies[bodies.length - 1].profile.common;
  for (const k of ["household_size", "has_subscription_account", "dual_income", "children_birth_dates"])
    if (!asked.includes(k)) expect(last[k], `${k}는 묻지 않았으면 끝까지 모름`).toBeNull();
});

// 첫 응답의 추가 질문을 가구원수로 정해 둔다(서버 차례와 무관하게) — 칸이 열리고, 답한 가구원수만 값으로 가며 청약통장·자녀는 계속 null
test("추가 질문에 가구원수가 나오면 그 칸이 열리고, 답한 가구원수만 보내며 묻지 않은 항목은 계속 null", async ({ page }) => {
  const bodies: Body[] = [];
  let n = 0;
  await page.route((u) => u.port === "8765" && u.pathname === "/find", async (route) => {
    const res = await route.fetch();
    const body = await res.json();
    if (n++ === 0) body.questions = [{ field: "household_size", label: "가구원수", notices: body.status3_counts.check }];
    bodies.push(route.request().postDataJSON());
    await route.fulfill({ response: res, json: body });
  });
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page, { income: "잘 모르겠어요" });
  await page.getByTestId("step-next").click();
  await expect(page.getByTestId("find-list")).toBeVisible();
  expect(bodies[0].profile.common.household_size).toBeNull();
  const q = (await openQuestions(page))!;
  await expect(q.locator("[data-field]")).toHaveCount(1);
  await expect(q.getByRole("heading", { level: 2 })).toHaveText("한 가지를 더 알려 주시면 다시 판정해요");
  await q.locator('[data-field="household_size"] input').fill("2");
  await q.getByTestId("find-rejudge").click();
  await expect.poll(() => bodies.length).toBe(2);
  const sent = bodies[1].profile.common;
  expect(sent.household_size).toBe(2);
  expect(sent.has_subscription_account).toBeNull();
  expect(sent.children_birth_dates).toBeNull();
});

// 맞벌이(12-13, 서버 master 0ea25dc): 첫 입력에서 묻지 않아 null로 보내면 서버가 외벌이·맞벌이 두 경우로 판정하고, 갈리는 공고가 있을 때만
// '맞벌이 여부'를 묻는다. 여기서는 그 질문을 응답에 정해 넣는다(서버 질문 차례와 무관하게) — 판정 결과는 실제 응답 그대로.
// 주거급여(수급자·수급권자·해당없음)는 값이 더 있어 고르기 상자 그대로, 제목만 같은 질문 말투(운영 12-13).
test("추가 질문에 맞벌이 여부가 나오면 '예 / 아니오 / 잘 모르겠어요'로 묻고, 모르겠어요는 계속 null, 예면 true를 보낸다", async ({ page }) => {
  const bodies: Body[] = [];
  await page.route((u) => u.port === "8765" && u.pathname === "/find", async (route) => {
    const sent = route.request().postDataJSON() as Body;
    const res = await route.fetch();
    const body = await res.json();
    if (sent.profile.common.dual_income === null || sent.profile.common.dual_income === undefined)
      body.questions = [{ field: "dual_income", label: "맞벌이 여부", notices: 3 }, { field: "housing_benefit_status", label: "주거급여 수급", notices: 1 }];
    else if (sent.profile.common.has_subscription_account === null)                  // 맞벌이에 답하면 청약통장을 묻는다(같은 세 갈래)
      body.questions = [{ field: "has_subscription_account", label: "청약통장 가입", notices: 2 }];
    bodies.push(sent);
    await route.fulfill({ response: res, json: body });
  });
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page, { marital: "혼인중", income: 6500000 });
  await page.getByTestId("step-next").click();
  await expect(page.getByTestId("find-list")).toBeVisible();
  expect(bodies[0].profile.common.dual_income).toBeNull();                          // 첫 입력에서 묻지 않으니 모름(예전엔 양식 기본값 false를 늘 보냈다)

  const q = (await openQuestions(page))!;
  await expect(q.locator("[data-field]")).toHaveCount(2);
  await expect(q.getByRole("heading", { level: 2 })).toHaveText("두 가지를 더 알려 주시면 다시 판정해요");
  const benefit = q.getByRole("combobox", { name: "주거급여를 받거나 받을 자격이 있나요?" });   // 입력 화면용 긴 이름 대신 질문 말투(수급권자도 포함), 법 이름은 아래 작은 글씨
  await expect(benefit.locator("option")).toHaveText(["모름", "수급자", "수급권자", "해당없음"]);
  await expect(q.locator('[data-field="housing_benefit_status"]')).toContainText("받는 사람은 '수급자', 받을 자격이 있는 사람은 '수급권자'예요(「주거급여법」).");
  await expect(q).not.toContainText("주거급여(「주거급여법」) 수급 여부");
  const pick = q.getByRole("radiogroup", { name: "맞벌이인가요?" });
  await expect(pick).toHaveAccessibleDescription("본인과 배우자 모두 근로·사업소득이 있으면 맞벌이예요.");   // 짧은 안내가 질문과 함께 읽힌다
  await expect(pick.getByRole("radio")).toHaveText(["예", "아니오", "잘 모르겠어요"]);
  await expect(pick.getByRole("radio", { name: "잘 모르겠어요" })).toHaveAttribute("aria-checked", "true");   // 아직 답하지 않음 = 모름
  await expect(q).toContainText("본인과 배우자 모두 근로·사업소득이 있으면 맞벌이예요.");
  await expect(q.locator('input[type="checkbox"]')).toHaveCount(0);                    // 체크 상자 하나로는 '모름'을 고를 수 없었다
  // 화살표로 옮겨 고른다(묶음 안 키보드 관례)
  await pick.getByRole("radio", { name: "잘 모르겠어요" }).focus();
  await page.keyboard.press("ArrowLeft");
  await expect(pick.getByRole("radio", { name: "아니오" })).toHaveAttribute("aria-checked", "true");
  await pick.getByRole("radio", { name: "잘 모르겠어요" }).click();
  await q.getByTestId("find-rejudge").click();                                        // 모르겠어요로 다시 판정 → 계속 null, 다시 묻는다
  await expect.poll(() => bodies.length).toBe(2);
  expect(bodies[1].profile.common.dual_income).toBeNull();
  expect(bodies[1].profile.common.housing_benefit_status).toBeNull();                 // 고르지 않은 주거급여도 모름

  const q2 = (await openQuestions(page))!;
  const pick2 = q2.getByRole("radiogroup", { name: "맞벌이인가요?" });
  await pick2.getByRole("radio", { name: "예" }).click();
  await expect(pick2.getByRole("radio", { name: "예" })).toHaveAttribute("aria-checked", "true");
  await q2.getByTestId("find-rejudge").click();
  await expect.poll(() => bodies.length).toBe(3);
  expect(bodies[2].profile.common.dual_income).toBe(true);
  const q3 = (await openQuestions(page))!;                                             // 답했으니 맞벌이는 더 묻지 않는다
  await expect(q3.locator('[data-field="dual_income"]')).toHaveCount(0);
  expect(bodies[2].profile.common.has_subscription_account).toBeNull();               // 묻지 않은 청약통장은 계속 모름
  const sub = q3.getByRole("radiogroup", { name: "지금 청약통장이 있나요?" });
  await expect(sub.getByRole("radio", { name: "잘 모르겠어요" })).toHaveAttribute("aria-checked", "true");
  await expect(sub).toHaveAccessibleDescription("주택청약종합저축·청약저축 모두 해당돼요. 공고일 기준으로 봐요.");   // 공고일 기준 계층 때문에만 묻는다 — 행복주택 문장 뺌(사용자 승인 eval-r5 12-13)
  await sub.getByRole("radio", { name: "예" }).click();
  await q3.getByTestId("find-rejudge").click();
  await expect.poll(() => bodies.length).toBe(4);
  expect(bodies[3].profile.common.has_subscription_account).toBe(true);
  expect(bodies[3].profile.common.subscription_months).toBeNull();                   // '예'여도 가입 기간·횟수를 0으로 채워 보내지 않는다 — 모름(검토 12-13)
  expect(bodies[3].profile.common.subscription_payment_count).toBeNull();
});

// 실제 서버 그대로(응답을 바꾸지 않음): 2인 부부·월 650만에 자산·차까지 넣고 맞벌이만 모르면 서버가 '맞벌이 여부'를 묻는다(갈리는 공고가 있을 때만).
// '아니오'로 답하면 그 값으로 다시 판정하고, 화면 결과는 같은 요청을 API에 보낸 결과와 같다.
test("실제 서버: 맞벌이만 모르면 '맞벌이 여부'를 묻고, 답하면 그 값으로 다시 판정한다", async ({ page, request }) => {
  const profile = { schema: "ccj-profile/1",
    master: { birth_date: "1993-03-01", income_household: 6500000, home_household: "무주택", home_self: "무주택", assets_household: 50000000, car_household: 0 },
    common: { marital_status: "혼인중", marriage_date: "2024-05-01", residence_area: "서울특별시", household_size: 2, has_subscription_account: true,
      dual_income: null, children_birth_dates: [] } };
  const bodies: Body[] = [];
  page.on("request", (r) => { if (isFind(r)) bodies.push(r.postDataJSON() as Body); });
  await seedFind(page, `/find?at=${DAY}`, { profile, area: "all" });
  await expect(page.getByTestId("find-list")).toBeVisible();
  expect(bodies[0].profile.common.dual_income).toBeNull();                           // 되살린 '모름'을 체크 상자 값 false로 바꾸지 않는다
  await expectSameAsApi(page, request, bodies[0]);
  const q = (await openQuestions(page))!;
  await expect(q).toContainText("맞벌이 여부(공고");
  const pick = q.getByRole("radiogroup", { name: "맞벌이인가요?" });
  await expect(pick.getByRole("radio", { name: "잘 모르겠어요" })).toHaveAttribute("aria-checked", "true");
  await pick.getByRole("radio", { name: "아니오" }).click();
  await q.getByTestId("find-rejudge").click();
  await expect.poll(() => bodies.length).toBe(2);
  expect(bodies[1].profile.common.dual_income).toBe(false);
  await expectSameAsApi(page, request, bodies[1]);
  const again = await openQuestions(page);
  if (again) await expect(again.locator('[data-field="dual_income"]')).toHaveCount(0);
});

// 맞벌이일 수 없는 사람(미혼·한부모·1인)은 맞벌이를 모름(null)으로 보내도 서버가 외벌이로 판정하고 어디서도 묻지 않는다(서버 find-given-dual 5da56c2).
// 옛 서버는 다른 입력(총자산)이 빠진 토지임대부 분양(N52) 카드의 '다음 할 일'에 맞벌이 여부를 넣었다 — 이 날짜·조건이 그 경우.
test("실제 서버: 미혼 1인이 맞벌이를 모르면 카드·추가 질문 어디에도 맞벌이 여부가 나오지 않는다", async ({ page }) => {
  const profile = { schema: "ccj-profile/1",
    master: { birth_date: "1993-03-01", income_household: 3500000, home_household: "무주택", home_self: "무주택", car_household: 0 },
    common: { marital_status: "미혼", residence_area: "서울특별시", household_size: 1, has_subscription_account: true, dual_income: null, children_birth_dates: [] } };
  type Item = { registered_id: string | null; next_action?: { fields?: { field: string }[] } | null };
  const got = page.waitForResponse((r) => isFind(r.request()));
  await seedFind(page, "/find?at=2026-11-01", { profile, area: "all" });
  const res = await (await got).json() as { items: Item[]; questions: { field: string }[] };
  expect((await got).request().postDataJSON().profile.common.dual_income).toBeNull();
  expect(res.items.map((x) => x.registered_id)).toContain("N52");                   // 옛 서버가 맞벌이를 묻던 카드가 결과에 있다
  for (const x of res.items) expect((x.next_action?.fields ?? []).map((f) => f.field), String(x.registered_id)).not.toContain("dual_income");
  expect(res.questions.map((q) => q.field)).not.toContain("dual_income");
  await expect(page.getByTestId("find-list")).toBeVisible();
  for (const tab of await page.getByTestId("find-counts").getByRole("tab", { disabled: false }).all()) {   // 공고가 있는 모든 탭의 카드 칩에도 없다
    await tab.click();
    await expect(page.getByTestId("find-list")).not.toContainText("맞벌이 여부");
  }
  const q = await openQuestions(page);
  if (q) await expect(q.locator('[data-field="dual_income"]')).toHaveCount(0);
});

test("휴대폰: 4단계가 가로로 넘치지 않고 '다음'이 화면 안에 있다", async ({ page, isMobile }) => {
  test.skip(!isMobile, "휴대폰 화면 전용");
  await page.goto(`/find?at=${DAY}`);
  for (let i = 0; i < 4; i++) {
    const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(over).toBeLessThanOrEqual(1);
    await expect(page.getByTestId("step-next")).toBeInViewport();
    if (i === 0) await page.locator("#step-birth").fill("19980301");
    if (i === 2) await page.getByRole("radio", { name: "250 ~ 400만 원" }).click();
    if (i < 3) await page.getByTestId("step-next").click();
  }
});
