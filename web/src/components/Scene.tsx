// '명장면'(v8 시안 HANDOFF 5절, source/scene.py를 옮김) — 90년대 사극 TV 화면 느낌의 장면: 노을 하늘·해·구름·물결 언덕 위 포청천 실루엣 + 자막.
// 사진·배우 얼굴은 쓰지 않는다(실루엣만). 판은 viewBox 640×480(4:3), filter·gradient id는 화면마다 겹치지 않게 useId로 붙인다.
// 네 겹으로 나눠 그린다 — ① 뒷그림(멈춤) ② 실루엣(천천히 다가옴, ccj-push) ③ 주사선·잡티·가장자리 어둡게(멈춤) ④ 자막(ccj-sub).
// 움직이는 겹(②·④)을 따로 떼어 두면 브라우저가 그 겹만 옮겨 그린다 — 필터가 많은 뒷그림·잡티(feTurbulence)를 매 장면 다시 그리지 않는다(휴대폰).
// 쓰지 않는 곳: 조건 입력, 결과 카드 안, '지원 어려움' 결과 옆(HANDOFF 5절).
import { Black_Han_Sans } from "next/font/google";
import { useId, type CSSProperties, type SVGProps } from "react";

// 자막 글꼴 — 이 부품에서만 쓴다(그 화면에서만 내려받음)
const caption = Black_Han_Sans({ weight: "400", display: "swap", preload: false });

const SIL = "#120909";
const ROBE = "M40 480 C 46 404 100 362 176 344 C 222 332 252 322 272 314 L 368 314 C 388 322 418 332 464 344 C 540 362 594 404 600 480 Z";
const FACE = "M256 226 C 256 190 284 178 320 178 C 356 178 384 190 384 226 C 384 270 370 300 348 318 C 336 328 304 328 292 318 C 270 300 256 270 256 226 Z";
const HAT_BODY = "M234 206 L 236 118 C 236 100 248 92 266 92 L 374 92 C 392 92 404 100 404 118 L 406 206 Z";
const HAT_TOP = "M262 112 C 262 74 284 62 320 62 C 356 62 378 74 378 112 Z";
// 물결 고리(scene.py waves의 curls를 미리 계산)
const CURLS = "M24 396 a16 16 0 1 1 32 0 a9.9 9.9 0 1 1 -19.8 0 a4.8 4.8 0 1 1 9.6 0 M79 384 a13 13 0 1 1 26 0 a8.1 8.1 0 1 1 -16.1 0 a3.9 3.9 0 1 1 7.8 0 M125 400 a15 15 0 1 1 30 0 a9.3 9.3 0 1 1 -18.6 0 a4.5 4.5 0 1 1 9.0 0 M485 392 a15 15 0 1 1 30 0 a9.3 9.3 0 1 1 -18.6 0 a4.5 4.5 0 1 1 9.0 0 M539 380 a13 13 0 1 1 26 0 a8.1 8.1 0 1 1 -16.1 0 a3.9 3.9 0 1 1 7.8 0 M588 398 a16 16 0 1 1 32 0 a9.9 9.9 0 1 1 -19.8 0 a4.8 4.8 0 1 1 9.6 0 M8 440 a12 12 0 1 1 24 0 a7.4 7.4 0 1 1 -14.9 0 a3.6 3.6 0 1 1 7.2 0 M108 446 a12 12 0 1 1 24 0 a7.4 7.4 0 1 1 -14.9 0 a3.6 3.6 0 1 1 7.2 0 M508 444 a12 12 0 1 1 24 0 a7.4 7.4 0 1 1 -14.9 0 a3.6 3.6 0 1 1 7.2 0 M608 440 a12 12 0 1 1 24 0 a7.4 7.4 0 1 1 -14.9 0 a3.6 3.6 0 1 1 7.2 0";
const BEADS: [number, number, number, string][] = [
  [262, 193, 4, "#E8C46A"], [284, 189, 4.5, "#C8403A"], [302, 187, 4, "#E8C46A"], [338, 187, 4, "#E8C46A"], [356, 189, 4.5, "#C8403A"], [378, 193, 4, "#E8C46A"],
];

function Robe(props: SVGProps<SVGPathElement>) { return <path d={ROBE} {...props} />; }

