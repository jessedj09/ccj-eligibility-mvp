// 첫 화면(/) 밖의 화면들 — 가운데 폭 안에 그린다(첫 화면은 전체 폭 띠를 쓰므로 이 묶음 밖에 둔다, v5 F2).
// 머리띠 바로 아래 금빛 세로줄 띠(v8 시안 — 첫 화면은 머리띠와 첫 띠가 이어지므로 두지 않는다).
export default function SiteLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <>
      <div aria-hidden="true" className="h-1" style={{ background: "repeating-linear-gradient(90deg, #A8772C 0 2px, #170C0D 2px 6px)" }} />
      <div className="mx-auto w-full max-w-7xl px-4 py-5 sm:px-8 sm:py-8">{children}</div>
    </>
  );
}
