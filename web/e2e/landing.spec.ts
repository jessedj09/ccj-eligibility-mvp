// 첫 화면(v5 F2 → v8 3단계): 제목 · 문 두 개(흥신소 /find, 재판소 /court — 검색 칸 없이 PDF 올리기만) · 명장면 ·
// '판정은 이렇게 진행돼요'(01~04) · '결과는 세 가지로 나와요'(편액 + 결과 예시 + 세 상태 뜻).
// 예전 주소 '/?from=…'(흥신소 카드의 공고문 올리기 링크)는 재판소로 넘긴다.
import { expect, test, type Page } from "@playwright/test";

async function noSideScroll(page: Page) {
  const [scroll, client] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  expect(scroll, "가로 스크롤이 생기면 안 된다").toBeLessThanOrEqual(client);
}

test("첫 화면: 제목과 문 두 개, 명장면, 판정 진행 순서와 세 가지 결과를 보이고 가로로 넘치지 않는다", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("지원 가능한 공고,");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("포청천이 가려 드립니다");
  await expect(page.getByTestId("door-find")).toHaveAttribute("href", "/find");
  await expect(page.getByTestId("door-find")).toContainText("내 조건으로 찾기");
  await expect(page.getByTestId("door-court")).toHaveAttribute("href", "/court");
  await expect(page.getByTestId("door-court")).toContainText("공고문 PDF 올리기");
  await expect(page.getByRole("searchbox")).toHaveCount(0);                                  // 검색 칸은 두지 않는다(12-12 사용자 결정)
  await expect(page.getByRole("img", { name: "포청천 실루엣 장면 — 자막: - 공고문을 대령하라! -" })).toBeVisible();

  // 판정은 이렇게 진행돼요 — 글은 시안 v8 HANDOFF 6절 그대로
  await expect(page.getByRole("heading", { name: /^판정은 이렇게\s*진행돼요$/ })).toBeVisible();
  await expect(page.getByText("공고문에 적힌 자격 기준과 입력한 조건을 하나씩 맞춰 봐요.")).toBeVisible();
  await expect(page.locator('section[aria-labelledby="how-title"] ol > li')).toHaveText([
    "01모집 공고 모으기LH·SH 모집 공고를 하루 다섯 번 모아, 지금 모집 중인 공고만 보여 줘요.",
    "02자격 기준 찾기공고문에서 나이·혼인·소득·자산·무주택·사는 곳 기준을 찾아, 적힌 쪽수와 함께 정리해요.",
    "03내 조건과 맞춰 보기입력한 조건을 기준 하나하나와 비교해요. 같은 조건을 넣으면 언제나 같은 판정이 나와요.",
    "04모르면 '확인 필요'정보가 모자라거나 공고문을 아직 읽지 못했으면 '지원 가능'이라 하지 않고, 무엇을 알려 주면 되는지 함께 보여 줘요.",
  ]);

  // 결과는 세 가지로 나와요 — 결과 예시는 가상 공고만(실제 공고 이름에 지어낸 판정을 붙이지 않는다, 12-12)
  await expect(page.getByRole("heading", { name: "결과는 세 가지로 나와요" })).toBeVisible();
  await expect(page.getByTestId("landing-sample")).toContainText("결과 예시");
  await expect(page.getByTestId("landing-sample")).toContainText("가상 공고");
  await expect(page.getByTestId("landing-sample").getByRole("listitem")).toHaveText(
    ["○○지구 50년 공공임대지원 가능", "△△지구 행복주택확인 필요 · 소득", "□□지구 신혼희망타운어려움 · 소득 초과"]);
  await expect(page.getByRole("img", { name: "판결 완료 인장" })).toBeVisible();
  const meaning = page.getByTestId("landing-meaning");                                     // <dl> — 상태 이름(dt)과 뜻(dd)
  await expect(meaning.locator("dt")).toHaveText(["지원 가능", "확인 필요", "지원 어려움"]);
  await expect(meaning.locator("dd")).toHaveText([                                         // ✓ 자리는 결과 카드 칩과 같은 초록 체크 그림 + 숨은 글 '체크 표시'(글자 ✓는 글꼴에 따라 √로 보임)
    "공고문의 자격 기준을 모두 충족해요. 맞는 조건을 체크 표시로 보여 줘요.",
    "맞는 조건은 체크 표시로, 더 알려 주거나 확인할 것은 따로 보여 줘요.",
    "충족하지 못한 기준과 그 까닭을 보여 줘요.",
  ]);
  for (const [i, n] of [[0, 1], [1, 1], [2, 0]]) await expect(meaning.locator("dd").nth(i).locator('svg[aria-hidden="true"]')).toHaveCount(n);
  await expect(meaning).not.toContainText("✓");
  await expect(page.getByRole("heading", { name: "이용 방법" })).toHaveCount(0);              // v5 구역은 바뀌었다(HANDOFF 6절)
  await expect(page.getByText("조건 4가지")).toHaveCount(0);
  // 첫 화면은 대표 메뉴 어느 것도 '지금 보는 메뉴'가 아니다
  await expect(page.getByRole("navigation", { name: "대표 메뉴" }).locator('[aria-current="page"]')).toHaveCount(0);
  await noSideScroll(page);
  await page.getByTestId("door-find").click();
  await expect(page).toHaveURL(/\/find$/);
  await expect(page.getByTestId("find-steps")).toBeVisible();                              // 흥신소는 첫 입력 단계부터(v5 F3-1)
});