/** 늘어진 머리 · 귀 · 얼굴(턱이 좁게) · 턱수염 */
function Head() {
  return (
    <>
      <path d="M252 232 C 240 282 238 326 246 360 L 270 352 C 264 316 264 284 268 244 Z" />
      <path d="M388 232 C 400 282 402 326 394 360 L 370 352 C 376 316 376 284 372 244 Z" />
      <ellipse cx="250" cy="250" rx="12" ry="22" /><ellipse cx="390" cy="250" rx="12" ry="22" />
      <path d={FACE} />
      <path d="M270 282 C 276 338 296 398 320 444 C 344 398 364 338 370 282 C 352 300 288 300 270 282 Z" />
    </>
  );
}

/** 관모(오사모 — 양옆 날개) */
function Hat() {
  return (
    <>
      <path d={HAT_TOP} />
      <path d={HAT_BODY} />
      <path d="M238 140 C 180 140 110 138 64 134 L 64 139 C 110 143 180 146 238 147 Z" />
      <path d="M402 140 C 460 140 530 138 576 134 L 576 139 C 530 143 460 146 402 147 Z" />
      <ellipse cx="50" cy="136" rx="20" ry="9" /><ellipse cx="590" cy="136" rx="20" ry="9" />
    </>
  );
}

const box = "absolute inset-0 block h-full w-full";
const FRAME = "rounded-xl border border-yugi shadow-[0_0_0_4px_rgba(42,18,19,0.7)]";
// 넓은 화면 자막 크기 — 판 안 글자 크기·테 굵기(글자의 0.2배)를 CSS 변수로 바꾼다(SVG 글자의 px = 판 단위)
const CAP_SM = "sm:[font-size:var(--cap-sm)] sm:[stroke-width:var(--cap-sm-sw)]";

/**
 * @param text 자막(예: "- 공고문을 대령하라! -")
 * @param size 자막 글자 크기(판 640 기준 — 화면에 작게 놓일수록 크게, HANDOFF 5절 표)
 * @param sizeSm 넓은 화면(sm 이상)에서 자막 크기를 달리 할 때(첫 화면: 휴대폰 44 · PC 40)
 * @param decorative 꾸밈으로만 쓸 때(예: 알림 영역 안) — 화면 읽기에서 뺀다
 * @param frame 틀(둥글기·테·그림자)을 바꿀 때 — 기본 틀을 통째로 갈아 끼운다(첫 화면 휴대폰은 위아래 테만, 화면 너비 가득)
 */
