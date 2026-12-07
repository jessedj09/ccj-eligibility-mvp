// A안(비수도권 시·군 거주 요건, docs/15) 화면 몫 — 양식이 주는 대로: 거주 시·군은 추가 질문에서만(ask_only), 거주 시·도별로 좁히고(options_by),
// 거주지를 바꾸면 비우며, 옛 지역 이름(광주광역시·전라남도)은 region_aliases로 새 이름에 맞춘다.
// 뒷단 A안이 병합되기 전에도 화면을 먼저 시험하려고, 양식·/find 응답에 A안 형식을 끼워 넣는다(키가 없으면 지금 화면과 같다).
// 양식에 이미 있으면(A안 뒷단 병합 뒤) 끼워 넣지 않고 그 모양 그대로 쓴다 — 선택지 기대값도 응답의 묶음에서 읽는다.
import { expect, test, type Page } from "@playwright/test";

const DAY = "2026-11-10";
const NEW = "전남광주통합특별시";
const OLD = ["광주광역시", "전라남도"];
const GROUPS: Record<string, string[]> = {
  경상북도: ["경상북도 구미시", "경상북도 포항시"],
  [NEW]: [`${NEW} 광산구`, `${NEW} 순천시`],
};
const field = (page: Page, name: string) => page.locator(`[data-field="${name}"]`);
const isApi = (path: string) => (u: URL) => u.port === "8765" && u.pathname === path;

type Body = Record<string, unknown> & {
  fields: Record<string, unknown>[]; region_options: string[]; region_groups: Record<string, string[]>;
};

let groups: Record<string, string[]> = GROUPS;     // 실제로 쓰인 시·도별 시·군 묶음(끼워 넣은 것 또는 API가 준 것)

function withCity(body: Body, city: boolean): Body {
  const have = body.fields.find((f) => f.name === "residence_city") as { options_by?: { groups: Record<string, string[]> } } | undefined;
  if (have?.options_by) {                             // A안 뒷단이 이미 준다 — 그대로
    if (city) groups = have.options_by.groups;
    return body;
  }
  const swap = (names: string[]) => {
    const out = names.filter((n) => !OLD.includes(n));
    if (out.length !== names.length && !out.includes(NEW)) out.splice(out.indexOf("전북특별자치도") + 1, 0, NEW);
    return out;
  };
  body.region_options = swap(body.region_options);
  body.region_groups = Object.fromEntries(Object.entries(body.region_groups).map(([g, n]) => [g, swap(n)]));
  body.region_aliases = Object.fromEntries(OLD.map((o) => [o, NEW]));
  if (city) {
    groups = GROUPS;
    const at = body.fields.findIndex((f) => f.name === "residence_area");
    body.fields.splice(at + 1, 0, {
      name: "residence_city", label: "거주 시·군·구(주민등록상)", type: "select", section: "지역", unknown: true,
      options: Object.values(GROUPS).flat(), options_by: { field: "residence_area", groups: GROUPS },
      show_if: { field: "residence_area", in: Object.keys(GROUPS) }, ask_only: true,
    });
  }
  return body;
}

async function mockForms(page: Page) {
  for (const [path, city] of [["/match/form", true], ["/find/form", false]] as const) {
    await page.route(isApi(path), async (route) => {
      const res = await route.fetch();
      await route.fulfill({ response: res, json: withCity(await res.json(), city) });
    });
  }
}

test("전체 조건 화면(/find/all)에는 거주 시·군을 그리지 않는다 — 추가 질문에서만 묻는 항목(ask_only)", async ({ page }) => {
  await mockForms(page);
  await page.goto("/find/all");
  await field(page, "residence_area").locator("select").selectOption("경상북도");
  await expect(field(page, "residence_area")).toBeVisible();
  await expect(field(page, "residence_city")).toHaveCount(0);
});

test("흥신소 추가 질문의 거주 시·군은 거주 시·도의 시·군만 보이고, 거주지를 바꾸면 비우며, 고른 값은 정규 이름 그대로 보낸다", async ({ page }) => {
  await mockForms(page);
  let first: unknown = null;
  const sent: Record<string, unknown>[] = [];
  await page.route(isApi("/find"), async (route) => {
    const req = route.request().postDataJSON();
    sent.push({ ...req.profile.common });
    if (!first) {                                       // 처음 한 번만 실제 API — 이후는 같은 응답(이 API는 아직 시·군을 모른다)
      delete req.profile.common.residence_city;
      const body = await (await route.fetch({ postData: JSON.stringify(req) })).json();
      body.questions = [{ field: "residence_city", label: "거주 시·군·구", notices: 1 }];
      first = body;
    }
    await route.fulfill({ json: first });
  });
  await page.goto(`/find?at=${DAY}`);
  await field(page, "master.birth_date").locator("input").fill("1998-03-01");
  await field(page, "residence_area").locator("select").selectOption("경상북도");
  await expect(field(page, "residence_city")).toHaveCount(0);                     // 첫 화면에는 없다
  await page.getByRole("radio", { name: "전국" }).check();
  await page.getByTestId("find-run").click();

  const city = page.getByTestId("find-questions").locator('[data-field="residence_city"] select');
  const [gb, jn] = [groups["경상북도"], groups[NEW]];
  await expect(city.locator("option")).toHaveText(["모름", ...gb]);
  await city.selectOption(gb[0]);
  await field(page, "residence_area").first().locator("select").selectOption(NEW);   // 거주지를 바꾸면
  await expect(city.locator("option")).toHaveText(["모름", ...jn]);
  await expect(city).toHaveValue("__unknown__");                                       // 시·군은 비운다
  await field(page, "residence_area").first().locator("select").selectOption("경상북도");
  await expect(city).toHaveValue("__unknown__");                                       // 되돌려도 옛 값이 살아나지 않는다
  await city.selectOption(gb[1]);
  await page.getByTestId("find-rejudge").click();
  await expect.poll(() => sent.length).toBe(2);
  expect(sent[1]).toMatchObject({ residence_area: "경상북도", residence_city: gb[1] });
});

test("불러온 내 조건 파일의 옛 지역 이름(광주광역시)은 새 이름(전남광주통합특별시)으로 채운다", async ({ page }) => {
  await mockForms(page);
  await page.goto("/find/all");
  await expect(field(page, "residence_area")).toBeVisible();
  const profile = { schema: "ccj-profile/1", master: { birth_date: "1990-05-01" }, common: { residence_area: "광주광역시" } };
  await page.getByTestId("profile-file").setInputFiles({
    name: "내조건.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(profile)),
  });
  await expect(page.getByTestId("profile-loaded")).toBeVisible();
  await expect(field(page, "residence_area").locator("select")).toHaveValue(NEW);
});
