// 로고 — 붉은 인장 '포' + 흰 붓글씨 '청약 포청천'(v5-Brand). 붉은 '공정' 세로 인장은 쓰지 않는다(12-12 사용자 결정).
export default function BrandMark({ size = "md" }: { size?: "sm" | "md" }) {
  const seal = size === "sm" ? "h-[26px] w-[26px] text-[22px] rounded" : "h-[30px] w-[30px] text-[26px] rounded-[5px] sm:h-[34px] sm:w-[34px] sm:text-[30px]";
  const word = size === "sm" ? "text-[28px]" : "text-[31px] sm:text-[36px]";
  return (
    <span className="flex items-center gap-2.5 sm:gap-3">
      <span aria-hidden="true" className={`flex items-center justify-center bg-inju font-brush leading-none text-white ${seal}`}>포</span>
      <span className={`font-brush leading-none text-white ${word}`}>청약 포청천</span>
    </span>
  );
}
