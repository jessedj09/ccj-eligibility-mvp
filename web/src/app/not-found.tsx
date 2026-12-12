// 없는 쪽(404) — 가운데 명장면(v8 HANDOFF 5절 — 자막 '- 이 페이지는 개봉부에 없느니라 -', 36)과 첫 화면으로 가는 단추 하나.
import Link from "next/link";
import Scene from "@/components/Scene";

export default function NotFound() {
  return (
    <>
      {/* 머리띠 아래 금빛 세로줄 띠 — (site) 화면들과 같게(이 쪽은 묶음 밖이라 직접 둔다) */}
      <div aria-hidden="true" className="h-1" style={{ background: "repeating-linear-gradient(90deg, #A8772C 0 2px, #170C0D 2px 6px)" }} />
      <section data-testid="not-found" aria-labelledby="nf-title" className="mx-auto flex w-full max-w-xl flex-col items-center gap-6 px-4 py-10 text-center sm:py-14">
        <Scene text="- 이 페이지는 개봉부에 없느니라 -" size={36} className="w-full max-w-[480px]" />
        <div className="flex flex-col gap-2">
          <h1 id="nf-title" className="text-2xl font-black tracking-tight text-ink">찾는 페이지가 없어요</h1>
          <p className="text-[15px] text-ink-soft">주소가 바뀌었거나 없어진 페이지예요.</p>
        </div>
        <Link href="/" className="ccj-press ccj-btn-main flex min-h-[52px] items-center gap-1.5 rounded-[10px] px-7 text-base font-black">
          첫 화면으로 <span className="ccj-arrow" aria-hidden="true">→</span>
        </Link>
      </section>
    </>
  );
}
