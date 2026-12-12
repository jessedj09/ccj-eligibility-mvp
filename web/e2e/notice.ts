// 재판소에서 등록 공고를 여는 길 — 원문 PDF 올리기(베타 A단계에서 '목록에서 고르기'를 뺐다, 12-08 사용자 지시).
// 원문은 규칙 파일의 원문 지문(sha256)으로 sample_lh·sample_sh에서 찾는다(파일 이름에 한글이 있어 이름으로 찾지 않음).
import { expect, type Page } from "@playwright/test";
import { createHash } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

const ROOT = path.resolve(__dirname, "..", "..");
let index: Map<string, string> | null = null;      // sha256 → 파일 경로(한 번만 읽는다)

/** 등록 공고 원문 PDF 경로. 없으면 null. */
export function findSourcePdf(nid: string): string | null {
  const sha = JSON.parse(readFileSync(path.join(ROOT, "rules", "notices", `${nid}.json`), "utf-8")).source.sha256;
  if (!index) {
    index = new Map();
    for (const dir of ["sample_lh", "sample_sh"])
      for (const name of readdirSync(path.join(ROOT, dir)))
        if (name.toLowerCase().endsWith(".pdf")) {
          const p = path.join(ROOT, dir, name);
          index.set(createHash("sha256").update(readFileSync(p)).digest("hex"), p);
        }
  }
  return index.get(sha) ?? null;
}

export function sourcePdf(nid: string): string {
  const p = findSourcePdf(nid);
  if (!p) throw new Error(`${nid} 원문 PDF를 찾지 못함`);
  return p;
}

/** 재판소(/court)에서 등록 공고 nid의 원문을 올려 그 공고를 연다 — 다음은 계층 고르기. */
export async function openNotice(page: Page, nid: string) {
  await page.getByTestId("pdf-input").setInputFiles(sourcePdf(nid));
  await expect(page.getByTestId("ident")).toContainText(`등록 공고 ${nid}`);
}
