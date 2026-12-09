"use client";
// 상단 로그인 상태 — 로그인했으면 내 조건·이메일·로그아웃, 아니면 로그인·회원가입.
// '내 조건'(/me)은 로그인한 사람에게만 보인다(베타 A단계, 12-08 사용자 지시). /me로 바로 오면 그 화면이 로그인으로 보낸다.
// '서비스 관리'(/admin)는 관리자 계정에만 보인다(12-08 사용자 결정) — 공개 화면 어디에서도 링크하지 않는다.
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getMe, logout } from "@/lib/account";

export default function AccountNav() {
  const [email, setEmail] = useState<string | null | undefined>(undefined);
  const [admin, setAdmin] = useState(false);
  const path = usePathname();
  const router = useRouter();

  useEffect(() => {
    getMe().then((m) => { setEmail(m?.email ?? null); setAdmin(m?.admin === true); }).catch(() => { setEmail(null); setAdmin(false); });
  }, [path]);

  if (email === undefined) return null;
  if (!email) {
    return (
      <span className="flex items-center gap-3 text-sm" data-testid="account-nav">
        <Link href={`/login?next=${encodeURIComponent(path || "/")}`} className="text-slate-700 hover:text-blue-700">로그인</Link>
        <Link href="/signup" className="rounded-md border border-blue-700 px-2.5 py-1 text-blue-700 hover:bg-blue-50">회원가입</Link>
      </span>
    );
  }
  return (
    <span className="flex items-center gap-3 text-sm" data-testid="account-nav">
      {admin && <Link href="/admin" className="text-slate-700 hover:text-blue-700" data-testid="nav-admin">서비스 관리</Link>}
      <Link href="/me" className="font-medium text-slate-700 hover:text-blue-700" data-testid="nav-profile">내 조건</Link>
      <span className="hidden text-slate-500 sm:inline" title="로그인한 계정">{email}</span>
      <button type="button" className="text-slate-700 hover:text-blue-700"
        onClick={async () => { await logout().catch(() => null); setEmail(null); setAdmin(false); router.push("/"); router.refresh(); }}>
        로그아웃
      </button>
    </span>
  );
}
