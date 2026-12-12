"use client";
// 흥신소 결과 — 판정 API /find의 3상태(지원 가능·확인 필요·지원 어려움)를 탭으로 보여 준다(판정 로직 없음, B단계 2026-12-10 사용자 결정).
// 칸 안 순서는 서버 status3_keys 그대로. 처음 열 탭은 공고가 있는 첫 칸(12-11 결정). 판정하지 않는 사업은 칸에서 빼고 맨 아래 한 줄.
// 카드 액션은 최소로(12-06): 공식 공고 + (공고문을 올리면 판정되는 카드만) 다음 할 일 문구 자체를 재판소 글자 링크로(12-11 결정).
// v5 F3-3b(시안 v5-Result-mobile, 12-12 사용자 결정): 카드는 차례로 나타나고(ccj-in), 충족한 조건(서버 met)을 칩으로,
// '판결문 보기'는 재판소가 열 수 있는 공고(등록 공고 registered_id·분석 공고 sha256)에만. 추가 질문은 모든 탭 아래 한 줄 + '질문 답하기'.
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { FindCard, FindGroup, FindResult, Status3 } from "@/lib/api";
import { arrowPick, roving } from "@/lib/roving";

const PAGE = 8;   // 칸마다 처음 보이는 카드 수(나머지는 'N건 더 보기')

const TONE: Record<Status3, { ink: string; bar: string; box: string; say: string }> = {
  eligible: { ink: "text-ok", bar: "border-ok", box: "bg-ok-bg border-ok", say: "지원할 수 있어요" },
  check: { ink: "text-chk", bar: "border-chk", box: "bg-chk-bg border-chk", say: "확인이 필요해요" },
  unlikely: { ink: "text-no", bar: "border-no", box: "bg-no-bg border-no", say: "지원이 어려워요" },
};
const LAYER_TEXT: Record<FindGroup, string> = {
  eligible: "지원 가능", likely: "확인 필요", needs_info: "정보 필요", verify: "공고문 확인", unlikely: "어려움", unjudged: "—",
};

function Icon({ s, size = 18 }: { s: Status3; size?: number }) {
  if (s === "eligible") return (
    <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden="true" className="shrink-0">
      <circle cx="8" cy="8" r="8" fill="#1E7A46" />
      <path d="M4.5 8.2l2.3 2.3 4.7-4.9" stroke="#fff" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
  if (s === "check") return (
    <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden="true" className="shrink-0">
      <circle cx="8" cy="8" r="6.8" fill="none" stroke="#8A4600" strokeWidth="1.8" /><path d="M8 1.6a6.4 6.4 0 0 1 0 12.8z" fill="#8A4600" />
    </svg>
  );
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden="true" className="shrink-0">
      <circle cx="8" cy="8" r="6.8" fill="none" stroke="#4A5262" strokeWidth="1.8" /><path d="M5 8h6" stroke="#4A5262" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

function Schedule({ c }: { c: FindCard }) {
  const s = c.schedule;
  const hot = s.code === "open" && s.days !== null && s.days <= 2;
  const d = s.days === null ? "" : s.code === "open" ? (s.days === 0 ? " · 오늘 마감" : ` · 마감 D-${s.days}`) : s.code === "upcoming" ? ` · 시작 D-${s.days}` : "";
  return (
    <span className={`rounded-md px-2 py-0.5 text-[13px] font-bold ${hot ? "bg-jadan text-white" : "bg-[#F4E6DA] text-jadan"}`} data-testid="card-schedule">
      {s.text}{d}
    </span>
  );
}

const man = (v: number) => `${(v / 10000).toLocaleString("ko-KR", { maximumFractionDigits: 1 })}만`;
const range = (r?: [number, number]) => (r ? (r[0] === r[1] ? man(r[0]) : `${man(r[0])}~${man(r[1])}`) : null);

// 기관 · 지역(단지 주소) · 공급 세대 · 보증금 / 월세 — 한 줄(시안)
function Info({ c }: { c: FindCard }) {
  const i = c.info;
  const where = i?.address ? `${i.address}${i.more_addresses ? ` 외 ${i.more_addresses}곳` : ""}` : c.region;
  const money = [range(i?.deposit) ? `보증금 ${range(i?.deposit)}` : null, range(i?.rent) ? `월 ${range(i?.rent)}` : null].filter(Boolean).join(" / ");
  const parts = [c.issuer, where, i?.supply ? `${i.supply.toLocaleString("ko-KR")}세대` : null, money || null].filter(Boolean);
  if (!parts.length) return null;
  return <p className="text-sm leading-relaxed text-ink-soft" data-testid="card-info">{parts.join(" · ")}</p>;
}

// 남은 조건 칩의 '?' 표시(확인 필요 색) — 글자가 아니라 그림이라 칩 이름(읽는 글)에 섞이지 않는다
function Ask() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true" className="shrink-0">
      <circle cx="8" cy="8" r="8" fill="#8A4600" />
      <path d="M5.9 6.1a2.15 2.15 0 1 1 3 2c-.6.3-.9.7-.9 1.3v.3" stroke="#fff" strokeWidth="1.7" fill="none" strokeLinecap="round" />
      <circle cx="8" cy="12.1" r="1" fill="#fff" />
    </svg>
  );
}

