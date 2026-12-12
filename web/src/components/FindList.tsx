"use client";
// 흥신소 결과 — 판정 API /find의 3상태(지원 가능·확인 필요·지원 어려움)를 탭으로 보여 준다(판정 로직 없음, B단계 2026-12-10 사용자 결정).
// 칸 안 순서는 서버 status3_keys 그대로. 처음 열 탭은 공고가 있는 첫 칸(12-11 결정). 판정하지 않는 사업은 칸에서 빼고 맨 아래 한 줄.
// 카드 액션은 최소로(12-06): 공식 공고 + (공고문을 올리면 판정되는 카드만) 다음 할 일 문구 자체를 재판소 글자 링크로(12-11 결정).
import Link from "next/link";
import { useState } from "react";
import type { FindCard, FindGroup, FindResult, Status3 } from "@/lib/api";

const PAGE = 8;   // 칸마다 처음 보이는 카드 수(나머지는 'N건 더 보기')

const TAB: Record<Status3, { on: string; ink: string; caption: string }> = {
  eligible: { on: "border-blue-700 bg-blue-50", ink: "text-blue-700", caption: "이 공고문으로 확정한 판정" },
  check: { on: "border-amber-700 bg-amber-50", ink: "text-amber-800", caption: "정보를 더 주시거나 공고문 확인이 필요한 공고" },
  unlikely: { on: "border-slate-600 bg-slate-50", ink: "text-slate-600", caption: "입력한 조건으로는 자격 밖" },
};
const LAYER_TEXT: Record<FindGroup, string> = {
  eligible: "지원 가능", likely: "확인 필요", needs_info: "정보 필요", verify: "공고문 확인", unlikely: "어려움", unjudged: "—",
};

function Icon({ s }: { s: Status3 }) {
  if (s === "eligible") return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true" className="shrink-0">
      <circle cx="9" cy="9" r="8" fill="#1d4ed8" /><path d="M5 9.2l2.6 2.6L13 6.4" stroke="#fff" strokeWidth="2" fill="none" strokeLinecap="round" />
    </svg>
  );
  if (s === "check") return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true" className="shrink-0">
      <circle cx="9" cy="9" r="7.5" fill="none" stroke="#b45309" strokeWidth="2" /><path d="M9 2a7 7 0 0 1 0 14z" fill="#b45309" />
    </svg>
  );
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true" className="shrink-0">
      <circle cx="9" cy="9" r="7.5" fill="none" stroke="#475569" strokeWidth="2" /><path d="M5.5 9h7" stroke="#475569" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

function Schedule({ c }: { c: FindCard }) {
  const s = c.schedule;
  const hot = s.code === "open" && s.days !== null && s.days <= 2;
  const d = s.days === null ? "" : s.code === "open" ? (s.days === 0 ? " · 오늘 마감" : ` · 마감 D-${s.days}`) : s.code === "upcoming" ? ` · 시작 D-${s.days}` : "";
  const color = hot ? "bg-orange-100 text-orange-800" : s.code === "upcoming" ? "bg-violet-100 text-violet-800" : "bg-slate-100 text-slate-700";
  return <span className={`rounded px-2 py-0.5 text-xs font-semibold ${color}`} data-testid="card-schedule">{s.text}{d}</span>;
}

const man = (v: number) => `${(v / 10000).toLocaleString("ko-KR", { maximumFractionDigits: 1 })}만`;
const range = (r?: [number, number]) => (r ? (r[0] === r[1] ? `${man(r[0])} 원` : `${man(r[0])}~${man(r[1])} 원`) : null);

function Info({ c }: { c: FindCard }) {
  const i = c.info;
  if (!i) return null;
  const parts = [
    i.address ? `${i.address}${i.more_addresses ? ` 외 ${i.more_addresses}곳` : ""}` : null,
    range(i.deposit) ? `보증금 ${range(i.deposit)}` : null,
    range(i.rent) ? `월 ${range(i.rent)}` : null,
    i.supply ? `공급 ${i.supply.toLocaleString("ko-KR")}세대` : null,
  ].filter(Boolean);
  if (!parts.length) return null;
  return <p className="text-sm text-slate-600" data-testid="card-info">{parts.join(" · ")}</p>;
}

