// 서비스 관리(관리자) — 12-08 사용자 결정. 공고 현황 · 사업 판정 멈춤/켜기 · 이용 집계.
// 관리자가 아니면(로그인 안 함 포함) 없는 페이지(404)와 같다 — 관리 기능이 있다는 것도 드러내지 않는다. 검색에 올리지 않는다.
// 확인은 서버에서: 로그인 쿠키로 판정 API /me를 불러 admin이 아니면 notFound().
import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import AdminPanel from "@/components/AdminPanel";
import { API_URL, SESSION_COOKIE } from "@/lib/serverApi";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "서비스 관리", robots: { index: false, follow: false } };

export default async function AdminPage() {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) notFound();
  const res = await fetch(`${API_URL}/me`, { headers: { Authorization: `Bearer ${token}` }, cache: "no-store" }).catch(() => null);
  const me = res?.ok ? ((await res.json().catch(() => null)) as { admin?: boolean } | null) : null;
  if (!me?.admin) notFound();
  return <AdminPanel />;
}
