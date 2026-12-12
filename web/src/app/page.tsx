// 첫 화면(v5 F2 — 12-12 사용자 승인 시안 v5-Landing·v5-Landing-mobile).
// 문 두 개: 흥신소(/find)와 재판소(/court). 재판소 문에는 검색 칸 없이 PDF 올리기만 둔다(12-12 사용자 결정).
// '지금 모집 중' 구역(LiveNow)은 브라우저에서 늦게 채운다 — 첫 화면이 잠든 서버를 기다리지 않게(v5 B3).
// 움직임(2초 안): 제목 붓질 → 명장면 → 문. 첫 화면 아래 결과 예시(숫자 → 줄 → 도장)는 화면에 보일 때 이어서 돈다(PlayWhenSeen).
// 기기에서 '동작 줄이기'를 켜면 globals.css가 모두 멈춘다.
// v8(HANDOFF 2·4장): 흑적 바탕에 붉은 빛·구름 무늬(머리띠와 이어짐), 제목 붓글씨는 금박, 흥신소 문은 금 카드 + 먹 단추, 재판소 문은 먹 칸 + 놋 테.
// v8 3단계(HANDOFF 5·6장): 첫 화면 오른쪽(휴대폰은 맨 위)에 명장면, 결과 예시는 첫 화면에서 빼서 '결과는 세 가지로 나와요' 아래로.
//   '이용 방법' → '판정은 이렇게 진행돼요'(01~04), '판정 방식'(엔진 단계 줄) → '결과는 세 가지로 나와요'(편액 공명정대는 그대로).
import Link from "next/link";
import { Fragment, type CSSProperties } from "react";
import LiveNow from "@/components/LiveNow";
import PlayWhenSeen from "@/components/PlayWhenSeen";
import Scene from "@/components/Scene";

const d = (s: number) => ({ "--d": `${s}s` }) as CSSProperties;

const TONE = {
  ok: { label: "지원 가능", text: "text-ok", bg: "bg-ok-bg" },
  chk: { label: "확인 필요", text: "text-chk", bg: "bg-chk-bg" },
  no: { label: "지원 어려움", text: "text-no", bg: "bg-no-bg" },
} as const;

// 결과 예시 — 화면 모양만 보여 주는 가상 공고다. 실제 공고 이름에 엔진이 내지 않은 판정을 붙이지 않는다(12-12 사용자 결정 '가상 예시만').
const SAMPLE_COUNTS = [["ok", 1], ["chk", 22], ["no", 9]] as const;
const SAMPLE_ROWS = [
  ["○○지구 50년 공공임대", "ok", "지원 가능"],
  ["△△지구 행복주택", "chk", "확인 필요 · 소득"],
  ["□□지구 신혼희망타운", "no", "어려움 · 소득 초과"],
] as const;

// 판정은 이렇게 진행돼요 — 글은 시안 v8 HANDOFF 6절 그대로
const STEPS = [
  ["모집 공고 모으기", "LH·SH 모집 공고를 하루 다섯 번 모아, 지금 모집 중인 공고만 보여 줘요."],
  ["자격 기준 찾기", "공고문에서 나이·혼인·소득·자산·무주택·사는 곳 기준을 찾아, 적힌 쪽수와 함께 정리해요."],
  ["내 조건과 맞춰 보기", "입력한 조건을 기준 하나하나와 비교해요. 같은 조건을 넣으면 언제나 같은 판정이 나와요."],
  ["모르면 '확인 필요'", "정보가 모자라거나 공고문을 아직 읽지 못했으면 '지원 가능'이라 하지 않고, 무엇을 알려 주면 되는지 함께 보여 줘요."],
] as const;

// 결과는 세 가지로 나와요 — 세 상태의 뜻(HANDOFF 6절 그대로, ✓ 자리에는 초록 체크 그림 Tick)
const MEANING = [
  ["ok", "공고문의 자격 기준을 모두 충족해요. 맞는 조건을 ✓로 보여 줘요."],
  ["chk", "맞는 조건은 ✓로, 더 알려 주거나 확인할 것은 따로 보여 줘요."],
  ["no", "충족하지 못한 기준과 그 까닭을 보여 줘요."],
] as const;

// 결과 카드 칩의 충족 표시(FindList Icon 'eligible')와 같은 그림. 글자 ✓는 글꼴에 따라 √처럼 보여서(운영 지적) 그림으로 쓴다.
// 그림은 화면 읽기에서 빼고 숨은 글 '체크 표시'를 둔다 — 문장 한가운데 role="img"는 iOS VoiceOver가 읽기 단위를 끊어서(검토 권고)
function Tick() {
  return (
    <>
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" className="mx-0.5 inline-block align-[-2px]">
        <circle cx="8" cy="8" r="8" fill="#1E7A46" />
        <path d="M4.5 8.2l2.3 2.3 4.7-4.9" stroke="#fff" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span className="sr-only">체크 표시</span>
    </>
  );
}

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

