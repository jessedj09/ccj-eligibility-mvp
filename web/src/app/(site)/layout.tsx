// 첫 화면(/) 밖의 화면들 — 가운데 폭 안에 그린다(첫 화면은 전체 폭 띠를 쓰므로 이 묶음 밖에 둔다, v5 F2).
export default function SiteLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <div className="mx-auto w-full max-w-7xl px-4 py-5 sm:px-8 sm:py-8">{children}</div>;
}
