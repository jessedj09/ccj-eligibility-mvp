"use client";
// 대표 메뉴 — 흥신소·재판소 두 개(v5, 2026-12-12 사용자 결정: '모집 공고' 메뉴는 두지 않음, '청약 흥신소' → '흥신소').
// 지금 보는 메뉴만 금빛 밑줄(aria-current). 재판소 주소는 F2에서 /court로 옮긴다.
import Link from "next/link";
import { usePathname } from "next/navigation";

export const MENU = [
  { href: "/find", label: "흥신소", desc: "지원할 수 있는 공고 찾기" },
  { href: "/", label: "재판소", desc: "공고문 올리고 지원 자격 판정" },
];

export default function MainNav() {
  const path = usePathname() || "/";
  const on = (href: string) => (href === "/" ? path === "/" : path === href || path.startsWith(`${href}/`));
  return (
    <nav aria-label="대표 메뉴" className="flex items-center gap-6 sm:gap-8">
      {MENU.map((m) => (
        <Link key={m.href} href={m.href} title={m.desc} aria-current={on(m.href) ? "page" : undefined}
          className={`border-b-2 py-2.5 text-[15px] font-bold transition-colors duration-200 ${on(m.href)
            ? "border-geum-btn text-white" : "border-transparent text-[#EDE6DA] hover:text-geum-ink"}`}>
          {m.label}
        </Link>
      ))}
    </nav>
  );
}
