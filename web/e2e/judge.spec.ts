// 공고 판정 화면 — 공고문 업로드 → 계층 → 서버가 준 양식 → 판정. 화면의 결과는 판정 API를 직접 부른 결과와 같아야 한다.
import { expect, test, type Page } from "@playwright/test";
import { findSourcePdf, openNotice, sourcePdf } from "./notice";
import { readFileSync } from "node:fs";

const API = "http://127.0.0.1:8765";

const GROUP: Record<string, string> = {
  ELIGIBLE: "지원 가능", INELIGIBLE: "지원 불가", NEEDS_INFO: "보류", MANUAL_REVIEW: "보류", NOT_OFFERED: "해당 없음",
};

async function fillAmount(page: Page, name: string, value: string) {
  await page.locator(`[data-field="${name}"] input`).first().fill(value);
}

test("등록 공고 PDF를 올리면 검증된 규칙으로 판정하고, 결과가 API 판정과 같다", async ({ page, request }) => {
  await page.goto("/court");
  await page.getByTestId("pdf-input").setInputFiles(sourcePdf("N12"));
  await expect(page.getByTestId("ident")).toContainText("등록 공고 N12");
  await page.getByRole("button", { name: "청년", exact: true }).click();
  await expect(page.locator('[data-field="age"]')).toBeVisible();
  // 서버 양식대로: 청년 계층에 없는 항목(혼인신고일·대학 소재지)은 묻지 않는다
  await expect(page.locator('[data-field="marriage_date"]')).toHaveCount(0);
  await expect(page.locator('[data-field="school_area"]')).toHaveCount(0);

  await page.getByRole("textbox", { name: "생년월일" }).fill("1999-05-01");
  await fillAmount(page, "monthly_income", "2500000");
  await fillAmount(page, "total_assets", "30000000");
  await page.locator('[data-field="car_value"] input').first().fill("0");
  await page.getByRole("button", { name: "판정하기" }).click();
  await expect(page.getByTestId("result")).toBeVisible();

  const direct = await request.post(`${API}/evaluate`, {
    data: { notice_id: "N12", layer: "청년", profile: {
      birth_date: "1999-05-01", marital_status: "미혼", home_ownership: "무주택", household_size: 1, dual_income: false,
      children_birth_dates: [], monthly_income: 2500000, total_assets: 30000000, car_value: 0, has_subscription_account: false,
    } },
  });
  const want = await direct.json();
  await expect(page.getByTestId("result-title")).toContainText(GROUP[want.verdict]);
  await expect(page.getByTestId("result")).toContainText(want.common_note);
  // 결론 옆 범위 문구(A1)와 판정 출처(A3)
  await expect(page.getByTestId("scope")).toContainText("확인하지 않은 것");
  await expect(page.getByTestId("scope")).toContainText("순위·배점·추첨과 당첨 여부");
  await expect(page.getByTestId("scope")).toContainText("현재 공공임대주택에 사는 세대의 계약자·배우자");
  await expect(page.getByTestId("source")).toContainText("검증된 등록 규칙");
  // 결과 보관(B2): 입력·결과·판정 근거의 판이 파일로
  await expect(page.getByTestId("basis")).toContainText(want.basis.rule_version);
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByTestId("save-result").click()]);
  const saved = JSON.parse(readFileSync(await download.path(), "utf-8"));
  expect(saved.format).toBe("ccj-result/1");
  expect(saved.basis.rule_version).toBe(want.basis.rule_version);
  expect(saved.result.verdict).toBe(want.verdict);
  expect(saved.input.monthly_income).toBe(2500000);
});