// 첫 화면 명장면 틀 — 휴대폰은 머리띠 아래 화면 너비 가득(위아래 테만), PC는 오른쪽 칸 480px(둥근 틀 + 그림자)
const HERO_FRAME = "border-y border-yugi sm:rounded-[14px] sm:border sm:shadow-[0_0_0_4px_rgba(42,18,19,0.7),0_24px_60px_rgba(0,0,0,0.5)]";

export default function Landing() {
  return (
    <>
      <section aria-label="첫 화면" className="relative overflow-hidden text-white"
        style={{ background: "radial-gradient(ellipse 60% 70% at 80% 45%, rgba(150,30,24,0.55) 0%, rgba(23,12,13,0) 70%), #170C0D" }}>
        <div aria-hidden="true" className="ccj-cloud ccj-cloud-under absolute inset-0" />
        <div className="relative mx-auto flex max-w-7xl flex-wrap items-center justify-center gap-x-16 gap-y-3.5 px-4 pb-8 sm:gap-y-12 sm:px-8 sm:pb-28 sm:pt-11">
          <div className="flex min-w-0 flex-[1_1_560px] flex-col gap-5 sm:gap-[30px]">
            <h1 className="flex flex-col gap-1 px-1 sm:gap-1.5 sm:px-0">
              <span className="text-[22px] font-black leading-tight tracking-[-0.03em] text-[#F3EDE6] sm:text-[40px]">지원 가능한 공고,</span>
              {/* 휴대폰은 한 줄(52px — 아주 좁은 화면은 글자를 줄여 넘치지 않게), PC는 92px */}
              <span className="ccj-brush ccj-gold font-brush whitespace-nowrap text-[min(52px,14vw)] font-normal leading-none sm:whitespace-normal sm:text-[92px]">
                포청천이 가려 드립니다
              </span>
            </h1>

            <div className="grid gap-3.5 sm:gap-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(260px, 100%), 1fr))" }}>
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
                <span className="mt-1.5 flex min-h-12 items-center justify-center gap-2 rounded-[10px] border-[1.5px] border-geum-ink bg-geum-ink/[0.08] text-base font-black text-[#F2D488] sm:mt-auto sm:min-h-[50px]">
                  <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" className="flex-none">
                    <path d="M6 3h8l4 4v14H6z" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
                    <path d="M12 17v-6M9.5 13.5L12 11l2.5 2.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  공고문 PDF 올리기 <span className="ccj-arrow" aria-hidden="true">→</span>
                </span>
              </Link>
            </div>
          </div>

          {/* 명장면(v8 HANDOFF 5절) — 휴대폰은 맨 위(화면 너비 가득, 자막 44), PC는 오른쪽 칸 480px(자막 40). 읽는 순서는 제목·문 다음.
              시안에 없는 중간 폭(태블릿·작은 노트북, 1168px 미만)은 문 아래로 내려가 가운데에 둔다 */}
          <div className="ccj-in -mx-4 order-first min-w-0 flex-[1_1_100%] sm:order-none sm:mx-0 sm:flex-[0_1_480px]" style={d(0.3)}>
            <Scene text="- 공고문을 대령하라! -" size={44} sizeSm={40} frame={HERO_FRAME} />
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

      {/* 판정은 이렇게 진행돼요 — 흰 판에 왼쪽 제목, 오른쪽 2×2 칸(좁으면 한 줄씩) */}
      <section aria-labelledby="how-title" className="mx-auto w-full max-w-7xl px-4 pt-10 sm:px-8 sm:pt-14">
        <div className="flex flex-wrap gap-x-12 gap-y-6 rounded-3xl border border-[#E6DCCD] bg-white p-5 shadow-[0_18px_40px_rgba(42,18,19,0.07)] sm:gap-y-7 sm:p-10">
          <div className="flex min-w-0 flex-[1_1_260px] flex-col gap-3.5">
            <h2 id="how-title" className="text-[26px] font-black leading-[1.35] tracking-[-0.03em] sm:text-[30px]">판정은 이렇게<br /> 진행돼요</h2>
            <p className="text-[15px] leading-[1.7] text-[#5E5552]">공고문에 적힌 자격 기준과 입력한 조건을 하나씩 맞춰 봐요.</p>
          </div>
          <ol className="grid min-w-0 flex-[999_1_640px] gap-3 sm:gap-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(300px, 100%), 1fr))" }}>
            {STEPS.map(([title, body], i) => (
              <li key={title} className="flex flex-col gap-2 rounded-2xl border border-[#EADFCB] bg-[#FBF8F2] px-5 py-[18px] sm:px-6 sm:py-[22px]">
                <span className="font-brush text-[32px] leading-[0.9] text-[#A8772C]">{String(i + 1).padStart(2, "0")}</span>
                <span className="text-lg font-black tracking-[-0.02em]">{title}</span>
                <span className="text-sm leading-[1.65] text-[#5E5552]">{body}</span>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* 결과는 세 가지로 나와요 — 편액 '공명정대' 아래 결과 예시 카드(가상 공고)와 세 상태 뜻 */}
      <section aria-labelledby="method-title" className="mx-auto flex w-full max-w-7xl flex-col items-center gap-6 px-4 pb-[72px] pt-14 sm:gap-[26px] sm:px-8 sm:pb-20 sm:pt-[72px]">
        <div aria-hidden="true" className="rounded-sm border-2 border-geumsa bg-pyeonaek px-8 py-3 shadow-[0_0_0_6px_#2A1213,0_0_0_8px_#A8772C,0_16px_30px_rgba(30,14,15,0.2)] sm:px-12 sm:py-3.5">
          <span className="font-plaque pl-[0.4em] text-[32px] tracking-[0.4em] text-geum-ink sm:text-[40px]">공명정대</span>
        </div>
        <h2 id="method-title" className="mt-2 text-center text-[22px] font-black tracking-[-0.02em] sm:text-[26px]">결과는 세 가지로 나와요</h2>
        <div className="mt-2 flex w-full flex-wrap items-center justify-center gap-x-14 gap-y-7">
          <PlayWhenSeen className="min-w-0 flex-[0_1_420px]">
            <div className="ccj-thud relative flex flex-col gap-3.5 rounded border border-t-[6px] border-[#E6DCCD] border-t-jadan px-5 pb-[22px] pt-[22px] text-ink shadow-[0_18px_40px_rgba(42,18,19,0.14)] sm:px-6 sm:pt-[26px]"
              style={{ ...d(1.78), background: "linear-gradient(180deg,#FBF8F2 0%,#F1EBDF 100%)" }}
              data-testid="landing-sample">
              <Stamp className="absolute right-3.5 top-4 h-16 w-16 sm:h-[76px] sm:w-[76px]" style={d(1.5)} />
              <p className="flex flex-col gap-1 pr-[72px] sm:pr-[84px]">
                <span className="text-[15px] font-bold">결과 예시 <span className="font-medium text-ink-soft">(가상 공고)</span></span>
                <span className="text-[13px] text-ink-soft">33세 · 신혼 · 서울 · 월 520만</span>
              </p>
              <div className="ccj-in grid grid-cols-3 gap-2" style={d(0.95)}>
                {SAMPLE_COUNTS.map(([k, n]) => (
                  <div key={k} className={`flex flex-col gap-0.5 rounded-lg p-2.5 ${TONE[k].bg}`}>
                    <span className={`text-xs font-bold ${TONE[k].text}`}>{TONE[k].label}</span>
                    <span className={`text-[26px] font-black ${TONE[k].text}`}>{n}</span>
                  </div>
                ))}
              </div>
              <ul className="flex flex-col border-t border-[#DCD2C4]">
                {SAMPLE_ROWS.map(([title, k, chip], i) => (
                  <li key={title} className="ccj-in flex items-center justify-between gap-2.5 border-b border-[#E6DDD0] px-0.5 py-3 last:border-b-0" style={d(1.05 + i * 0.1)}>
                    <span className="text-sm">{title}</span>
                    <span className={`flex-none rounded-full px-[9px] py-[3px] text-xs font-bold ${TONE[k].text} ${TONE[k].bg}`}>{chip}</span>
                  </li>
                ))}
              </ul>
              <span className="text-xs leading-normal text-ink-soft">판정은 참고용이에요. 최종 자격은 공고 기관이 정해요.</span>
            </div>
          </PlayWhenSeen>
          <dl data-testid="landing-meaning" className="flex min-w-0 max-w-[520px] flex-[1_1_420px] flex-col gap-5">
            {MEANING.map(([k, body]) => (
              <div key={k} className="flex items-baseline gap-3.5">
                <dt className={`w-24 flex-none rounded-full py-[5px] text-center text-sm font-bold ${TONE[k].text} ${TONE[k].bg}`}>{TONE[k].label}</dt>
                <dd className="text-base leading-[1.6]">
                  {body.split("✓").map((part, i) => <Fragment key={i}>{i > 0 && <Tick />}{part}</Fragment>)}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <LiveNow />
    </>
  );
}
