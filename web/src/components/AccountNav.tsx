"use client";
// 상단 로그인 상태 — 로그인했으면 내 조건·이메일·로그아웃, 아니면 로그인·회원가입.
// '내 조건'(/me)은 로그인한 사람에게만 보인다(베타 A단계, 12-08 사용자 지시). /me로 바로 오면 그 화면이 로그인으로 보낸다.
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getMe, logout } from "@/lib/account";

export default function AccountNav() {
  const [email, setEmail] = useState<string | null | undefined>(undefined);
  const path = usePathname();
  const router = useRouter();

  useEffect(() => {
    getMe().then((m) => setEmail(m?.email ?? null)).catch(() => setEmail(null));
  }, [path]);

  if (email === undefined) return null;
  if (!email) {
    return (
      <span className="flex items-center text-sm" data-testid="account-nav">
        {/* 로그인만(v5, 12-12 사용자 결정) — 회원가입은 로그인 화면의 링크로 */}
        <Link href={`/login?next=${encodeURIComponent(path || "/")}`}
          className="ccj-press flex min-h-[40px] items-center rounded-lg border border-[#4A3A2E] px-4 font-medium text-[#EDE6DA] transition-colors duration-200 hover:border-geumsa hover:text-white">로그인</Link>
      </span>
    );
  }
  return (
    <span className="flex items-center gap-3 text-sm text-[#EDE6DA] sm:gap-4" data-testid="account-nav">
      <Link href="/me" className="py-2.5 font-bold hover:text-geum-ink" data-testid="nav-profile">내 조건</Link>
      <span className="hidden text-[#B9A9A2] lg:inline" title="로그인한 계정">{email}</span>
      <button type="button" className="py-2.5 hover:text-geum-ink"
        onClick={async () => { await logout().catch(() => null); setEmail(null); router.push("/"); router.refresh(); }}>
        로그아웃
      </button>
    </span>
  );
}