test("추가 확인 사실은 그 공고에서만 묻고, '모두 해당 없음'이면 엔진 판정 그대로 — 입력 도움말 '자세히'(사용자 결정 12-02)", async ({ page, request }) => {
  // 행복주택(N3) 청년: 과거 행복주택 거주·청약통장 전환을 묻는다. 매입임대(N12)는 전환이 가점일 뿐이라 묻지 않는다(검토 12-03)
  const profile = {
    birth_date: "1999-05-01", marital_status: "미혼", home_ownership: "무주택", household_size: 1, dual_income: false,
    house_head_status: "세대주", children_birth_dates: [], monthly_income: 2500000, total_assets: 30000000, car_value: 0,
    has_subscription_account: false,
  };
  const ask = async (facts?: Record<string, boolean>) =>
    (await request.post(`${API}/evaluate`, { data: { notice_id: "N3", layer: "청년", profile, ...(facts ? { facts } : {}) } })).json();
  const unknown = await ask();
  const none = await ask({ past_happy_housing: false, account_converting: false });
  expect(unknown.verdict).not.toBe(none.verdict);
  const n12 = await (await request.get(`${API}/form?notice_id=N12&layer=${encodeURIComponent("청년")}`)).json();
  expect(n12.fields.filter((f: { section: string }) => f.section === "추가 확인")).toHaveLength(0);

  await page.goto("/court");
  await openNotice(page, "N3");
  await page.getByRole("button", { name: "청년", exact: true }).click();
  const facts = page.locator('[data-section="추가 확인"]');
  await expect(facts.locator('[data-field="fact.past_happy_housing"]')).toBeVisible();
  await expect(facts.locator('[data-field="fact.account_converting"]')).toBeVisible();
  await expect(facts.locator('[data-field="fact.used_marriage_birth_special"]')).toHaveCount(0);   // 분양 신혼부부만
  // '자세히'는 접혀 있다가 펼치면 산정 규정이 보인다
  const detail = page.getByTestId("detail-total_assets");
  await expect(detail).not.toHaveAttribute("open", "");
  await detail.locator("summary").click();
  await expect(detail).toContainText("입출금 통장");
  await page.getByRole("textbox", { name: "생년월일" }).fill("1999-05-01");
  await page.locator('[data-field="house_head_status"] select').selectOption("세대주");
  await fillAmount(page, "monthly_income", "2500000");
  await fillAmount(page, "total_assets", "30000000");
  await page.locator('[data-field="car_value"] input').first().fill("0");
  await page.getByRole("button", { name: "판정하기" }).click();
  await expect(page.getByTestId("result-title")).toContainText(GROUP[unknown.verdict]);
  await page.getByTestId("all-none").click();
  await expect(facts.locator('[data-field="fact.account_converting"] select')).toHaveValue("no");
  await page.getByRole("button", { name: "판정하기" }).click();
  await expect(page.getByTestId("result-title")).toContainText(GROUP[none.verdict]);
});

test("보류(정보 부족)면 모르는 항목만 다시 묻고, 답하면 바로 다시 판정한다(피드백 B1)", async ({ page }) => {
  await page.goto("/court");
  await openNotice(page, "N38");     // 공공임대 예비입주자 — 거주지·재당첨 제한을 묻는다
  await page.getByRole("button", { name: "일반", exact: true }).click();
  await page.getByRole("textbox", { name: "생년월일" }).fill("1990-01-01");
  await page.getByRole("button", { name: "판정하기" }).click();
  await expect(page.getByTestId("result-title")).toContainText("보류");
  const q = page.getByTestId("questions");
  await expect(q).toBeVisible();
  await expect(q.locator('[data-field="monthly_income"]')).toHaveCount(0);      // 이 판정에 필요 없는 항목은 묻지 않는다
  await q.locator('[data-field="residence_area"] select').selectOption("고양시");
  await q.locator('[data-field="rewin_restricted"] select').selectOption("no");
  await q.getByTestId("rejudge").click();
  await expect(page.getByTestId("result-title")).toContainText("지원 가능");
  await expect(page.getByTestId("questions")).toHaveCount(0);
});

