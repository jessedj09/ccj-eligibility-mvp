// 첫 화면(v5 F2 — 12-12 사용자 승인 시안 v5-Landing·v5-Landing-mobile).
// 문 두 개: 흥신소(/find)와 재판소(/court). 재판소 문에는 검색 칸 없이 PDF 올리기만 둔다(12-12 사용자 결정).
// '지금 모집 중' 구역(LiveNow)은 브라우저에서 늦게 채운다 — 첫 화면이 잠든 서버를 기다리지 않게(v5 B3).
// 움직임(2초 안): 제목 붓질 → 문 → 결과 예시 → 도장. 기기에서 '동작 줄이기'를 켜면 globals.css가 모두 멈춘다.
// v8(HANDOFF 2·4장): 흑적 바탕에 붉은 빛·구름 무늬(머리띠와 이어짐), 제목 붓글씨는 금박, 흥신소 문은 금 카드 + 먹 단추, 재판소 문은 먹 칸 + 놋 테.
import Link from "next/link";
import type { CSSProperties } from "react";
import LiveNow from "@/components/LiveNow";

const d = (s: number) => ({ "--d": `${s}s` }) as CSSProperties;

const TONE = {
  ok: { label: "지원 가능", text: "text-ok", bg: "bg-ok-bg" },
  chk: { label: "확인 필요", text: "text-chk", bg: "bg-chk-bg" },
  no: { label: "지원 어려움", text: "text-no", bg: "bg-no-bg" },
} as const;

// 결과 예시 — 화면 모양만 보여 주는 가상 공고다. 실제 공고 이름에 엔진이 내지 않은 판정을 붙이지 않는다(12-12 사용자 결정 '가상 예시만').
const SAMPLE_COUNTS = [["ok", 1], ["chk", 22], ["no", 9]] as const;
const SAMPLE_ROWS = [
  ["○○지구 50년 공공임대", "ok"],
  ["△△ 행복주택", "chk"],
  ["□□ 신혼희망타운", "no"],
] as const;

const HOW = ["조건 입력", "추가 질문 답하기", "결과 확인"];
const ENGINE = ["공고문 받기", "글자·표 읽기", "자격 조건 찾기", "원문과 대조", "기타 조항 확인"];
const PROMISES = ["정보가 부족하면 '확인 필요'로 표시", "판정 근거에 공고문 쪽수 표시"];

function Stamp({ className, style }: { className: string; style: CSSProperties }) {
  return (
    <svg viewBox="0 0 74 74" role="img" aria-label="판결 완료 인장" className={`ccj-stamp overflow-visible font-brush ${className}`} style={style}>
      <rect x="3" y="3" width="68" height="68" rx="5" fill="none" stroke="#B3261E" strokeWidth="2" className="ccj-ring" style={d(1.78)} />
      <rect x="3" y="3" width="68" height="68" rx="5" fill="none" stroke="#B3261E" strokeWidth="3.4" />
      <rect x="8.5" y="8.5" width="57" height="57" rx="2" fill="none" stroke="#B3261E" strokeWidth="1.1" />
      <text x="37" y="34" textAnchor="middle" fontSize="27" fill="#B3261E">판결</text>
      <text x="37" y="59" textAnchor="middle" fontSize="27" fill="#B3261E">완료</text>
    </svg>
  );
}

