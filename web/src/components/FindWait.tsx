"use client";
// 흥신소 기다림 화면(v5 F3-2, 시안 v5-Wait-mobile) — '공고 찾기'를 누른 뒤 결과가 나올 때까지.
// 단계는 실제 응답으로만 넘어간다: 서버 연결 = /health(또는 /find) 응답, 모집 공고 불러오기·자격 확인 = /find 응답 하나.
// 응답을 기다리는 동안 꾸며 낸 진행 막대·숫자는 보이지 않는다. 결과가 오면 세 칸 건수를 1초 안에 세어 올린 뒤 결과로 넘긴다
// (기기에서 '동작 줄이기'를 켜면 세지 않고 바로 넘긴다).
import { useEffect, useRef, useState } from "react";
import type { FindResult, Status3 } from "@/lib/api";

const COUNT_MS = 900;    // 건수를 세어 올리는 시간
const SETTLE_MS = 350;   // 다 센 뒤 '결과 정리'를 보이는 시간

type State = "done" | "now" | "wait";
const S3: { key: Status3; label: string; tone: string }[] = [
  { key: "eligible", label: "지원 가능", tone: "bg-ok-bg text-ok" },
  { key: "check", label: "확인 필요", tone: "bg-chk-bg text-chk" },
  { key: "unlikely", label: "지원 어려움", tone: "bg-no-bg text-no" },
];

export default function FindWait({ connected, result, onDone }: { connected: boolean; result: FindResult | null; onDone: () => void }) {
  const [p, setP] = useState(0);              // 세어 올린 정도(0~1) — 결과가 온 뒤에만 움직인다
  const [settled, setSettled] = useState(false);
  const done = useRef(onDone);
  useEffect(() => { done.current = onDone; }, [onDone]);
  useEffect(() => { window.scrollTo({ top: 0 }); }, []);

  useEffect(() => {
    if (!result) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      done.current();
      return;
    }
    let raf = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const t0 = performance.now();
    const tick = () => {
      const x = Math.min(1, (performance.now() - t0) / COUNT_MS);
      setP(x);
      if (x < 1) raf = requestAnimationFrame(tick);
      else {
        setSettled(true);
        timer = setTimeout(() => done.current(), SETTLE_MS);
      }
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      clearTimeout(timer);
    };
  }, [result]);

  const total = result ? result.items.length : null;
  const judged = result ? S3.reduce((n, s) => n + result.status3_counts[s.key], 0) : 0;
  const ease = 1 - Math.pow(1 - p, 3);
  const steps: { name: string; state: State; side?: string }[] = [
    { name: "서버 연결", state: connected || result ? "done" : "now" },
    { name: "모집 공고 불러오기", state: result ? "done" : connected ? "now" : "wait", side: total !== null ? `${total}건` : undefined },
    { name: "자격 확인", state: !result ? "wait" : p < 1 ? "now" : "done" },
    { name: "결과 정리", state: settled ? "now" : "wait" },
  ];
  const nowText = !connected && !result ? "판정 서버에 연결하는 중" : !result ? "모집 공고를 불러와 자격을 확인하는 중" : "결과를 정리하는 중";

  return (
    <section data-testid="find-wait" aria-labelledby="wait-title"
      className="-mx-4 -my-5 flex min-h-[78svh] flex-col gap-6 px-5 pb-6 pt-12 text-white sm:mx-auto sm:my-0 sm:min-h-[600px] sm:max-w-md sm:rounded-2xl sm:px-7"
      style={{ background: "radial-gradient(ellipse 90% 45% at 85% 30%, rgba(150,30,24,0.5) 0%, rgba(23,12,13,0) 70%), #170C0D" }}>
      <Inkstone />
      <h1 id="wait-title" className="text-center text-2xl font-black leading-snug tracking-tight" data-testid="wait-title">
        {total !== null ? `모집 중인 공고 ${total}건 확인 중` : "모집 중인 공고 확인 중"}
      </h1>
      <p className="sr-only" role="status">{nowText}</p>

      <ol className="flex flex-col gap-2" data-testid="wait-steps">
        {steps.map((s, i) => {
          const judging = i === 2 && result;
          return (
            <li key={s.name} data-testid={`wait-step-${i + 1}`} data-state={s.state} aria-current={s.state === "now" ? "step" : undefined}
              className={judging && s.state !== "wait"
                ? "flex flex-col gap-2.5 rounded-xl border border-[#A8772C] px-3.5 py-3"
                : `flex items-center gap-3 border-b border-[#3A2224] px-1 py-2.5 ${s.state === "wait" ? "opacity-60" : ""}`}
              style={judging && s.state !== "wait" ? { background: "linear-gradient(160deg, #3A1A1B 0%, #2A1213 100%)" } : undefined}>
              <span className="flex items-center gap-3">
                <Mark state={s.state} />
                <span className={`flex-1 text-[15px] ${s.state === "now" ? "font-black" : "font-bold"}`}>{s.name}</span>
                {s.side && <span className="text-[13px] text-[#B9A9A2]">{s.side}</span>}
                {judging && <span className="text-[15px] font-bold text-geum-ink" aria-hidden="true">{Math.round(judged * ease)} / {judged}</span>}
              </span>
              {judging && (
                <span className="grid grid-cols-3 gap-1.5" data-testid="wait-counts">
                  {S3.map((c) => (
                    <span key={c.key} className={`flex flex-col rounded-md px-2 py-1.5 ${c.tone}`}>
                      <span className="text-[11px] font-bold">{c.label}</span>
                      <span className="text-lg font-black tabular-nums" data-testid={`wait-count-${c.key}`}>
                        {Math.round(result.status3_counts[c.key] * ease)}
                      </span>
                    </span>
                  ))}
                </span>
              )}
              {judging && result.unjudged_count > 0 && (                          // 제목의 N건과 k / n이 다른 까닭(검토 review/eval-r5 5198405 ①)
                <span className="text-[13px] text-[#CFC3BC]" data-testid="wait-unjudged">판정하지 않는 공고 {result.unjudged_count}건은 결과 맨 아래에 따로 보여요</span>
              )}
            </li>
          );
        })}
      </ol>

      <div className="mt-auto flex flex-col items-center gap-3">
        <svg aria-hidden="true" height="18" className="block w-full">
          <defs>
            <pattern id="ccj-wave-wait" width="48" height="18" patternUnits="userSpaceOnUse">
              <path d="M0 12 Q12 2 24 12 T48 12" fill="none" stroke="#C99A45" strokeWidth="1.2" opacity="0.55" />
            </pattern>
          </defs>
          <rect width="100%" height="18" fill="url(#ccj-wave-wait)" />
        </svg>
        <span className="text-[13px] text-[#CFC3BC]">처음 접속하면 1분 정도 걸릴 수 있어요</span>
      </div>
    </section>
  );
}