// 맞벌이(서버 evaluate-dual df3ffec, 12-13): 재판소도 처음부터 '예 / 아니오 / 잘 모르겠어요'로 묻고 모르면 null로 보낸다 — 서버가 외벌이·맞벌이
// 두 경우로 판정해 갈리면 보류하고 맞벌이만 다시 묻는다(N1 신혼부부, 2인 부부 월 650만: 외벌이 지원 불가·맞벌이는 아님).
test("맞벌이는 '잘 모르겠어요'로 시작해 모름으로 보내고, 결과가 갈리면 추가 질문에서 세 갈래로 다시 묻는다", async ({ page, request }) => {
  const bodies: { profile: Record<string, unknown> }[] = [];
  page.on("request", (r) => { if (r.method() === "POST" && new URL(r.url()).pathname === "/evaluate") bodies.push(r.postDataJSON()); });
  await page.goto("/court");
  await openNotice(page, "N1");
  await page.getByRole("button", { name: "신혼부부", exact: true }).click();
  const mainPick = page.getByRole("radiogroup", { name: "맞벌이 여부" });            // 처음 입력 양식은 서버 이름 그대로, 짧은 안내만 같은 말
  await expect(mainPick.getByRole("radio")).toHaveText(["예", "아니오", "잘 모르겠어요"]);
  await expect(mainPick.getByRole("radio", { name: "잘 모르겠어요" })).toHaveAttribute("aria-checked", "true");
  await expect(mainPick).toHaveAccessibleDescription("본인과 배우자 모두 근로·사업소득이 있으면 맞벌이예요.");
  await expect(page.locator('[data-field="dual_income"] input[type="checkbox"]')).toHaveCount(0);   // 체크 상자로는 모름을 고를 수 없었다

  await page.getByRole("textbox", { name: "생년월일" }).fill("1993-03-01");
  await page.locator('[data-field="marital_status"] select').selectOption("혼인중");
  await page.getByRole("textbox", { name: "혼인신고일" }).fill("2024-05-01");
  await page.locator('[data-field="household_size"] input').fill("2");
  await fillAmount(page, "monthly_income", "6500000");
  await fillAmount(page, "total_assets", "50000000");
  await page.locator('[data-field="car_value"] input').first().fill("0");
  await expect(page.locator('[data-field="has_subscription_account"]')).toHaveCount(0);   // N1 신혼부부는 청약통장을 읽지 않아 묻지 않는다(서버 form-two-fields)
  await page.getByRole("button", { name: "판정하기" }).click();
  await expect(page.getByTestId("result-title")).toContainText("보류");
  expect(bodies[0].profile.dual_income).toBeNull();
  expect(bodies[0].profile).not.toHaveProperty("has_subscription_account");          // 칸이 없으면 값도 보내지 않는다
  const first = await (await request.post(`${API}/evaluate`, { data: bodies[0] })).json();
  expect(first.verdict).toBe("NEEDS_INFO");
  expect(first.questions.map((x: { fields: string[] }) => x.fields)).toEqual([["dual_income"]]);   // 갈린 조건은 맞벌이만 묻는다(소득 등은 이미 넣음)

  const q = page.getByTestId("questions");
  await expect(q.locator("[data-field]")).toHaveCount(1);
  const pick = q.getByRole("radiogroup", { name: "맞벌이인가요?" });
  await expect(pick.getByRole("radio", { name: "잘 모르겠어요" })).toHaveAttribute("aria-checked", "true");
  await expect(pick).toHaveAccessibleDescription("본인과 배우자 모두 근로·사업소득이 있으면 맞벌이예요.");
  await expect(page.locator("#f-dual_income")).toHaveCount(1);                        // 한 화면의 두 양식 — 입력칸 id가 겹치지 않는다
  await expect(page.locator("#q-dual_income")).toHaveCount(1);
  await pick.getByRole("radio", { name: "아니오" }).click();
  await expect(mainPick.getByRole("radio", { name: "아니오" })).toHaveAttribute("aria-checked", "true");   // 같은 값을 함께 쓴다
  await q.getByTestId("rejudge").click();
  await expect.poll(() => bodies.length).toBe(2);
  expect(bodies[1].profile.dual_income).toBe(false);
  const want = await (await request.post(`${API}/evaluate`, { data: bodies[1] })).json();
  expect(want.verdict).toBe("INELIGIBLE");
  await expect(page.getByTestId("result-title")).toContainText(GROUP[want.verdict]);
  await expect(page.getByTestId("questions")).toHaveCount(0);
});

