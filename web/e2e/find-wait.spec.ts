// 흥신소 기다림 화면(v5 F3-2, 시안 v5-Wait-mobile) — 새로 찾는 동안만. 단계는 실제 응답으로만 넘어가고(서버 연결 = /health,
// 공고 불러오기·자격 확인 = /find), 꾸며 낸 진행 막대·숫자는 없다. 결과가 오면 세 칸 건수를 1초 안에 세어 올린 뒤 결과로.
// 세어 올리기는 페이지 시계를 멈춰 두고 한 단계씩 넘겨 본다(page.clock).
import { expect, test, type Page, type Request } from "@playwright/test";
import { openQuestions, seedFind, walkSteps } from "./steps";

const API = "http://127.0.0.1:8765";
const DAY = "2026-11-10";
const S3 = ["eligible", "check", "unlikely"] as const;
const FIND = (u: URL) => u.port === "8765" && u.pathname === "/find";
type Body = { profile: unknown; [k: string]: unknown };
type Find = { items: unknown[]; status3_counts: Record<string, number>; unjudged_count: number };

// /find를 붙잡아 둔다 — 놓으면 서버로 보낸다
async function holdFind(page: Page) {
  let release!: () => void;
  const gate = new Promise<void>((r) => { release = r; });
  const sent: Body[] = [];
  await page.route(FIND, async (route) => {
    sent.push(route.request().postDataJSON());
    await gate;
    await route.continue();
  });
  return { sent, release: () => release() };
}

test("새로 찾으면 기다림 화면 — 단계는 실제 응답으로 넘어가고, 결과가 오면 세 칸 건수를 세어 올린 뒤 결과로", async ({ page, request }) => {
  await page.clock.install();
  const find = await holdFind(page);
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page);
  await page.getByTestId("step-next").click();

  const wait = page.getByTestId("find-wait");
  await expect(wait).toBeVisible();
  await expect(page.getByTestId("wait-title")).toHaveText("모집 중인 공고 확인 중");      // 건수는 결과가 와야 안다
  await expect(page.getByTestId("wait-step-1")).toHaveAttribute("data-state", "done"); // /health 응답
  await expect(page.getByTestId("wait-step-2")).toHaveAttribute("data-state", "now");
  await expect(page.getByTestId("wait-step-2")).toHaveAttribute("aria-current", "step");
  await expect(page.getByTestId("wait-step-3")).toHaveAttribute("data-state", "wait");
  await expect(page.getByTestId("wait-step-4")).toHaveAttribute("data-state", "wait");
  await expect(page.getByTestId("wait-counts")).toHaveCount(0);                    // 결과 전에는 건수·진행 막대가 없다
  await expect(wait.getByRole("progressbar")).toHaveCount(0);
  await expect(wait).toContainText("처음 접속하면 1분 정도 걸릴 수 있어요");
  const scene = wait.getByTestId("scene");                                          // v8 명장면 — 제목·단계 목록 위
  await expect(scene).toHaveAttribute("aria-label", "포청천 실루엣 장면 — 자막: - 모집 공고를 전부 살피거라! -");
  expect((await scene.boundingBox())!.y).toBeLessThan((await page.getByTestId("wait-title").boundingBox())!.y);
  const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(over).toBeLessThanOrEqual(1);

  await expect.poll(() => find.sent.length).toBe(1);
  const want: Find = await (await request.post(`${API}/find`, { data: find.sent[0] })).json();
  await page.clock.pauseAt(Date.now() + 2_000);                                     // 여기부터 시계를 손으로 넘긴다
  find.release();
  const n = want.items.length;
  await expect(page.getByTestId("wait-title")).toHaveText(`모집 중인 공고 ${n}건 확인 중`);
  await expect(page.getByTestId("wait-step-2")).toHaveAttribute("data-state", "done");
  await expect(page.getByTestId("wait-step-2")).toContainText(`${n}건`);
  await expect(page.getByTestId("wait-step-3")).toHaveAttribute("data-state", "now");
  for (const s of S3) await expect(page.getByTestId(`wait-count-${s}`)).toHaveText("0");   // 0부터 센다
  if (want.unjudged_count) await expect(page.getByTestId("wait-unjudged")).toContainText(`판정하지 않는 공고 ${want.unjudged_count}건`);   // 제목 N건과 k / n이 다른 까닭
  else await expect(page.getByTestId("wait-unjudged")).toHaveCount(0);

  await page.clock.runFor(1_000);                                                   // 1초 안에 다 센다
  for (const s of S3) await expect(page.getByTestId(`wait-count-${s}`)).toHaveText(String(want.status3_counts[s]));
  await expect(page.getByTestId("wait-step-3")).toHaveAttribute("data-state", "done");
  await expect(page.getByTestId("wait-step-4")).toHaveAttribute("data-state", "now");
  await expect(page.getByTestId("find-list")).toHaveCount(0);

  await page.clock.runFor(500);
  await expect(page.getByTestId("find-list")).toBeVisible();
  await expect(wait).toHaveCount(0);
  for (const s of S3) await expect(page.getByTestId(`count-${s}`)).toHaveText(String(want.status3_counts[s]));
});

