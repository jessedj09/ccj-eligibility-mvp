"use client";
// 대표 메뉴 — 흥신소·재판소 두 개(v5, 2026-12-12 사용자 결정: '모집 공고' 메뉴는 두지 않음, '청약 흥신소' → '흥신소').
// 지금 보는 메뉴만 금빛 밑줄(aria-current). 재판소는 /court(F2, 12-12 사용자 결정 — 첫 화면 /은 소개).
// 휴대폰은 앱처럼 화면 아래 메뉴(v5 F3-3c, 시안 v5-Result-mobile, 12-12 사용자 결정) — 같은 메뉴를 아이콘 + 글자로, 머리띠에는 로고만.
import Link from "next/link";
import { usePathname } from "next/navigation";

export const MENU = [
  { href: "/find", label: "흥신소", desc: "지원할 수 있는 공고 찾기" },
  { href: "/court", label: "재판소", desc: "공고문 올리고 지원 자격 판정" },
];

/** 아래 메뉴 아이콘(휴대폰만) — 흥신소 돋보기, 재판소 판결문, 계정 사람(시안 그대로) */
export function NavIcon({ name }: { name: "find" | "court" | "account" }) {
  const p = { fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true" className="sm:hidden">
      {name === "find" && <><circle cx="10.5" cy="10.5" r="6.5" {...p} strokeWidth={2} /><path d="M15.5 15.5L20 20" {...p} strokeWidth={2.2} /></>}
      {name === "court" && <><path d="M6 3h8l4 4v14H6z" {...p} /><path d="M9 13.5l2.2 2.2L15.5 11" {...p} /></>}
      {name === "account" && <><circle cx="12" cy="8.5" r="4" {...p} /><path d="M4.5 20.5c1.2-3.6 4-5.5 7.5-5.5s6.3 1.9 7.5 5.5" {...p} /></>}
    </svg>
  );
}

/** 휴대폰 아래 메뉴 한 칸(아이콘 위, 글자 아래) — 넓은 화면에서는 머리띠 글자 메뉴(금빛 밑줄) */
export const navItem = (on: boolean) =>
  `flex min-h-[56px] flex-col items-center justify-center gap-[3px] text-xs transition-colors duration-200 ` +
  `sm:min-h-0 sm:flex-row sm:border-b-2 sm:py-2.5 sm:text-[15px] sm:font-bold ` +
  (on ? "font-bold text-geum-ink sm:border-geum-btn sm:text-white" : "font-medium text-[#B9A9A2] sm:border-transparent sm:text-[#EDE6DA] sm:hover:text-geum-ink");

export default function MainNav() {
  const path = usePathname() || "/";
  const on = (href: string) => path === href || path.startsWith(`${href}/`);
  return (
    <nav aria-label="대표 메뉴" className="grid grid-cols-2 sm:flex sm:items-center sm:gap-8">
      {MENU.map((m) => (
        <Link key={m.href} href={m.href} title={m.desc} aria-current={on(m.href) ? "page" : undefined} className={navItem(on(m.href))}>
          <NavIcon name={m.href === "/find" ? "find" : "court"} />{m.label}
        </Link>
      ))}
    </nav>
  );
}