function Status({ c, labels }: { c: FindCard; labels: Record<Status3, string> }) {
  const s = c.status3!;
  const n = c.next_action;
  const upload = n?.kind === "upload";
  return (
    <div className={`flex flex-col gap-1.5 rounded-md px-3 py-2.5 ${s === "eligible" ? "bg-blue-50" : s === "check" ? "bg-amber-50" : "bg-slate-50"}`}
      data-testid="card-status">
      <span className={`flex flex-wrap items-center gap-x-2 gap-y-1 text-[15px] font-bold ${TAB[s].ink}`}>
        <Icon s={s} />{labels[s]}
        {s === "eligible" && <span className="text-xs font-normal text-slate-600">이 공고문 기준</span>}
      </span>
      {c.hint_text && (
        <span className="self-start rounded-full border border-blue-200 bg-white px-2.5 py-0.5 text-xs font-medium text-blue-900" data-testid="card-hint">
          {c.hint_text}
        </span>
      )}
      {n && (upload ? (
        <Link href={`/court?from=${encodeURIComponent(c.title)}`} data-testid="card-upload" className="text-sm text-amber-900 underline underline-offset-2 hover:text-amber-950">
          {n.text}
        </Link>
      ) : <span className="text-sm text-amber-900" data-testid="card-next">{n.text}</span>)}
    </div>
  );
}

function Card({ c, labels }: { c: FindCard; labels: Record<Status3, string> }) {
  return (
    <li className="flex flex-col gap-2 rounded-lg border border-slate-200 bg-white p-4" data-testid="find-card"
      data-key={c.key} data-result={c.result} data-basis={c.basis} data-status3={c.status3 ?? ""}>
      <div className="flex flex-wrap items-center gap-1.5">
        <Schedule c={c} />
        <span className="text-xs text-slate-500">{[c.issuer, c.program ?? c.kind, c.region].filter(Boolean).join(" · ")}</span>
      </div>
      <h3 className="text-base font-bold leading-snug break-keep">{c.title}</h3>
      <Info c={c} />
      {c.status3 && <Status c={c} labels={labels} />}
      <details className="text-sm text-slate-600">
        <summary className="cursor-pointer py-1">판정 근거 보기</summary>
        <p className="mt-1" data-testid="card-basis">{c.basis_note}</p>
        {c.layers.length > 0 && (
          <ul className="mt-1 space-y-0.5 text-xs">
            {c.layers.map((l) => (
              <li key={l.layer}>
                <span className="font-medium">{l.layer}</span> — {LAYER_TEXT[l.result]}
                {l.reasons?.length ? <span className="text-slate-500"> ({l.reasons.join(" / ")})</span> : null}
              </li>
            ))}
          </ul>
        )}
      </details>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
        {c.url && <a href={c.url} target="_blank" rel="noreferrer" className="py-1 text-blue-700 hover:text-blue-900">공식 공고 보기 ↗</a>}
        {c.related.length > 0 && <span className="text-xs text-slate-500">같은 공고: {c.related.map((r) => r.title).join(" · ")}</span>}
      </div>
    </li>
  );
}