// 청약통장(12-13): 공공임대·분양 일반공급은 통장이 없으면 지원 불가라, 비워 둔 체크 상자(false)가 곧바로 틀린 '지원 불가'였다.
// 이제 '잘 모르겠어요'(null)로 시작해 보류하고 묻는다 — N44(50년 공공임대) 일반, 미혼 1인 월 300만: 모름 → 보류·청약통장 질문, 예 → 지원 가능.
test("청약통장은 '잘 모르겠어요'로 시작해, 통장이 자격인 공고는 지원 불가 대신 보류하고 묻는다", async ({ page, request }) => {
  const bodies: { profile: Record<string, unknown> }[] = [];
  page.on("request", (r) => { if (r.method() === "POST" && new URL(r.url()).pathname === "/evaluate") bodies.push(r.postDataJSON()); });
  await page.goto("/court");
  await openNotice(page, "N44");
  await page.getByRole("button", { name: "일반", exact: true }).click();
  const mainPick = page.getByRole("radiogroup", { name: "청약통장 가입 여부(현재)" });
  await expect(mainPick.getByRole("radio", { name: "잘 모르겠어요" })).toHaveAttribute("aria-checked", "true");
  await expect(mainPick).toHaveAccessibleDescription("주택청약종합저축·청약저축 모두 해당돼요. 공고일 기준으로 봐요.");   // 흥신소 추가 질문과 같은 말(사용자 승인 eval-r5 12-13)
  await expect(page.locator("main")).not.toContainText("입주 전까지만");                // 옛 안내(분양·공공임대와 반대)는 보이지 않는다
  await expect(page.locator('[data-field="dual_income"]')).toHaveCount(0);           // N44 일반은 맞벌이를 읽지 않아 묻지 않는다(서버 form-two-fields)
  await page.getByRole("textbox", { name: "생년월일" }).fill("1990-01-01");
  await fillAmount(page, "monthly_income", "3000000");
  await fillAmount(page, "total_assets", "50000000");
  await page.locator('[data-field="car_value"] input').first().fill("0");
  await page.getByRole("button", { name: "판정하기" }).click();
  await expect(page.getByTestId("result-title")).toContainText("보류");
  expect(bodies[0].profile.has_subscription_account).toBeNull();
  expect(bodies[0].profile).not.toHaveProperty("dual_income");                       // 칸이 없으면 값도 보내지 않는다
  const unknown = await (await request.post(`${API}/evaluate`, { data: bodies[0] })).json();
  expect(unknown.verdict).toBe("NEEDS_INFO");
  const no = await (await request.post(`${API}/evaluate`, { data: { ...bodies[0], profile: { ...bodies[0].profile, has_subscription_account: false } } })).json();
  expect(no.verdict).toBe("INELIGIBLE");                                              // 예전 체크 상자(비워 두면 false)는 이 결과였다

  const q = page.getByTestId("questions");
  await expect(q.locator("[data-field]")).toHaveCount(1);
  const pick = q.getByRole("radiogroup", { name: "지금 청약통장이 있나요?" });
  await pick.getByRole("radio", { name: "예" }).click();
  await q.getByTestId("rejudge").click();
  await expect.poll(() => bodies.length).toBe(2);
  expect(bodies[1].profile.has_subscription_account).toBe(true);
  const want = await (await request.post(`${API}/evaluate`, { data: bodies[1] })).json();
  expect(want.verdict).toBe("ELIGIBLE");
  await expect(page.getByTestId("result-title")).toContainText(GROUP[want.verdict]);
});

