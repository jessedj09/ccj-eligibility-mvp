"use client";
// 첫 화면 '지금 모집 중'(v5 B3, GET /live/summary).
// - 첫 화면은 이 응답을 기다리지 않는다. 화면을 먼저 그리고, 이 구역만 브라우저에서 늦게 채운다(잠든 서버 대비, 운영 요청 12-12).
// - 응답이 없거나 오류이거나 0건이면 구역을 통째로 숨긴다.
// - live_ok가 false(수집 목록을 새로 받지 못함)면 카드는 보이고 짧은 안내만 붙인다.
// - 카드: 등록 공고는 /court?notice_id, 분석된 공고는 /court?sha256(재판소가 GET /target으로 연다), 둘 다 없으면 공식 공고를 새 탭으로.
// - 붓글씨는 로고·첫 화면 제목 한 줄·흥신소/재판소 이름·도장, 그리고 v8 시안대로 이 구역의 건수(금박)에만 쓴다.
import Link from "next/link";
import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { liveSummary, type LiveCard, type LiveSummary } from "@/lib/api";

/** 'YYYY-MM-DDTHH…' → 'M.D H시 기준' — 서버가 준 시각 그대로(브라우저 시간대로 바꾸지 않는다) */
function basisText(at: string): string {
  const m = at.match(/^\d{4}-(\d{2})-(\d{2})T(\d{2})/);
  return m ? `${Number(m[1])}.${Number(m[2])} ${Number(m[3])}시 기준` : "";
}

function hrefOf(c: LiveCard): { href: string; external: boolean } | null {
  if (c.notice_id) return { href: `/court?notice_id=${encodeURIComponent(c.notice_id)}`, external: false };
  if (c.sha) return { href: `/court?sha256=${encodeURIComponent(c.sha)}`, external: false };
  if (c.url && /^https?:\/\//i.test(c.url)) return { href: c.url, external: true };   // 공식 공고 주소만(javascript: 등은 링크로 만들지 않는다)
  return null;
}

function Meander({ id }: { id?: string }) {
  return (
    <svg aria-hidden="true" width="100%" height="20" className="block bg-meok">
      {id && (
        <defs>
          <pattern id={id} width="20" height="20" patternUnits="userSpaceOnUse">
            <path d="M2 18 V2 H18 V15 H5 V5 H15 V12 H8 V8 H12" fill="none" stroke="#C99A45" strokeWidth="1.3" />
          </pattern>
        </defs>
      )}
      <rect width="100%" height="20" fill="url(#ccj-meander)" />
    </svg>
  );
}

function Card({ c, style }: { c: LiveCard; style: CSSProperties }) {
  const to = hrefOf(c);
  const meta = [c.org, c.region, c.type].filter(Boolean).join(" · ");
  const body: ReactNode = (
    <>
      <span className="flex items-center justify-between gap-2">
        <span className="text-[13px] text-ink-soft">{meta}</span>
        <span className={`flex-none rounded-[3px] px-2 py-0.5 text-[13px] font-bold ${c.urgent ? "bg-inju text-white" : "bg-[#E8E0D4] text-[#4A4240]"}`}
          data-testid="live-badge">{c.badge}</span>
      </span>
      <span className="text-base font-bold leading-snug">{c.title}</span>
      {to?.external && <span className="sr-only">(공식 공고, 새 창)</span>}
    </>
  );
  const box = "flex min-h-[104px] flex-col gap-2.5 rounded border-l-4 border-geumsa bg-hwaseonji px-[18px] py-4 text-ink";
  return (
    <li className="ccj-in" style={style}>
      {!to ? (
        <div className={box} data-testid="live-card">{body}</div>
      ) : to.external ? (
        <a href={to.href} target="_blank" rel="noreferrer" className={`ccj-door ${box} h-full`} data-testid="live-card">{body}</a>
      ) : (
        <Link href={to.href} className={`ccj-door ${box} h-full`} data-testid="live-card">{body}</Link>
      )}
    </li>
  );
}

export default function LiveNow() {
  const [data, setData] = useState<LiveSummary | null>(null);
  useEffect(() => {
    let alive = true;
    liveSummary().then((d) => { if (alive) setData(d); }).catch(() => { /* 구역을 숨긴다 */ });
    return () => { alive = false; };
  }, []);
  if (!data || data.count <= 0 || data.cards.length === 0) return null;
  return (
    <section aria-labelledby="live-title" data-testid="live-now" className="text-white"
      style={{ background: "radial-gradient(ellipse 50% 80% at 15% 30%, rgba(142,27,23,0.45) 0%, rgba(30,14,15,0) 70%), #1E0E0F" }}>
      <Meander id="ccj-meander" />
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-14 gap-y-8 px-4 py-12 sm:px-8 sm:py-14">
        <div className="ccj-in flex flex-[1_1_300px] flex-col gap-4">
          <h2 id="live-title" className="flex flex-col gap-1">
            <span className="text-2xl font-black tracking-[-0.02em] text-[#F3DFC8]">지금 모집 중</span>
            <span className="ccj-gold font-brush text-[80px] leading-[0.95] sm:text-[96px]" data-testid="live-count">{data.count}건</span>
          </h2>
          <Link href="/find"
            className="ccj-press ccj-btn-gold flex min-h-[52px] items-center gap-1.5 self-start rounded-[10px] px-[22px] text-base font-black">
            내 조건으로 판정받기 <span className="ccj-arrow" aria-hidden="true">→</span>
          </Link>
          <p className="text-[13px] text-[#E0C2AA]" data-testid="live-basis">
            {basisText(data.at)}
            {!data.live_ok && " · 모집 공고 목록을 새로 받지 못해 일부만 보여요"}
          </p>
        </div>
        <ul className="grid flex-[999_1_600px] gap-3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(280px, 100%), 1fr))" }}>
          {data.cards.map((c, i) => (
            <Card key={`${c.notice_id ?? c.sha ?? c.url ?? ""}-${i}`} c={c} style={{ "--d": `${0.1 * i}s` } as CSSProperties} />
          ))}
        </ul>
      </div>
      <Meander />
    </section>
  );
}