test("기기에서 '동작 줄이기'를 켜면 세어 올리지 않고 결과가 오자마자 결과로", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.clock.install();
  const find = await holdFind(page);
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page);
  await page.getByTestId("step-next").click();
  await expect(page.getByTestId("find-wait")).toBeVisible();
  for (const c of [".ccj-push", ".ccj-sub"])                                         // 명장면도 멈춘다
    expect(await page.getByTestId("scene").locator(c).evaluate((el) => getComputedStyle(el).animationName)).toBe("none");
  await expect.poll(() => find.sent.length).toBe(1);
  await page.clock.pauseAt(Date.now() + 2_000);                                     // 시계를 멈춰 둬도
  find.release();
  await expect(page.getByTestId("find-list")).toBeVisible();                        // 기다리지 않고 결과
  await expect(page.getByTestId("find-wait")).toHaveCount(0);
});

test("서버가 오류를 내면 기다림 화면을 닫고 마지막 질문에서 서버 문구를 보인다", async ({ page }) => {
  await page.route(FIND, (r) => r.fulfill({ status: 503, json: { detail: "판정 서버 점검 중입니다. 잠시 뒤 다시 눌러 주세요." } }));
  await page.goto(`/find?at=${DAY}`);
  await walkSteps(page);
  await page.getByTestId("step-next").click();
  await expect(page.getByRole("alert").filter({ hasText: "판정 서버 점검 중입니다" })).toBeVisible();
  await expect(page.getByTestId("find-wait")).toHaveCount(0);
  await expect(page.getByTestId("step-title")).toHaveText("사는 곳을 알려 주세요");
  await expect(page.getByTestId("step-next")).toBeEnabled();                        // 그대로 다시 누른다
});

// 거르기는 4번째 질문으로 옮겨 '공고 찾기'(새로 찾기 = 기다림 화면)로만 바뀐다(F3-3a) — 결과 화면에서 다시 찾는 길은 추가 질문 '다시 판정'
test("추가 질문에 답해 '다시 판정'할 때는 기다림 화면 없이 결과 화면 그대로", async ({ page }) => {
  const profile = {
    schema: "ccj-profile/1",
    master: { birth_date: "1998-03-01", home_self: "무주택", home_household: "무주택", income_household: 3000000,
      assets_household: 50000000, car_household: null },                         // 자동차 가액 모름 → 추가 질문
    common: { marital_status: "미혼", household_size: 1, house_head_status: "세대주", residence_area: "서울특별시",
      has_subscription_account: false, children_birth_dates: [] },
  };
  await seedFind(page, `/find?at=${DAY}`, { profile, area: "all" });             // 되살려 다시 찾을 때도 기다림 화면을 지나 결과로
  const q = (await openQuestions(page))!;
  await q.locator('[data-field="master.car_household"] input').fill("0");
  const find = await holdFind(page);
  await q.getByTestId("find-rejudge").click();
  await expect.poll(() => find.sent.length).toBe(1);
  await expect(page.getByTestId("find-wait")).toHaveCount(0);
  await expect(page.getByTestId("find-list")).toBeVisible();
  const answered = page.waitForResponse((r: { request: () => Request }) => FIND(new URL(r.request().url())));
  find.release();
  await answered;
  await expect(page.getByTestId("find-wait")).toHaveCount(0);
  await expect(page.getByTestId("find-list")).toBeVisible();
});