/** 단계 표시 — 끝남(금빛 체크), 지금(먹이 도는 벼루), 대기(점선 동그라미) */
function Mark({ state }: { state: State }) {
  if (state === "done") {
    return (
      <svg width="22" height="22" viewBox="0 0 16 16" role="img" aria-label="끝남" className="shrink-0">
        <circle cx="8" cy="8" r="7.3" fill="none" stroke="#C99A45" strokeWidth="1.2" />
        <path d="M4.5 8.2l2.3 2.3 4.7-4.9" stroke="#E6C27A" strokeWidth="1.7" fill="none" strokeLinecap="round" strokeLinejoin="round" className="ccj-draw" />
      </svg>
    );
  }
  if (state === "now") {
    return (
      <svg width="22" height="22" viewBox="0 0 30 30" role="img" aria-label="진행 중" className="shrink-0">
        <circle cx="15" cy="15" r="14" fill="#3A3940" stroke="#55545C" strokeWidth="1" />
        <circle cx="15" cy="15" r="10" fill="#1A191D" />
        <g className="ccj-orbit"><rect x="17" y="11" width="6" height="8" rx="1" fill="#0B0B0B" stroke="#C99A45" strokeWidth="1" /></g>
      </svg>
    );
  }
  return <span role="img" aria-label="대기" className="h-[22px] w-[22px] shrink-0 rounded-full border-[1.5px] border-dashed border-[#6B5A4A]" />;
}

/** 먹을 가는 벼루(시안) — 움직임 줄이기면 멈춘 그림 */
function Inkstone() {
  return (
    <svg width="220" height="132" viewBox="0 0 220 132" role="img" aria-label="먹을 가는 중" className="self-center">
      <ellipse cx="110" cy="121" rx="96" ry="7" fill="#000000" opacity="0.55" />
      <path d="M14 66 Q14 56 26 56 H194 Q206 56 206 66 V100 Q206 112 194 112 H26 Q14 112 14 100 Z" fill="#1B1A1E" />
      <rect x="14" y="44" width="192" height="44" rx="16" fill="#3A3940" stroke="#55545C" strokeWidth="1.2" />
      <ellipse cx="88" cy="66" rx="58" ry="14" fill="#2A292F" />
      <ellipse cx="88" cy="66" rx="40" ry="9" fill="#151418" opacity="0.85" />
      <ellipse cx="170" cy="66" rx="22" ry="11" fill="#070708" />
      <ellipse cx="170" cy="66" rx="20" ry="9.5" fill="none" stroke="#6A6A74" strokeWidth="1.2" className="ccj-ripple" />
      <ellipse cx="170" cy="66" rx="20" ry="9.5" fill="none" stroke="#6A6A74" strokeWidth="1.2" className="ccj-ripple" style={{ ["--d" as string]: ".9s" }} />
      <g className="ccj-grind">
        <rect x="78" y="4" width="20" height="62" rx="2" fill="#141414" stroke="#3A3A3A" strokeWidth="1" />
        <rect x="78" y="12" width="20" height="6" fill="#C99A45" />
        <rect x="82" y="24" width="12" height="26" rx="1" fill="none" stroke="#C99A45" strokeWidth="0.8" opacity="0.7" />
      </g>
    </svg>
  );
}
