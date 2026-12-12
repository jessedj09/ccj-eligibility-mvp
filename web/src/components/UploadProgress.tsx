"use client";
// 공고문 분석 중 표시(2026-11-05 사용자 결정) — 처음 올리는 큰 공고는 서버가 PDF 글자를 읽는 데 1~2분 걸린다(속도는 그대로, 기다림을 보이게).
// 서버는 진행률을 알려 주지 않으므로 막대는 파일 크기로 어림한 '예상' 진행이다 — 끝나기 전에는 95%에서 멈추고, 결과가 오면 사라진다.
// v8: 어두운 판 + 명장면(PC). 시안의 쪽별 읽기 화면·찾은 조건 목록은 서버가 그 진행을 알려 주지 않아 그리지 않는다(꾸며 낸 진행을 보이지 않음).
import { useEffect, useState } from "react";
import Scene from "./Scene";

const STAGES: [number, string][] = [
  [0, "파일을 보내는 중"],
  [0.08, "공고문 글자를 읽는 중"],
  [0.55, "어떤 공고인지 알아보는 중"],
  [0.75, "신청 자격 조건을 원문과 대조하는 중"],
];

/** 예상 소요(초) — 파일 크기로 어림(처음 올리는 공고 기준, 같은 공고를 다시 올리면 바로 끝난다) */
export function estimateSeconds(bytes: number): number {
  const mb = bytes / 1024 / 1024;
  return Math.min(150, Math.max(15, 10 + mb * 30));
}

export default function UploadProgress({ bytes }: { bytes: number }) {
  const [s, setS] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setS((x) => x + 1), 1000);
    return () => clearInterval(t);
  }, []);
  const est = estimateSeconds(bytes);
  const frac = Math.min(0.95, 1 - Math.exp((-2 * s) / est));     // 예상 시간에 약 86%, 끝나기 전에는 95%를 넘지 않음
  const stage = [...STAGES].reverse().find(([at]) => frac >= at)?.[1] ?? STAGES[0][1];
  const pct = Math.round(frac * 100);
  return (
    <div className="flex items-center gap-6 rounded-2xl border border-yugi px-5 py-5 text-white sm:px-6"
      style={{ background: "radial-gradient(ellipse 60% 90% at 85% 30%, rgba(150,30,24,0.5) 0%, rgba(23,12,13,0) 70%), #170C0D" }}
      data-testid="busy">
      {/* 명장면(v8 HANDOFF 5절 — 재판소 분석 PC: 제목 왼쪽 216px, 자막 60). 휴대폰은 좁아 빼고 글과 막대만 */}
      {/* 알림 영역은 단계 글 하나뿐(경과 초·명장면은 읽지 않음 — 매초 읽히지 않게, 검토 권고) */}
      <Scene text="- 낱낱이 읽거라! -" size={60} decorative className="hidden w-[216px] flex-none sm:block" />
      <div className="flex min-w-0 flex-1 flex-col gap-2.5">
        <span className="ccj-gold font-brush text-[22px] leading-none">재판소</span>
        <p className="text-xl font-black leading-snug tracking-tight sm:text-2xl">공고문을 읽고 분석하는 중입니다</p>
        <p className="flex items-baseline gap-2 text-sm text-[#E0C2AA]">
          <span role="status" aria-live="polite" data-testid="upload-stage"><span className="sr-only">공고문 분석 중 — </span>{stage}</span>
          <span className="ml-auto tabular-nums text-geum-ink">{s}초</span>
        </p>
        <div className="h-[5px] w-full overflow-hidden rounded-[3px] bg-[#4A2A26]" role="progressbar" aria-label="분석 진행(예상)"
          aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} data-testid="upload-progress">
          <div className="h-full rounded-[3px] transition-[width] duration-1000 ease-linear motion-reduce:transition-none"
            style={{ width: `${pct}%`, background: "linear-gradient(90deg, #C99A45 0%, #E6C27A 100%)" }} />
        </div>
        <p className="text-[13px] leading-relaxed text-[#CFC3BC]">
          처음 올리는 큰 공고는 1~2분 걸릴 수 있어요(예상 약 {Math.round(est)}초). 같은 공고를 다시 올리면 바로 나와요. 이 화면을 닫지 말고 기다려 주세요.
        </p>
      </div>
    </div>
  );
}