// 청약통장 '예' 다음 가입 기간·납입 횟수(12-13 검토): 양식 기본값 0을 채워 두면 그대로 '0개월·0회'로 보내져, 기간·횟수를 보는 공고가
// 틀린 '지원 불가'였다. 이제 빈칸(모름)으로 나타나고 비워 두면 null — N43(10년 공공임대) 일반, 미혼 1인 월 300만.
test("청약통장 '예'를 고르면 가입 기간·납입 횟수는 빈칸으로 나오고, 비워 두면 0이 아니라 모름으로 보낸다", async ({ page, request }) => {
  const bodies: { profile: Record<string, unknown> }[] = [];
  page.on("request", (r) => { if (r.method() === "POST" && new URL(r.url()).pathname === "/evaluate") bodies.push(r.postDataJSON()); });
  await page.goto("/court");
  await openNotice(page, "N43");
  await page.getByRole("button", { name: "일반", exact: true }).click();
  await expect(page.locator('[data-field="subscription_months"]')).toHaveCount(0);   // 청약통장을 고르기 전에는 묻지 않는다
  await page.getByRole("radiogroup", { name: "청약통장 가입 여부(현재)" }).getByRole("radio", { name: "예" }).click();
  for (const n of ["subscription_months", "subscription_payment_count"]) {
    const box = page.locator(`[data-field="${n}"] input`);
    await expect(box).toHaveValue("");
    await expect(box).toHaveAttribute("placeholder", "모르면 비워 두세요");
  }
  await page.getByRole("textbox", { name: "생년월일" }).fill("1990-01-01");
  await fillAmount(page, "monthly_income", "3000000");
  await fillAmount(page, "total_assets", "50000000");
  await page.locator('[data-field="car_value"] input').first().fill("0");
  await page.getByRole("button", { name: "판정하기" }).click();
  await expect(page.getByTestId("result")).toBeVisible();
  expect(bodies[0].profile.has_subscription_account).toBe(true);
  expect(bodies[0].profile.subscription_months).toBeNull();
  expect(bodies[0].profile.subscription_payment_count).toBeNull();
  const want = await (await request.post(`${API}/evaluate`, { data: bodies[0] })).json();
  expect(want.verdict).not.toBe("INELIGIBLE");
  await expect(page.getByTestId("result-title")).toContainText(GROUP[want.verdict]);
  const zero = await (await request.post(`${API}/evaluate`, {
    data: { ...bodies[0], profile: { ...bodies[0].profile, subscription_months: 0, subscription_payment_count: 0 } } })).json();
  expect(zero.verdict).toBe("INELIGIBLE");                                            // 예전처럼 0을 채워 보냈다면 이 결과였다
});

test("20MB를 넘는 파일은 올리기 전에 알린다", async ({ page }) => {
  await page.goto("/court");
  let uploaded = false;
  page.on("request", (r) => { if (r.url().endsWith("/upload")) uploaded = true; });
  const big = Buffer.alloc(20 * 1024 * 1024 + 1, 0x20);
  big.write("%PDF-1.7", 0);
  await page.getByTestId("pdf-input").setInputFiles({ name: "big.pdf", mimeType: "application/pdf", buffer: big });
  await expect(page.getByRole("alert").filter({ hasText: "너무 큽니다" })).toContainText("20MB까지");
  expect(uploaded).toBe(false);
});

test("이용 안내에 지원 범위 표가 있다", async ({ page }) => {
  await page.goto("/about");
  await expect(page.getByTestId("scope-table")).toContainText("LH 통합공공임대(일반형)");
  await expect(page.getByTestId("scope-table")).toContainText("새 공고 자동 판정");
  // R-⑤ 사업별 검증 상태(API가 계산 — 지금은 모두 '검증 중')
  await expect(page.getByTestId("verification-table")).toContainText("LH 청년매입임대");
  await expect(page.getByTestId("verification-table")).toContainText("검증 중");
});