export default function Scene({ text, size = 40, sizeSm, className = "", decorative = false, frame = FRAME }:
  { text: string; size?: number; sizeSm?: number; className?: string; decorative?: boolean; frame?: string }) {
  const u = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const id = (k: string) => `${u}-${k}`;
  const url = (k: string) => `url(#${id(k)})`;
  return (
    <figure {...(decorative ? { "aria-hidden": true } : { role: "img", "aria-label": `포청천 실루엣 장면 — 자막: ${text}` })} data-testid="scene"
      className={`relative m-0 aspect-[4/3] overflow-hidden bg-meok ${frame} ${className}`}>
      {/* ① 뒷그림 — 노을 하늘·해·법정 뒷그림의 구름과 물결 언덕 */}
      <svg viewBox="0 0 640 480" preserveAspectRatio="xMidYMid slice" aria-hidden="true" className={box}>
        <defs>
          <linearGradient id={id("sky")} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#D4544A" /><stop offset="0.55" stopColor="#EC8A72" /><stop offset="1" stopColor="#F4B38C" /></linearGradient>
          <radialGradient id={id("sun")} cx="0.42" cy="0.38" r="0.62"><stop offset="0" stopColor="#E0473A" /><stop offset="0.75" stopColor="#C02F28" /><stop offset="1" stopColor="#A3241F" /></radialGradient>
          <filter id={id("glow")} x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="14" /></filter>
          <filter id={id("soft")}><feGaussianBlur stdDeviation="0.6" /></filter>
        </defs>
        <g filter={url("soft")}>
          <rect width="640" height="480" fill={url("sky")} />
          <circle cx="232" cy="176" r="150" fill="#F6B08A" opacity="0.35" filter={url("glow")} />
          <circle cx="232" cy="176" r="112" fill={url("sun")} />
          <circle cx="96" cy="70" r="14" fill="none" stroke="#B8302A" strokeWidth="5" /><circle cx="96" cy="70" r="5" fill="#B8302A" />
          <circle cx="560" cy="60" r="11" fill="none" stroke="#B8302A" strokeWidth="4" /><circle cx="560" cy="60" r="4" fill="#B8302A" />
          <g opacity="0.92">
            <path d="M486 150 c0-20 18-30 34-22 c6-18 30-22 42-8 c10-12 34-10 38 8 c16-2 28 10 24 26 c-6 12-20 14-30 10 l-96 0 c-10 2-14-8-12-14 z" fill="#3D5F9C" />
            <path d="M498 146 c4-10 16-12 24-6 M548 130 c6-8 20-8 26 2 M590 150 c8-4 18 0 18 8" fill="none" stroke="#F3E7CF" strokeWidth="3" strokeLinecap="round" />
          </g>
          <g opacity="0.85">
            <path d="M40 190 c0-14 13-22 25-16 c5-13 22-15 30-5 c8-8 24-6 26 6 c12-1 18 8 15 17 l-86 6 c-8 0-12-4-10-8 z" fill="#3D5F9C" />
            <path d="M54 186 c4-8 12-9 18-4 M92 172 c5-6 15-6 19 2" fill="none" stroke="#F3E7CF" strokeWidth="3" strokeLinecap="round" />
          </g>
          <path d="M0 372 C 60 340 110 344 160 366 C 210 388 250 372 290 356 L 350 356 C 390 372 430 388 480 366 C 530 344 580 340 640 372 L 640 480 L 0 480 Z" fill="#2F7A6C" />
          <path d="M0 410 C 50 386 100 392 150 410 C 200 428 250 418 300 404 L 340 404 C 390 418 440 428 490 410 C 540 392 590 386 640 410 L 640 480 L 0 480 Z" fill="#23605A" />
          <path d="M0 450 C 60 432 120 438 180 452 C 240 466 300 458 320 456 C 340 458 400 466 460 452 C 520 438 580 432 640 450 L 640 480 L 0 480 Z" fill="#1B4C49" />
          <path d={CURLS} fill="none" stroke="#F3E7CF" strokeWidth="3" strokeLinecap="round" opacity="0.9" />
        </g>
      </svg>

      {/* ② 실루엣 — 아래 가운데를 기준으로 천천히 다가온다(14초 1→1.05 되풀이, 동작 줄이기면 멈춤) */}
      <div className={`${box} ccj-push`} style={{ transformOrigin: "50% 100%" }}>
        <svg viewBox="0 0 640 480" preserveAspectRatio="xMidYMid slice" aria-hidden="true" className="block h-full w-full">
          <defs>
            <linearGradient id={id("rimfade")} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#fff" /><stop offset="0.6" stopColor="#fff" stopOpacity="0.7" /><stop offset="1" stopColor="#fff" stopOpacity="0.25" /></linearGradient>
            <mask id={id("rimmask")}><rect width="640" height="480" fill={url("rimfade")} /></mask>
            <filter id={id("rim")} x="-5%" y="-5%" width="110%" height="110%">
              <feMorphology in="SourceAlpha" operator="dilate" radius="2.4" result="d" />
              <feComposite in="d" in2="SourceAlpha" operator="out" result="ring" />
              <feFlood floodColor="#FFD98A" />
              <feComposite in2="ring" operator="in" result="r" />
              <feGaussianBlur in="r" stdDeviation="1.6" result="rb" />
              <feMerge><feMergeNode in="rb" /><feMergeNode in="r" /></feMerge>
            </filter>
            <linearGradient id={id("hatsheen")} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#FFE0A8" stopOpacity="0.16" /><stop offset="0.55" stopColor="#FFE0A8" stopOpacity="0" /></linearGradient>
            <radialGradient id={id("facesheen")} cx="0.38" cy="0.3" r="0.7"><stop offset="0" stopColor="#C08A4E" stopOpacity="0.22" /><stop offset="1" stopColor="#C08A4E" stopOpacity="0" /></radialGradient>
            <radialGradient id={id("robesheen")} cx="0.5" cy="0" r="0.75"><stop offset="0" stopColor="#C99A45" stopOpacity="0.14" /><stop offset="1" stopColor="#C99A45" stopOpacity="0" /></radialGradient>
          </defs>
          {/* 노을빛 테두리(위는 진하게, 아래로 옅게) */}
          <g mask={url("rimmask")} filter={url("rim")} fill={SIL}><Robe /><Head /><Hat /></g>
          <Robe fill="#2A1213" />
          <Robe fill={url("robesheen")} />
          <path d="M150 360 c10-14 30-14 36 0 c4 10-6 16-12 10 M470 360 c-10-14-30-14-36 0 c-4 10 6 16 12 10 M120 410 c12-10 30-8 34 4 M520 410 c-12-10-30-8-34 4"
            fill="none" stroke="#8A6A3A" strokeWidth="3" strokeLinecap="round" opacity="0.75" />
          <path d="M286 318 L 320 392 L 354 318" fill="none" stroke="#B9AD96" strokeWidth="9" strokeLinejoin="round" />
          <g fill={SIL}><Head /><Hat /></g>
          <path d={FACE} fill={url("facesheen")} />
          <path d={`${HAT_BODY} ${HAT_TOP}`} fill={url("hatsheen")} />
          <path d="M264 112 L 376 112 M240 118 C 240 102 250 96 266 96 L 374 96 C 390 96 400 102 400 118" fill="none" stroke="#6B4A2A" strokeWidth="2" opacity="0.85" />
          <path d="M240 196 C 280 182 360 182 400 196 L 400 206 C 360 192 280 192 240 206 Z" fill="#C9A04E" />
          <path d="M240 196 C 280 182 360 182 400 196" fill="none" stroke="#FFE6A6" strokeWidth="1.6" opacity="0.9" />
          {BEADS.map(([x, y, r, c]) => <circle key={x} cx={x} cy={y} r={r} fill={c} />)}
          <ellipse cx="320" cy="174" rx="15" ry="12" fill="#C9A04E" /><ellipse cx="320" cy="174" rx="9.5" ry="7.5" fill="#3E9E6A" /><ellipse cx="317" cy="171" rx="3" ry="2" fill="#BFE8CF" />
          {/* 이마의 초승달 */}
          <path d="M326 212 C 318 216 316 226 322 232 C 314 230 312 216 326 212 Z" fill="#F2CF7A" stroke="#F2CF7A" strokeWidth="1.5" strokeLinejoin="round" />
          <path d="M274 228 C 286 230 298 236 308 244 L 304 248 C 294 242 284 238 272 236 Z M366 228 C 354 230 342 236 332 244 L 336 248 C 346 242 356 238 368 236 Z" fill="#C08A4E" opacity="0.9" />
          <path d="M286 254 L 304 256 M354 254 L 336 256" stroke="#7A4A2C" strokeWidth="2.6" strokeLinecap="round" fill="none" opacity="0.8" />
          <path d="M296 284 C 304 280 314 282 320 286 C 326 282 336 280 344 284 C 336 286 328 288 320 290 C 312 288 304 286 296 284 Z" fill="#0A0505" />
          <path d="M308 292 L 332 292 C 332 306 327 314 320 314 C 313 314 308 306 308 292 Z" fill="#4A0F0C" stroke="#7A4A2C" strokeWidth="1.4" opacity="0.95" />
          <path d="M270 282 C 276 338 296 398 320 444 C 344 398 364 338 370 282" fill="none" stroke="#4A2A1C" strokeWidth="2" opacity="0.8" />
        </svg>
      </div>

      {/* ③ 옛 TV 화면 — 주사선·잡티·가장자리 어둡게(멈춤) */}
      <svg viewBox="0 0 640 480" preserveAspectRatio="xMidYMid slice" aria-hidden="true" className={box}>
        <defs>
          <radialGradient id={id("vig")} cx="0.5" cy="0.48" r="0.72"><stop offset="0.6" stopColor="#000" stopOpacity="0" /><stop offset="1" stopColor="#000" stopOpacity="0.55" /></radialGradient>
          <pattern id={id("scan")} width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="1.4" fill="#000" opacity="0.16" /></pattern>
          <filter id={id("noise")}>
            <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="3" />
            <feColorMatrix values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 0.10 0" />
          </filter>
        </defs>
        <rect width="640" height="480" fill={url("scan")} />
        <rect width="640" height="480" filter={url("noise")} />
        <rect width="640" height="480" fill={url("vig")} />
      </svg>

      {/* ④ 자막 — 0.7초 뒤 아래에서 올라온다. 따로 떼어 두어 나타나는 동안 ③의 잡티를 다시 계산하지 않게(검토 권고) */}
      <svg viewBox="0 0 640 480" preserveAspectRatio="xMidYMid slice" aria-hidden="true" className={box}>
        <text className={sizeSm ? `ccj-sub ${CAP_SM}` : "ccj-sub"} x="320" y="446" textAnchor="middle" fontSize={size} fill="#FFF8DE" stroke="#0A0A0A"
          strokeWidth={(size * 0.2).toFixed(1)} strokeLinejoin="round" paintOrder="stroke" letterSpacing="1"
          style={{ fontFamily: `${caption.style.fontFamily}, var(--font-noto), sans-serif`,
            ...(sizeSm && { "--cap-sm": `${sizeSm}px`, "--cap-sm-sw": `${(sizeSm * 0.2).toFixed(1)}px` }) } as CSSProperties}>
          {text}
        </text>
      </svg>
    </figure>
  );
}