// HANDOFF 5절 표: PC는 오른쪽 칸 480px·자막 40, 휴대폰은 머리띠 아래 맨 위·화면 너비 가득·자막 44, 붓글씨 제목은 한 줄
test("첫 화면 명장면: PC는 제목 오른쪽 480px, 휴대폰은 맨 위 화면 너비 가득이고 붓글씨 제목은 한 줄이다", async ({ page }) => {
  await page.goto("/");
  const scene = page.getByTestId("scene");
  await expect(scene).toBeVisible();
  const box = (await scene.boundingBox())!;
  const h1 = (await page.getByRole("heading", { level: 1 }).boundingBox())!;
  const caption = await scene.locator("text").evaluate((el) => getComputedStyle(el).fontSize);
  const vw = page.viewportSize()!.width;
  if (vw >= 1200) {
    expect(box.width).toBeCloseTo(480, 0);
    expect(box.x, "명장면은 제목 오른쪽 칸").toBeGreaterThan(h1.x + h1.width);
    expect(caption).toBe("40px");
  } else if (vw < 640) {
    expect(box.width).toBeCloseTo(vw, 0);
    expect(box.y + box.height, "명장면은 제목 위").toBeLessThanOrEqual(h1.y);
    expect(caption).toBe("44px");
  }
  expect(box.height).toBeCloseTo(box.width * 0.75, 0);                                       // 4:3
  // 붓글씨 제목이 한 줄 — 글자 높이가 한 줄 높이를 넘지 않는다
  const brush = await page.locator("h1 .ccj-brush").evaluate((el) => {
    const s = getComputedStyle(el);
    return { h: el.getBoundingClientRect().height, line: parseFloat(s.lineHeight) || parseFloat(s.fontSize) };
  });
  expect(brush.h).toBeLessThan(brush.line * 1.5);
  await noSideScroll(page);
});

// 결과 예시(도장 찍기)는 첫 화면 아래라 쪽이 열릴 때 돌면 아무도 못 본 채 끝난다 — 보일 때까지 멈춰 두었다가 이어서 돈다(검토 권고)
test("첫 화면: 결과 예시 카드의 움직임은 화면에 보일 때까지 기다렸다가 돈다", async ({ page }) => {
  await page.goto("/");
  const wrap = page.getByTestId("play-when-seen");
  const stamp = wrap.locator(".ccj-stamp");
  const state = () => stamp.evaluate((el) => getComputedStyle(el).animationPlayState);
  await expect(wrap).toHaveAttribute("data-wait", "");                                       // 처음엔 화면 밖(PC·휴대폰 모두)
  expect(await state()).toBe("paused");
  await wrap.scrollIntoViewIfNeeded();
  await expect(wrap).not.toHaveAttribute("data-wait");
  expect(await state()).toBe("running");
  await page.evaluate(() => window.scrollTo(0, 0));                                          // 한 번 보이면 다시 멈추지 않는다
  await expect(wrap).not.toHaveAttribute("data-wait");
});

test("첫 화면: 재판소 문을 누르면 재판소(/court)로 간다", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("door-court").click();
  await expect(page).toHaveURL(/\/court$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("재판소");
  await expect(page.getByTestId("pdf-input")).toBeAttached();
});

test("첫 화면: 기기에서 '동작 줄이기'를 켜면 제목·도장·명장면 움직임이 멈춘다", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const anim = (sel: string) => page.locator(sel).first().evaluate((el) => getComputedStyle(el).animationName);
  expect(await anim(".ccj-brush")).toBe("none");
  expect(await anim(".ccj-stamp")).toBe("none");
  expect(await anim(".ccj-in")).toBe("none");
  expect(await anim(".ccj-push")).toBe("none");                                             // 명장면도 멈춘다
  expect(await anim(".ccj-sub")).toBe("none");
  await expect(page.getByTestId("door-find")).toBeVisible();
});

// v8 금박(.ccj-gold)은 글자를 투명하게 하고 배경을 글자 모양으로 잘라 그린다 — 인쇄는 배경을 빼는 것이 기본이라 먹 글자로 바꾼다(검토 1d20518 ①)
test("첫 화면: 금박 글씨는 화면에서는 투명 글자 + 금 그라데이션, 인쇄하면 먹 글자로 보인다", async ({ page }) => {
  await page.goto("/");
  const gold = page.locator("h1 .ccj-gold").first();
  await expect(gold).toBeVisible();
  const look = () => gold.evaluate((el) => { const s = getComputedStyle(el); return { color: s.color, bg: s.backgroundImage }; });
  expect(await look()).toEqual({ color: "rgba(0, 0, 0, 0)", bg: expect.stringContaining("linear-gradient") });
  await page.emulateMedia({ media: "print" });
  expect(await look()).toEqual({ color: "rgb(30, 14, 15)", bg: "none" });
});

test("예전 주소 '/?from=…'은 재판소로 넘기고 안내를 그대로 보인다", async ({ page }) => {
  await page.goto(`/?from=${encodeURIComponent("시험 공고")}`);
  await expect(page).toHaveURL(/\/court\?from=/);
  await expect(page.getByTestId("from-notice")).toContainText("공고문 PDF를 공식 공고 페이지에서 내려받아 올리면");
});