// 칩 줄(12-12 사용자 승인, 운영 전달): 이미 맞는 조건 ✓(서버 met) · 남은 조건 ?(확인 필요 카드의 next_action.kind 'info' fields) — 확인할 것이 무엇인지 한눈에.
// 남은 조건이 모두 추가 질문 칸에 있으면 아래 문장은 이름을 되풀이하지 않고 짧게. 하나라도 없으면(질문 칸은 전체에서 최대 2개만 고름 —
// 답해도 이 카드는 다시 판정되지 않음, 검토 실측 13%) 서버 문장 그대로.
const ASK_SHORT = "추가 질문에 답하면 다시 판정해요";

function Status({ c, asked }: { c: FindCard; asked: Set<string> | null }) {
  const s = c.status3!;
  const n = c.next_action;
  const met = c.met ?? [];
  const left = n?.kind === "info" ? n.fields : [];
  return (
    <div className={`flex flex-col gap-2 rounded-[4px_10px_10px_4px] border-l-[3px] p-3 ${TONE[s].box}`} data-testid="card-status">
      <span className={`flex items-center gap-2 text-[17px] font-black ${TONE[s].ink}`}><Icon s={s} />{TONE[s].say}</span>
      {(met.length > 0 || left.length > 0) && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[13px]">
          {met.length > 0 && (
            <ul className="flex flex-wrap gap-x-3.5 gap-y-1 text-ink" aria-label="충족한 조건" data-testid="card-met">
              {met.map((m) => <li key={m} className="flex items-center gap-1.5"><Icon s="eligible" size={14} />{m}</li>)}
            </ul>
          )}
          {met.length > 0 && left.length > 0 && <span aria-hidden="true" className="font-bold text-ink-soft">·</span>}
          {left.length > 0 && (
            <ul className="flex flex-wrap gap-1.5" aria-label="남은 조건" data-testid="card-left">
              {left.map((f) => (
                <li key={f.field} className="flex items-center gap-1 rounded-full border border-dashed border-chk bg-white/70 py-px pl-1 pr-2 font-bold text-chk">
                  <Ask />{f.label}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {c.hint_text && (
        <span className="self-start rounded-full border border-[#D8C8B4] bg-white px-2.5 py-0.5 text-xs font-medium text-ink" data-testid="card-hint">
          {c.hint_text}
        </span>
      )}
      {n && (n.kind === "upload" ? (
        <Link href={`/court?from=${encodeURIComponent(c.title)}`} data-testid="card-upload" className="text-sm text-chk underline underline-offset-2 hover:text-ink">
          {n.text}
        </Link>
      ) : <span className="text-sm text-ink" data-testid="card-next">{left.length > 0 && asked && left.every((f) => asked.has(f.field)) ? ASK_SHORT : n.text}</span>)}
    </div>
  );
}

// 재판소가 이 공고를 열 수 있으면 그 주소(GET /target과 같은 열쇠) — 없으면 '판결문 보기'를 그리지 않는다
function courtHref(c: FindCard): string | null {
  if (c.registered_id) return `/court?notice_id=${encodeURIComponent(c.registered_id)}`;
  if (c.sha256) return `/court?sha256=${encodeURIComponent(c.sha256)}`;
  return null;
}

function Card({ c, i, asked }: { c: FindCard; i: number; asked: Set<string> | null }) {
  const court = courtHref(c);
  return (
    <li className="ccj-in flex flex-col gap-3 rounded-[4px_4px_14px_14px] border border-t-[5px] border-[#E6DCCD] border-t-jadan bg-gradient-to-b from-white to-[#FBF8F2] px-4 pb-4 pt-[18px] shadow-[0_8px_24px_rgba(74,26,16,0.10)]"
      style={{ "--d": `${Math.min(i, 7) * 0.06}s` } as React.CSSProperties}
      data-testid="find-card" data-key={c.key} data-result={c.result} data-basis={c.basis} data-status3={c.status3 ?? ""}>
      <div className="flex flex-wrap gap-1.5">
        <Schedule c={c} />
        {(c.program ?? c.kind) && <span className="rounded-md bg-[#EFE8DD] px-2 py-0.5 text-[13px] text-[#4A4240]">{c.program ?? c.kind}</span>}
      </div>
      <h3 className="text-lg font-bold leading-snug break-keep text-ink">{c.title}</h3>
      <Info c={c} />
      <Status c={c} asked={asked} />
      {(court || c.url) && (
        <div className="flex gap-2">
          {court && (
            <Link href={court} data-testid="card-court"
              className="ccj-press flex min-h-[46px] flex-1 items-center justify-center rounded-[10px] bg-meok text-[15px] font-bold text-white hover:text-white">
              판결문 보기
            </Link>
          )}
          {c.url && (
            <a href={c.url} target="_blank" rel="noreferrer"
              className="flex min-h-[46px] flex-1 items-center justify-center rounded-[10px] border border-[#D8C8B4] bg-white text-[15px] text-jadan">
              공식 공고 ↗
            </a>
          )}
        </div>
      )}
      <details className="text-sm text-ink-soft">
        <summary className="cursor-pointer py-1">판정 근거 보기</summary>
        <p className="mt-1" data-testid="card-basis">{c.basis_note}</p>
        {c.layers.length > 0 && (
          <ul className="mt-1 space-y-0.5 text-xs">
            {c.layers.map((l) => (
              <li key={l.layer}>
                <span className="font-medium">{l.layer}</span> — {LAYER_TEXT[l.result]}
                {l.reasons?.length ? <span className="text-ink-soft"> ({l.reasons.join(" / ")})</span> : null}
              </li>
            ))}
          </ul>
        )}
        {c.related.length > 0 && <p className="mt-1 text-xs">같은 공고: {c.related.map((r) => r.title).join(" · ")}</p>}
      </details>
    </li>
  );
}

// questions(추가 질문 칸)는 모든 탭 아래 한 줄 안내의 '질문 답하기'로 연다(12-12 결정) — 보류된 공고에 대해서만, 최대 2개(서버 MAX_QUESTIONS)
// asked: 질문 칸이 실제로 묻는 항목(서버 이름) — 카드 아래 짧은 문장을 고르는 데만 쓴다
export default function FindList({ result, questions, asked = null }: { result: FindResult; questions?: React.ReactNode; asked?: Set<string> | null }) {
  const order = result.status3_order;
  const counts = result.status3_counts;
  const [picked, setPicked] = useState<Status3 | null>(null);
  const [more, setMore] = useState(false);
  const [asking, setAsking] = useState(false);
  const askRef = useRef<HTMLDivElement>(null);
  // 고른 탭이 비면(다시 판정해 0건) 공고가 있는 첫 칸으로
  const tab = picked && counts[picked] ? picked : order.find((s) => counts[s] > 0) ?? null;
  const byKey = new Map(result.items.map((c) => [c.key, c]));
  const cards = tab ? result.status3_keys[tab].map((k) => byKey.get(k)).filter((c): c is FindCard => Boolean(c)) : [];
  const shown = more ? cards : cards.slice(0, PAGE);
  const unjudged = result.items.filter((c) => c.status3 === null);
  const when = result.collected_at ? new Date(result.collected_at).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }) : null;

  useEffect(() => {
    if (asking) askRef.current?.focus();                    // 연 질문 칸으로(화면이 그쪽으로 간다)
  }, [asking]);

  return (
    <div className="space-y-3.5" data-testid="find-list">
      {result.notice && <p role="status" className="rounded-lg bg-chk-bg p-3 text-sm text-chk" data-testid="find-notice">{result.notice}</p>}
      <div role="tablist" aria-label="판정 결과" className="grid grid-cols-3 gap-1 rounded-xl bg-[#ECE4D8] p-1" data-testid="find-counts" onKeyDown={arrowPick}>
        {order.map((s) => {
          const on = s === tab;
          return (
            <button key={s} type="button" role="tab" aria-selected={on} tabIndex={roving(on)} data-testid={`tab-${s}`} disabled={!counts[s]}
              onClick={() => { setPicked(s); setMore(false); }}
              className={`ccj-press flex min-h-[58px] flex-col items-center justify-center gap-0.5 rounded-[9px] border-b-[3px] px-1 py-1.5 sm:min-h-[68px]
                ${on ? `bg-white shadow-[0_1px_3px_rgba(42,18,19,0.14)] ${TONE[s].bar}` : "border-transparent"} disabled:opacity-50`}>
              <span className={`text-[13px] font-bold sm:text-sm ${TONE[s].ink}`}>{result.status3_labels[s]}</span>
              <span className={`text-[19px] leading-tight sm:text-2xl ${on ? "font-black text-ink" : "font-bold text-[#4A4240]"}`}>
                <span data-testid={`count-${s}`}>{counts[s]}</span><span className="sr-only">건</span>
              </span>
            </button>
          );
        })}
      </div>

      {tab && (
        <section role="tabpanel" aria-label={result.status3_labels[tab]} data-testid={`panel-${tab}`}>
          <ul key={tab} className="space-y-3.5">{shown.map((c, i) => <Card key={c.key} c={c} i={i} asked={asked} />)}</ul>
          {cards.length > shown.length && (
            <button type="button" onClick={() => setMore(true)} data-testid="find-more"
              className="ccj-press mt-3.5 min-h-[44px] w-full rounded-[10px] border border-[#D8C8B4] bg-white text-sm text-jadan">
              {cards.length - shown.length}건 더 보기
            </button>
          )}
        </section>
      )}

      {questions && (asking ? (
        <div ref={askRef} tabIndex={-1} className="scroll-mt-4 outline-none">{questions}</div>
      ) : (
        <section aria-label="추가 질문 안내" data-testid="find-ask"
          className="ccj-in flex flex-wrap items-center gap-2.5 rounded-xl border border-[#EAD3B5] bg-[#FBF1E4] py-2.5 pl-3.5 pr-2.5 text-ink">
          <div className="flex min-w-0 flex-[1_1_12rem] flex-col gap-0.5">{/* 좁은 화면(320px)은 단추를 다음 줄 오른쪽으로 */}
            <p className="text-[15px] font-bold leading-snug">
              추가 질문 {result.questions.length}개에 답하면 &lsquo;{result.status3_labels.check}&rsquo; {counts.check}건을 다시 판정해요
            </p>
            <p className="text-[13px] leading-relaxed text-[#5E5552]">{result.questions.map((q) => q.label).join(", ")}</p>
          </div>
          <button type="button" onClick={() => setAsking(true)} data-testid="find-ask-open"
            className="ccj-press ccj-btn-gold ml-auto min-h-[44px] flex-none rounded-lg px-3.5 text-[15px] font-black">
            질문 답하기
          </button>
        </section>
      ))}

      {!tab && unjudged.length > 0 && (
        <p className="rounded-lg bg-no-bg p-4 text-sm text-ink" data-testid="find-all-unjudged">
          지금 모집 중인 공고는 모두 자동 판정 대상이 아닙니다. 아래에서 공고를 보고 공식 공고로 자격을 확인하세요.
        </p>
      )}
      {result.items.length === 0 && (
        <p className="rounded-lg bg-no-bg p-4 text-sm text-ink" data-testid="find-empty">
          이 조건·지역으로 지금 모집 중인 공고가 없습니다. &lsquo;수정&rsquo;에서 지역을 &lsquo;전국&rsquo;으로 넓혀 보세요.
        </p>
      )}

      <div className="space-y-1 pt-0.5 text-[13px] leading-relaxed text-ink-soft">
        {unjudged.length > 0 && (
          <details data-testid="group-unjudged">
            <summary className="cursor-pointer py-1">
              판정하지 않은 공고 <span data-testid="count-unjudged">{unjudged.length}</span>건 <span className="text-jadan underline underline-offset-2">보기</span>
            </summary>
            <ul className="mt-2 space-y-1.5">
              {unjudged.map((c) => (
                <li key={c.key} data-testid="find-card" data-key={c.key} data-result={c.result} data-basis={c.basis} data-status3="">
                  <span className="font-medium text-ink">{c.title}</span>
                  <span className="text-xs"> — {c.basis_note}</span>
                  {c.url && <> <a href={c.url} target="_blank" rel="noreferrer">공식 공고 ↗</a></>}
                </li>
              ))}
            </ul>
          </details>
        )}
        <p>
          {when ? `공고 목록 기준 ${when}(3시간마다 갱신) · ` : ""}최종 자격은 공고 기관이 정해요.
        </p>
      </div>
    </div>
  );
}
