// v8 명장면(Scene, 시안 HANDOFF 5절) — 없는 쪽(404). 기다림 화면의 명장면은 find-wait.spec.ts에서 본다.
import { expect, test } from "@playwright/test";

test("없는 주소: 404로 답하고, 명장면(자막 '이 페이지는 개봉부에 없느니라')과 첫 화면으로 가는 단추 하나를 보인다", async ({ page }) => {
  const res = await page.goto("/no-such-page");
  expect(res?.status()).toBe(404);
  const nf = page.getByTestId("not-found");
  await expect(nf.getByRole("heading", { level: 1 })).toHaveText("찾는 페이지가 없어요");
  const scene = nf.getByTestId("scene");
  await expect(scene).toHaveAttribute("role", "img");
  await expect(scene).toHaveAttribute("aria-label", "포청천 실루엣 장면 — 자막: - 이 페이지는 개봉부에 없느니라 -");
  await expect(scene.locator("text")).toHaveText("- 이 페이지는 개봉부에 없느니라 -");
  const box = (await scene.boundingBox())!;                                         // 4:3 판
  expect(Math.abs(box.width / box.height - 4 / 3)).toBeLessThan(0.02);
  const [scroll, client] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  expect(scroll).toBeLessThanOrEqual(client);
  const links = nf.getByRole("link");
  await expect(links).toHaveCount(1);
  await links.click();
  await expect(page).toHaveURL(/\/$/);
});

test("명장면: 실루엣은 천천히 다가오고 자막은 늦게 나타나며, 기기에서 '동작 줄이기'를 켜면 둘 다 멈춘다", async ({ page }) => {
  const anim = (c: string) => page.getByTestId("scene").locator(c).evaluate((el) => getComputedStyle(el).animationName);
  await page.goto("/no-such-page");
  expect(await anim(".ccj-push")).toBe("ccj-push");
  expect(await anim(".ccj-sub")).toBe("ccj-sub");
  await page.emulateMedia({ reducedMotion: "reduce" });
  expect(await anim(".ccj-push")).toBe("none");
  expect(await anim(".ccj-sub")).toBe("none");
});
