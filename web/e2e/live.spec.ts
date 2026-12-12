// 첫 화면 '지금 모집 중'(v5 B3 GET /live/summary)과 재판소 주소로 열기(GET /target). 두 API는 뒷단 가지(B3·back-target)에 있어
// 응답 모양(계약)을 page.route로 흉내 낸다. 재판소 양식(/form)은 진짜 API를 쓴다.
import { expect, test, type Page } from "@playwright/test";

const SUMMARY = /\/live\/summary(\?|$)/;
const TARGET = /\/target\?/;

const card = (o: Record<string, unknown>) => ({
  org: "LH", region: "서울", type: "행복주택", title: "시험 공고", badge: "12.20 마감", urgent: false,
  deadline: "2026-12-20", url: null, sha: null, notice_id: null, ...o,
});

async function summary(page: Page, body: unknown, status = 200) {
  await page.route(SUMMARY, (r) => r.fulfill({ status, json: body }));
}

test("지금 모집 중: 건수·기준 시각·카드 4장 — 등록 공고는 재판소, 분석 공고는 재판소(sha), 나머지는 공식 공고 새 탭", async ({ page }) => {
  await summary(page, {
    at: "2026-12-12T15:04:00+09:00", count: 45, live_ok: true,
    cards: [
      card({ title: "등록 공고 카드", notice_id: "N12", badge: "마감 D-2", urgent: true }),
      card({ title: "분석 공고 카드", sha: "abc123" }),
      card({ title: "공식 공고 카드", url: "https://apply.lh.or.kr/x" }),
      card({ title: "링크 없는 카드" }),
    ],
  });
  await page.goto("/");
  const live = page.getByTestId("live-now");
  await expect(live.getByRole("heading", { name: /지금 모집 중/ })).toBeVisible();
  await expect(page.getByTestId("live-count")).toHaveText("45건");
  await expect(page.getByTestId("live-basis")).toHaveText("12.12 15시 기준");
  await expect(live.getByRole("link", { name: /내 조건으로 판정받기/ })).toHaveAttribute("href", "/find");
  const cards = page.getByTestId("live-card");
  await expect(cards).toHaveCount(4);
  await expect(cards.nth(0)).toHaveAttribute("href", "/court?notice_id=N12");
  await expect(cards.nth(0).getByTestId("live-badge")).toHaveText("마감 D-2");
  await expect(cards.nth(1)).toHaveAttribute("href", "/court?sha256=abc123");
  await expect(cards.nth(2)).toHaveAttribute("href", "https://apply.lh.or.kr/x");
  await expect(cards.nth(2)).toHaveAttribute("target", "_blank");
  expect(await cards.nth(3).evaluate((el) => el.tagName)).toBe("DIV");                  // 갈 곳이 없으면 링크가 아니다
});

test("지금 모집 중: 수집 목록을 못 받았으면(live_ok false) 카드는 보이고 짧은 안내를 붙인다", async ({ page }) => {
  await summary(page, { at: "2026-12-12T09:00:00", count: 2, live_ok: false, cards: [card({ notice_id: "N12" })] });
  await page.goto("/");
  await expect(page.getByTestId("live-basis")).toHaveText("12.12 9시 기준 · 모집 공고 목록을 새로 받지 못해 일부만 보여요");
  await expect(page.getByTestId("live-card")).toHaveCount(1);
});

test("지금 모집 중: 오류·0건이면 구역을 통째로 숨기고, 첫 화면은 그대로 보인다", async ({ page }) => {
  await summary(page, { detail: "오류" }, 500);
  await page.goto("/");
  await expect(page.getByTestId("door-find")).toBeVisible();
  await expect(page.getByRole("heading", { name: "공고문 원문을 기준으로 판정해요" })).toBeVisible();
  await expect(page.getByTestId("live-now")).toHaveCount(0);

  await page.unroute(SUMMARY);
  await summary(page, { at: "2026-12-12T15:00:00", count: 0, live_ok: true, cards: [] });
  await page.reload();
  await expect(page.getByTestId("door-find")).toBeVisible();
  await expect(page.getByTestId("live-now")).toHaveCount(0);
});

test("재판소 주소로 열기: ?notice_id면 그 공고의 계층 고르기로 바로 가고, 양식은 진짜 API에서 받는다", async ({ page }) => {
  let asked = "";
  await page.route(TARGET, (r) => {
    asked = new URL(r.request().url()).search;
    return r.fulfill({ json: { by: "registered", notice_id: "N12", title: "시험 등록 공고", layers: ["청년"], unsupported_layers: [] } });
  });
  await page.goto("/court?notice_id=N12");
  await expect(page.getByTestId("ident-target")).toContainText("시험 등록 공고");
  expect(asked).toBe("?notice_id=N12");
  await page.getByRole("button", { name: "청년", exact: true }).click();
  await expect(page.locator('[data-field="age"]')).toBeVisible();
});

test("재판소 주소로 열기: ?sha256은 분석 공고로 열고, 열 수 없는 공고(404)는 공고문을 올리라고 안내한다", async ({ page }) => {
  await page.route(TARGET, (r) => {
    const sha = new URL(r.request().url()).searchParams.get("sha256");
    return sha === "ok1"
      ? r.fulfill({ json: { by: "analysis", sha256: "ok1", program: "시험 분석 공고", announcement_date: "2026-12-01", layers: ["일반"], grades: {} } })
      : r.fulfill({ status: 404, json: { detail: "이 공고는 지금 바로 판정할 수 없습니다. 공고문 PDF를 올려 주세요." } });
  });
  await page.goto("/court?sha256=ok1");
  await expect(page.getByTestId("ident-target")).toContainText("시험 분석 공고");
  await expect(page.getByRole("button", { name: "일반", exact: true })).toBeVisible();

  await page.goto("/court?sha256=none");
  await expect(page.getByTestId("open-miss")).toHaveText("이 공고는 지금 바로 판정할 수 없습니다. 공고문 PDF를 올려 주세요.");
  await expect(page.getByTestId("ident-target")).toHaveCount(0);
  await expect(page.getByTestId("pdf-input")).toBeAttached();
  await expect(page.locator('p[role="alert"]')).toHaveCount(0);                         // 오류(빨강)가 아니라 안내
});