export default function Landing() {
  return (
    <>
      <section aria-label="첫 화면" className="relative overflow-hidden text-white"
        style={{ background: "radial-gradient(ellipse 60% 70% at 80% 45%, rgba(150,30,24,0.55) 0%, rgba(23,12,13,0) 70%), #170C0D" }}>
        <div aria-hidden="true" className="ccj-cloud ccj-cloud-under absolute inset-0" />
        <div className="relative mx-auto flex max-w-7xl flex-wrap items-center gap-x-16 gap-y-6 px-4 pt-5 sm:gap-y-12 sm:px-8 sm:pb-28 sm:pt-11">
          <div className="flex min-w-0 flex-[1_1_640px] flex-col gap-4 sm:gap-[30px]">
            <h1 className="flex flex-col gap-1 px-1 sm:gap-1.5 sm:px-0">
              <span className="text-[22px] font-black leading-tight tracking-[-0.03em] text-[#F3EDE6] sm:text-[40px]">지원 가능한 공고,</span>
              <span className="ccj-brush ccj-gold font-brush text-[58px] font-normal leading-none sm:text-[88px]">
                포청천이 <br className="sm:hidden" />가려 드립니다
              </span>
            </h1>

            <div className="grid gap-3.5 sm:gap-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(300px, 100%), 1fr))" }}>
              <Link href="/find" data-testid="door-find"
                className="ccj-door ccj-in flex flex-col gap-1.5 rounded-[14px] border border-[#F7E3A3] p-4 text-[#1E0E0F] shadow-[0_18px_44px_rgba(0,0,0,0.45)] sm:min-h-[220px] sm:gap-2.5 sm:rounded-2xl sm:p-[22px]"
                style={{ ...d(0.5), background: "linear-gradient(180deg, #F6DD9C 0%, #E4BC6A 55%, #D2A24E 100%)" }}>
                <span className="flex flex-wrap items-baseline gap-x-2.5 gap-y-2 sm:flex-col sm:items-start">
                  <span className="font-brush text-[27px] leading-none text-[#5E1712] sm:text-[32px]">흥신소</span>
                  <span className="text-lg font-black leading-snug tracking-[-0.02em] sm:text-[23px]">어떤 공고에 <br className="hidden sm:inline" />지원할 수 있을까?</span>
                </span>
                <span className="ccj-btn-main mt-1.5 flex min-h-12 items-center justify-center gap-1.5 rounded-[10px] text-base font-black sm:mt-auto sm:min-h-[50px]">
                  내 조건으로 찾기 <span className="ccj-arrow" aria-hidden="true">→</span>
                </span>
              </Link>

              <Link href="/court" data-testid="door-court"
                className="ccj-door ccj-in flex flex-col gap-1.5 rounded-[14px] border border-yugi p-4 text-white sm:min-h-[220px] sm:gap-2.5 sm:rounded-2xl sm:p-[22px]"
                style={{ ...d(0.6), background: "rgba(42,18,19,0.78)" }}>
                <span className="flex flex-wrap items-baseline gap-x-2.5 gap-y-2 sm:flex-col sm:items-start">
                  <span className="ccj-gold font-brush text-[27px] leading-none sm:text-[32px]">재판소</span>
                  <span className="text-lg font-black leading-snug tracking-[-0.02em] sm:text-[23px]">이 공고, <br className="hidden sm:inline" />나도 될까?</span>
                </span>
                <span className="mt-1.5 flex min-h-12 items-center justify-center gap-1.5 rounded-[10px] border-[1.5px] border-geum-ink bg-geum-ink/[0.08] text-base font-black text-[#F2D488] sm:mt-auto sm:min-h-[50px]">
                  공고문 PDF 올리기 <span className="ccj-arrow" aria-hidden="true">→</span>
                </span>
              </Link>
            </div>
          </div>

          {/* 결과 예시 — PC는 오른쪽 종이, 휴대폰은 화면 아래로 붙는 판(목록 줄은 PC만) */}
          <div className="-mx-4 min-w-0 flex-[1_1_100%] sm:mx-0 sm:flex-[0_1_380px]">
            <div className="ccj-in" style={d(0.7)}>
              <div className="ccj-thud relative flex flex-col gap-2.5 border-t-[5px] border-jadan px-4 pb-[18px] pt-3.5 text-ink shadow-[0_-10px_40px_rgba(0,0,0,0.4)] sm:gap-3.5 sm:rounded sm:border-t-[6px] sm:px-6 sm:pb-[22px] sm:pt-[26px] sm:shadow-[0_30px_70px_rgba(0,0,0,0.55)]"
                style={{ ...d(1.78), background: "linear-gradient(180deg,#FBF8F2 0%,#F1EBDF 100%)" }}
                data-testid="landing-sample">
                <Stamp className="absolute right-4 top-2.5 h-12 w-12 sm:right-3.5 sm:top-4 sm:h-[76px] sm:w-[76px]" style={d(1.5)} />
                <p className="flex flex-col gap-0.5 pr-16 sm:gap-1 sm:pr-[84px]">
                  <span className="text-sm font-bold sm:text-[15px]">결과 예시 <span className="font-medium text-ink-soft">(가상 공고)</span></span>
                  <span className="text-xs text-ink-soft sm:text-[13px]">33세 · 신혼 · 서울 · 월 520만</span>
                </p>
                <div className="ccj-in grid grid-cols-3 gap-1.5 sm:gap-2" style={d(0.95)}>
                  {SAMPLE_COUNTS.map(([k, n]) => (
                    <div key={k} className={`flex flex-col rounded-lg px-2.5 py-2 sm:gap-0.5 sm:p-2.5 ${TONE[k].bg}`}>
                      <span className={`text-xs font-bold ${TONE[k].text}`}>{TONE[k].label}</span>
                      <span className={`text-[22px] font-black sm:text-[26px] ${TONE[k].text}`}>{n}</span>
                    </div>
                  ))}
                </div>
                <ul className="hidden flex-col border-t border-[#DCD2C4] sm:flex">
                  {SAMPLE_ROWS.map(([title, k], i) => (
                    <li key={title} className="ccj-in flex items-center justify-between gap-2.5 border-b border-[#E6DDD0] px-0.5 py-3 last:border-b-0" style={d(1.05 + i * 0.1)}>
                      <span className="text-sm">{title}</span>
                      <span className={`flex-none rounded-full px-2.5 py-0.5 text-xs font-bold ${TONE[k].text} ${TONE[k].bg}`}>{TONE[k].label}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </div>

        {/* 첫 화면 아래 금빛 물결·세로줄 무늬(PC) */}
        <div aria-hidden="true" className="absolute inset-x-0 bottom-0 hidden h-[46px] sm:block">
          <svg width="100%" height="22" className="block">
            <defs>
              <pattern id="ccj-wave" width="64" height="22" patternUnits="userSpaceOnUse">
                <path d="M0 14 Q16 2 32 14 T64 14" fill="none" stroke="#C99A45" strokeWidth="1.4" opacity="0.7" />
                <path d="M0 20 Q16 8 32 20 T64 20" fill="none" stroke="#C99A45" strokeWidth="1" opacity="0.45" />
              </pattern>
            </defs>
            <rect width="100%" height="22" fill="url(#ccj-wave)" />
          </svg>
          <div className="h-6" style={{ background: "repeating-linear-gradient(90deg, rgba(201,154,69,0.55) 0 2px, transparent 2px 11px)" }} />
        </div>
      </section>

      <section aria-labelledby="how-title" className="mx-auto w-full max-w-7xl px-4 pt-10 sm:px-8">
        <div className="flex flex-wrap items-center gap-x-10 gap-y-4 border-b border-[#E3DAD0] pb-9">
          <h2 id="how-title" className="flex-none text-[22px] font-black tracking-[-0.02em]">이용 방법</h2>
          <ol className="grid flex-[1_1_640px] gap-3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(200px, 100%), 1fr))" }}>
            {HOW.map((s, i) => (
              <li key={s} className="flex items-center gap-3 py-1.5">
                <span className="flex h-[34px] w-[34px] flex-none items-center justify-center rounded-full bg-ink text-[15px] font-black text-geum-ink">{i + 1}</span>
                <span className="text-[17px] font-bold">{s}</span>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section aria-labelledby="method-title" className="mx-auto flex w-full max-w-7xl flex-col items-center gap-6 px-4 pb-[72px] pt-14 sm:gap-[26px] sm:px-8 sm:pt-16">
        <div aria-hidden="true" className="rounded-sm border-2 border-geumsa bg-pyeonaek px-8 py-3 shadow-[0_0_0_6px_#2A1213,0_0_0_8px_#A8772C,0_16px_30px_rgba(30,14,15,0.2)] sm:px-12 sm:py-3.5">
          <span className="font-plaque pl-[0.4em] text-[32px] tracking-[0.4em] text-geum-ink sm:text-[40px]">공명정대</span>
        </div>
        <h2 id="method-title" className="mt-2 text-center text-[22px] font-black tracking-[-0.02em] sm:text-[26px]">공고문 원문을 기준으로 판정해요</h2>
        <ol aria-label="판정 순서" className="flex flex-wrap items-center justify-center gap-2.5">
          {ENGINE.map((s, i) => (
            <li key={s} className="flex items-center gap-2.5">
              <span className="flex items-center gap-2.5 rounded-full border border-[#E3DAD0] bg-white py-2 pl-2 pr-4 sm:py-[9px] sm:pl-[9px] sm:pr-[18px]">
                <span className="flex h-[26px] w-[26px] items-center justify-center rounded-full bg-ink text-[13px] font-black text-geum-ink">{i + 1}</span>
                <span className="text-[15px] font-bold sm:text-base">{s}</span>
              </span>
              {i < ENGINE.length - 1 && <span aria-hidden="true" className="hidden text-lg text-[#A8772C] sm:inline">→</span>}
            </li>
          ))}
        </ol>
        <ul className="flex flex-wrap justify-center gap-x-7 gap-y-2.5 text-[15px] font-bold text-[#4A4240]">
          {PROMISES.map((p) => (
            <li key={p} className="flex items-center gap-2">
              <span aria-hidden="true" className="h-2 w-2 rotate-45 bg-inju" />{p}
            </li>
          ))}
        </ul>
      </section>

      <LiveNow />
    </>
  );
}