test("등록 공고를 올리고, 나이 기준을 넘기면 지원 불가와 근거 쪽이 보인다", async ({ page }) => {
  await page.goto("/court");
  await openNotice(page, "N12");
  await page.getByRole("button", { name: "청년", exact: true }).click();
  await page.getByRole("radio", { name: "만 나이" }).check();
  await page.getByRole("spinbutton", { name: "만 나이" }).fill("50");
  await page.getByRole("button", { name: "판정하기" }).click();
  await expect(page.getByTestId("result-title")).toContainText("지원 불가");
  await expect(page.getByTestId("result-title")).toBeInViewport();   // 긴 입력란 아래에 생긴 결과로 스크롤(PC·휴대폰)
  await expect(page.getByTestId("result")).toContainText("충족하지 못한 조건");
  await expect(page.getByTestId("result")).toContainText("공고문 p.");
  await expect(page.getByTestId("verification")).toContainText("검증 중");   // R-⑤ 이 판정에 쓴 사업의 검증 상태
});

test("혼인 상태를 '혼인중'으로 바꾸면 혼인신고일을 묻는다(서버 양식의 조건부 항목)", async ({ page, request }) => {
  const notices = (await (await request.get(`${API}/notices`)).json()).notices as { notice_id: string; layers: string[] }[];
  let target: { nid: string; layer: string } | null = null;
  for (const n of notices) {
    if (!findSourcePdf(n.notice_id)) continue;              // 원문을 올려 여는 길만 있다
    for (const layer of n.layers) {
      const form = await (await request.get(`${API}/form`, { params: { notice_id: n.notice_id, layer } })).json();
      if (form.fields.some((f: { name: string }) => f.name === "marriage_date")) target = { nid: n.notice_id, layer };
      if (target) break;
    }
    if (target) break;
  }
  expect(target).not.toBeNull();
  await page.goto("/court");
  await openNotice(page, target!.nid);
  await page.getByRole("button", { name: target!.layer, exact: true }).click();
  await expect(page.locator('[data-field="marriage_date"]')).toHaveCount(0);
  await page.locator('[data-field="marital_status"] select').selectOption("혼인중");
  await expect(page.locator('[data-field="marriage_date"]')).toBeVisible();
});

test("PDF가 아니면 오류를 보이고, 판정할 수 없는 상태로 남는다", async ({ page }) => {
  await page.goto("/court");
  await page.getByTestId("pdf-input").setInputFiles({ name: "memo.pdf", mimeType: "application/pdf", buffer: Buffer.from("hello") });
  await expect(page.getByRole("alert").filter({ hasText: "PDF" })).toContainText("PDF 파일이 아닙니다");
  await expect(page.getByRole("button", { name: "판정하기" })).toHaveCount(0);
});

test("공고문을 분석하는 동안 진행 막대·단계·경과 시간을 보이고, 끝나면 사라진다", async ({ page }) => {
  await page.goto("/court");
  // 처음 올리는 큰 공고처럼 응답을 늦춘다(실제 판정 API 응답을 그대로 돌려준다)
  await page.route("**/upload", async (route) => {
    await new Promise((r) => setTimeout(r, 3500));
    await route.continue();
  });
  await page.getByTestId("pdf-input").setInputFiles(sourcePdf("N12"));
  const busy = page.getByTestId("busy");
  await expect(busy).toContainText("공고문을 읽고 분석하는 중입니다");
  await expect(page.getByTestId("upload-progress")).toBeVisible();
  await expect(page.getByRole("progressbar", { name: "분석 진행(예상)" })).toHaveAttribute("aria-valuenow", /\d+/);
  await expect(busy).toContainText(/[1-9]\d*초/);
  await expect(page.getByTestId("upload-stage")).toHaveAttribute("role", "status");     // 화면 읽기는 단계 글만(경과 초는 매초 읽지 않음)
  await expect(page.getByTestId("upload-stage")).toContainText("공고문 분석 중 — ");   // 숨은 앞말 — 처음 나타날 때 첫 글을 놓치는 화면 읽기에도 단계가 바뀔 때마다 뜻이 같이 읽힘
  const scene = busy.getByTestId("scene");                                          // v8 명장면(꾸밈) — 넓은 화면에서만(휴대폰은 글과 막대만)
  await expect(scene).toHaveAttribute("aria-hidden", "true");
  await expect(scene.locator("text")).toHaveText("- 낱낱이 읽거라! -");
  if (page.viewportSize()!.width >= 640) expect((await scene.boundingBox())!.width).toBeCloseTo(216, 0);
  else await expect(scene).toBeHidden();
  await expect(busy).toHaveCount(0, { timeout: 60_000 });
});