// questions(추가 질문 칸)는 '확인 필요' 탭에서 카드 목록 위에 — 보류된 공고에 대해서만, 최대 2개(서버 MAX_QUESTIONS)
export default function FindList({ result, questions }: { result: FindResult; questions?: React.ReactNode }) {
  const order = result.status3_order;
  const counts = result.status3_counts;
  const [picked, setPicked] = useState<Status3 | null>(null);
  const [more, setMore] = useState(false);
  // 고른 탭이 비면(다시 판정해 0건) 공고가 있는 첫 칸으로
  const tab = picked && counts[picked] ? picked : order.find((s) => counts[s] > 0) ?? null;
  const byKey = new Map(result.items.map((c) => [c.key, c]));
  const cards = tab ? result.status3_keys[tab].map((k) => byKey.get(k)).filter((c): c is FindCard => Boolean(c)) : [];
  const shown = more ? cards : cards.slice(0, PAGE);
  const unjudged = result.items.filter((c) => c.status3 === null);
  const when = result.collected_at ? new Date(result.collected_at).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }) : null;

  return (
    <div className="space-y-4" data-testid="find-list">
      {result.notice && <p role="status" className="rounded-md bg-amber-50 p-3 text-sm text-amber-900" data-testid="find-notice">{result.notice}</p>}
      <div role="tablist" aria-label="판정 결과" className="grid grid-cols-3 gap-1.5 rounded-xl bg-slate-200 p-1 sm:gap-3 sm:bg-transparent sm:p-0" data-testid="find-counts">
        {order.map((s) => {
          const on = s === tab;
          return (
            <button key={s} type="button" role="tab" aria-selected={on} data-testid={`tab-${s}`} disabled={!counts[s]}
              onClick={() => { setPicked(s); setMore(false); }}
              className={`flex min-h-[60px] flex-col items-center justify-center gap-0.5 rounded-lg border-2 px-1 py-2 text-center sm:items-start sm:px-4 sm:py-3 sm:text-left
                ${on ? `${TAB[s].on} bg-white shadow-sm` : "border-transparent sm:border-slate-200 sm:bg-white"} disabled:opacity-60`}>
              <span className={`flex items-center gap-1.5 text-[13px] font-bold sm:text-base ${TAB[s].ink}`}>
                <span className="hidden sm:inline"><Icon s={s} /></span>{result.status3_labels[s]}
              </span>
              <span className="text-xl font-bold leading-tight text-slate-900 sm:text-3xl">
                <span data-testid={`count-${s}`}>{counts[s]}</span><span className="hidden text-base font-medium text-slate-500 sm:inline"> 건</span>
              </span>
              <span className="hidden text-xs text-slate-500 sm:block">{TAB[s].caption}</span>
            </button>
          );
        })}
      </div>

      {tab === "check" && questions}

      {tab && (
        <section role="tabpanel" aria-label={result.status3_labels[tab]} data-testid={`panel-${tab}`}>
          <ul className="space-y-3">{shown.map((c) => <Card key={c.key} c={c} labels={result.status3_labels} />)}</ul>
          {cards.length > shown.length && (
            <button type="button" onClick={() => setMore(true)} data-testid="find-more"
              className="mt-3 min-h-[44px] w-full rounded-md border border-slate-300 bg-white text-sm hover:bg-slate-50">
              {cards.length - shown.length}건 더 보기
            </button>
          )}
        </section>
      )}

      {!tab && unjudged.length > 0 && (
        <p className="rounded-lg bg-slate-100 p-4 text-sm text-slate-700" data-testid="find-all-unjudged">
          지금 모집 중인 공고는 모두 자동 판정 대상이 아닙니다. 아래에서 공고를 보고 공식 공고로 자격을 확인하세요.
        </p>
      )}
      {result.items.length === 0 && (
        <p className="rounded-lg bg-slate-100 p-4 text-sm text-slate-700" data-testid="find-empty">
          이 조건·지역으로 지금 모집 중인 공고가 없습니다. 지역을 &lsquo;전국&rsquo;으로 넓혀 보세요.
        </p>
      )}

      {unjudged.length > 0 && (
        <details className="text-sm text-slate-600" data-testid="group-unjudged">
          <summary className="cursor-pointer py-1">판정 대상이 아닌 공고 <span data-testid="count-unjudged">{unjudged.length}</span>건 보기</summary>
          <ul className="mt-2 space-y-1.5">
            {unjudged.map((c) => (
              <li key={c.key} data-testid="find-card" data-key={c.key} data-result={c.result} data-basis={c.basis} data-status3="">
                <span className="font-medium text-slate-800">{c.title}</span>
                <span className="text-xs text-slate-500"> — {c.basis_note}</span>
                {c.url && <> <a href={c.url} target="_blank" rel="noreferrer" className="text-blue-700">공식 공고 ↗</a></>}
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="text-xs text-slate-500">
        {when ? `공고 목록 기준 ${when}(3시간마다 갱신) · ` : ""}최종 자격은 공고 기관의 서류 심사로 확정됩니다.
      </p>
    </div>
  );
}
