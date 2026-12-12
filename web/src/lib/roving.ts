// 고르기 묶음(radiogroup)·탭 묶음(tablist)의 키보드 관례(WAI-ARIA) — 묶음 안에서는 화살표로 옮겨 다니고, Tab 키로는 묶음에 한 번만 들른다.
// 묶음 상자에 onKeyDown={arrowPick}, 각 칸에 tabIndex={roving(고른 칸인가, 고른 칸이 없을 때 첫 칸인가)}.
import type { KeyboardEvent } from "react";

const MOVE: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 1, ArrowUp: -1 };

/** 화살표·Home·End로 다음 칸에 포커스를 옮기고 그 칸을 고른다(누른 것과 같다). 막힌 칸은 건너뛴다.
 * 탭 묶음은 가로라 위·아래 화살표는 건드리지 않는다(화면 넘김 그대로). */
export function arrowPick(e: KeyboardEvent<HTMLElement>) {
  const box = e.currentTarget;
  const radio = box.getAttribute("role") === "radiogroup";
  const items = Array.from(box.querySelectorAll<HTMLButtonElement>(radio ? '[role="radio"]' : '[role="tab"]')).filter((b) => !b.disabled);
  const i = items.indexOf(document.activeElement as HTMLButtonElement);
  if (i < 0 || items.length < 2) return;
  let j: number;
  if (e.key === "Home") j = 0;
  else if (e.key === "End") j = items.length - 1;
  else if (e.key in MOVE && (radio || e.key === "ArrowRight" || e.key === "ArrowLeft")) j = (i + MOVE[e.key] + items.length) % items.length;
  else return;
  e.preventDefault();
  items[j].focus();
  items[j].click();
}

/** 묶음에서 Tab 키가 들르는 칸 하나 — 고른 칸, 고른 칸이 없으면 첫 칸 */
export const roving = (on: boolean, firstWhenNone = false) => (on || firstWhenNone ? 0 : -1);