test("두 판정자의 판단이 갈린 문장은 결론을 바꾸지 않고 '직접 확인 필요'로 따로 보인다(운영 1단계)", async ({ page }) => {
  // 판정 API 응답에 갈림(disputed)·해소(active) 문장을 덧붙인다 — 결론(엔진 판정)은 실제 응답 그대로
  let verdictTitle = "";
  await page.route("**/evaluate", async (route) => {
    const res = await route.fetch();
    const json = await res.json();
    verdictTitle = GROUP[json.verdict];
    json.resolved = [
      { page: 7, sentence: "현재 공공임대주택에 거주 중인 세대의 계약자 및 그 배우자는 신청할 수 없습니다", status: "disputed",
        label: "직접 확인 필요 — 운영 검토에서 판단이 갈린 문장입니다. 공고문 이 쪽에서 직접 확인하세요" },
      { page: 12, sentence: "계약 체결 시 관리비 예치금을 납부하여 주시기 바랍니다", status: "active", label: "운영 검토로 조건 아님 확인" },
    ];
    await route.fulfill({ response: res, json });
  });
  await page.goto("/court");
  await page.getByTestId("pdf-input").setInputFiles(sourcePdf("N12"));
  await page.getByRole("button", { name: "청년", exact: true }).click();
  await page.getByRole("textbox", { name: "생년월일" }).fill("1999-05-01");
  await fillAmount(page, "monthly_income", "2500000");
  await fillAmount(page, "total_assets", "30000000");
  await page.locator('[data-field="car_value"] input').first().fill("0");
  await page.getByRole("button", { name: "판정하기" }).click();
  await expect(page.getByTestId("result")).toBeVisible();
  await expect(page.getByTestId("result-title")).toContainText(verdictTitle);
  const disputed = page.getByTestId("disputed");
  await expect(disputed).toContainText("p.7");
  await expect(disputed).toContainText("직접 확인 필요");
  await expect(disputed).not.toContainText("관리비 예치금");
  await expect(page.getByTestId("resolved")).toContainText("관리비 예치금");
  // 모바일에서도 가로로 넘치지 않는다
  const box = await disputed.boundingBox();
  const vw = page.viewportSize()!.width;
  expect(box!.x + box!.width).toBeLessThanOrEqual(vw + 1);
});

