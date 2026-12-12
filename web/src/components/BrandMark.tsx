// 로고(v8, HANDOFF 2장) — 먹 칸 '포'(바탕 #2A1213, 놋 테, 금빛 글자) + 금박 붓글씨 '청약 포청천'. 어두운 바탕(머리띠·바닥글)에만 쓴다.
// 붉은 '공정' 세로 인장은 쓰지 않는다(12-12 사용자 결정).
export default function BrandMark({ size = "md" }: { size?: "sm" | "md" }) {
  const seal = size === "sm" ? "h-[26px] w-[26px] text-[22px] rounded-md" : "h-[28px] w-[28px] text-[25px] rounded-lg sm:h-[34px] sm:w-[34px] sm:text-[30px]";
  const word = size === "sm" ? "text-[28px]" : "text-[31px] sm:text-[36px]";
  return (
    <span className="flex items-center gap-2.5 sm:gap-3">
      <span aria-hidden="true" className={`flex items-center justify-center border border-yugi bg-meok-2 font-brush leading-none text-geum-ink ${seal}`}>포</span>
      <span className={`ccj-gold font-brush leading-none ${word}`}>청약 포청천</span>
    </span>
  );
}