// 산정 기준 확인(서버 compute-not-hold 9ff8061, 12-13 사용자 승인 A안): 두 판정자 모두 '계산 바꿈'으로 본 산정 방법 문장은 보류하지 않는다.
// 화면은 '조건 아님'(☑️ 회색)과 섞지 않고 주황으로 따로 보이고, 같은 문장이 확인할 곳(checks kind 'compute' — 지원 불가·정보 부족)에도
// 있으면 거기서 한 번만 보인다. 결론(엔진 판정)은 실제 응답 그대로.
test("산정 기준 확인 문장은 '조건 아님'과 섞지 않고 주황으로 따로, 확인할 곳에 같은 문장이 있으면 한 번만 보인다", async ({ page }) => {
  const SENT = "소득 산정 시 세대구성원 전원의 근로소득, 사업소득, 재산소득, 기타소득을 모두 합산하며 비과세 소득은 제외합니다";
  const LABEL = "산정 기준 확인 — 이 공고의 소득·자산·가구원수 산정 방법을 정한 문장입니다. 이 방법대로 계산한 값을 넣었는지 공고문 이 쪽에서 확인하세요";
  let withCheck = false;
  await page.route("**/evaluate", async (route) => {
    const res = await route.fetch();
    const json = await res.json();
    json.resolved = [
      { page: 9, sentence: SENT, status: "compute", label: LABEL },
      { page: 12, sentence: "계약 체결 시 관리비 예치금을 납부하여 주시기 바랍니다", status: "active", label: "운영 검토로 조건 아님 확인" },
    ];
    json.checks = withCheck
      ? [{ kind: "compute", page: 9, text: `p.9 "${SENT.slice(0, 60)}…" — 이 공고의 산정 방법대로 다시 계산하면 결과가 달라질 수 있습니다` }] : [];
    await route.fulfill({ response: res, json });
  });
  await page.goto("/court");
  await openNotice(page, "N12");
  await page.getByRole("button", { name: "청년", exact: true }).click();
  await page.getByRole("textbox", { name: "생년월일" }).fill("1999-05-01");
  await fillAmount(page, "monthly_income", "2500000");
  await fillAmount(page, "total_assets", "30000000");
  await page.locator('[data-field="car_value"] input').first().fill("0");
  await page.getByRole("button", { name: "판정하기" }).click();
  const compute = page.getByTestId("compute");
  await expect(compute).toContainText(`🧮 p.9 "${SENT.slice(0, 80)}`);
  await expect(compute).toContainText(LABEL);
  await expect(compute).toHaveClass(/text-orange-800/);                               // 넓힘·갈림처럼 눈에 띄게 — 회색 '조건 아님'과 다름
  await expect(page.getByTestId("resolved")).toContainText("관리비 예치금");
  await expect(page.getByTestId("resolved")).not.toContainText("소득 산정");
  await expect(page.locator('[data-check-kind="compute"]')).toHaveCount(0);
  const box = await compute.boundingBox();                                            // 휴대폰에서도 가로로 넘치지 않는다
  expect(box!.x + box!.width).toBeLessThanOrEqual(page.viewportSize()!.width + 1);

  withCheck = true;                                                                   // 지원 불가·정보 부족이면 서버가 확인할 곳으로도 준다
  await page.getByRole("button", { name: "판정하기" }).click();
  const line = page.locator('[data-check-kind="compute"]');
  await expect(line).toHaveCount(1);
  await expect(line).toContainText("🧮 p.9");
  await expect(line).toHaveClass(/text-orange-800/);
  await expect(compute).toHaveCount(0);                                               // 같은 문장을 두 번 보이지 않는다
  await expect(page.getByTestId("resolved")).toContainText("관리비 예치금");
});

test("판정하는 중에 새 파일을 올리면, 늦게 온 옛 판정 결과는 붙이지 않는다(요청 순번)", async ({ page }) => {
  await page.goto("/court");
  await openNotice(page, "N12");
  await page.getByRole("button", { name: "청년", exact: true }).click();
  await page.getByRole("radio", { name: "만 나이" }).check();
  await page.getByRole("spinbutton", { name: "만 나이" }).fill("50");
  let release!: () => void;
  const gate = new Promise<void>((r) => { release = r; });
  await page.route("**/evaluate", async (r) => { await gate; await r.continue(); });
  await page.getByRole("button", { name: "판정하기" }).click();
  await expect(page.getByTestId("busy")).toContainText("판정하는 중입니다");

  await page.getByTestId("pdf-input").setInputFiles({ name: "memo.pdf", mimeType: "application/pdf", buffer: Buffer.from("hello") });
  await expect(page.getByRole("alert").filter({ hasText: "PDF" })).toContainText("PDF 파일이 아닙니다");
  const answered = page.waitForResponse("**/evaluate");
  release();
  await answered;
  await page.waitForTimeout(300);                                                       // 늦은 결과가 화면에 닿을 틈
  await expect(page.getByTestId("result")).toHaveCount(0);
  await expect(page.getByTestId("busy")).toHaveCount(0);
  await expect(page.getByRole("alert").filter({ hasText: "PDF" })).toBeVisible();
});
