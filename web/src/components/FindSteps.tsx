"use client";
// 흥신소 첫 입력 4단계(v5 F3-1, 시안 v5-Input-mobile, 2026-12-12 사용자 결정) — 한 화면 한 질문.
// ① 생년월일 ② 혼인 상태 ③ 한 달 소득(대략 고르기 / 정확히 입력 / 잘 모르겠어요) ④ 사는 곳·집 소유 — 그 아래 '어떤 공고를 볼까요?'(지역·임대/분양, 12-12 B안).
// 값은 흥신소 화면이 들고 있는 전체 양식 값(Values) 그대로 고친다 — 추가 질문·보관·저장 조건과 같은 이름.
import { useEffect, useRef, useState, type ReactNode } from "react";
import DateText from "@/components/DateText";
import { UNKNOWN, type Values } from "@/components/ProfileForm";
import type { Form } from "@/lib/api";
import { areaText, INCOME_EXACT, INCOME_RANGES, type Area, type Income } from "@/lib/findSteps";
import { arrowPick, roving } from "@/lib/roving";

export const STEPS = 4;

const MARITAL: Record<string, string> = { "미혼": "미혼", "혼인중": "결혼했어요(혼인신고)", "예비신혼": "결혼할 예정이에요(예비신혼)", "한부모": "한부모" };
const HOME: Record<string, string> = { "무주택": "세대 전원 집이 없어요", "주택보유": "집이 있어요" };

const input = "w-full rounded-[10px] border border-[#D9CDBE] bg-white px-4 py-3 text-base text-ink focus:border-jadan focus:outline-none focus:ring-1 focus:ring-jadan";
const today = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" });
const digits = (s: string) => s.replace(/\D/g, "");
const money = (s: string) => (digits(s) ? Number(digits(s)).toLocaleString("ko-KR") : "");

function Check() {
  return (
    <svg width="24" height="24" viewBox="0 0 16 16" aria-hidden="true" className="ccj-pop shrink-0">
      <circle cx="8" cy="8" r="8" fill="#6E2A1A" />
      <path d="M4.5 8.2l2.3 2.3 4.7-4.9" stroke="#FFFFFF" strokeWidth="1.7" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** 크게 누르는 선택지(시안 54px) — 고르면 자단 테두리와 체크 */
function Opt({ on, onPick, children, side, tab }: { on: boolean; onPick: () => void; children: ReactNode; side?: ReactNode; tab: number }) {
  return (
    <button type="button" role="radio" aria-checked={on} onClick={onPick} tabIndex={tab}
      className={`ccj-press flex min-h-[54px] w-full items-center justify-between gap-2 rounded-[10px] px-4 text-left text-base text-ink ${
        on ? "border-2 border-jadan bg-[#FBF3E8] font-bold" : "border border-[#E0D6C8] bg-white font-medium hover:border-jadan/60"}`}>
      <span>{children}</span>
      {on ? <Check /> : side}
    </button>
  );
}

/** '잘 모르겠어요' — 점선, 고르면 결과에서 '확인 필요'로 */
function Unknown({ on, onPick, tab }: { on: boolean; onPick: () => void; tab: number }) {
  return (
    <button type="button" role="radio" aria-checked={on} onClick={onPick} tabIndex={tab}
      className={`ccj-press flex min-h-[54px] w-full items-center justify-between gap-2 rounded-[10px] px-4 text-left text-[15px] ${
        on ? "border-2 border-jadan bg-[#FBF3E8] font-bold text-ink" : "border border-dashed border-[#CDBFAE] bg-transparent font-medium text-[#4A4240]"}`}>
      <span>잘 모르겠어요</span>
      {on ? <Check /> : <span className="text-xs font-normal text-chk">&lsquo;확인 필요&rsquo;로 표시돼요</span>}
    </button>
  );
}

/** 가로로 나란한 고르기(시안 B안 — 지역·임대/분양) */
function Seg<T extends string>({ label, testid, options, value, onPick }: {
  label: string; testid: string; options: { v: T; text: string }[]; value: T; onPick: (v: T) => void;
}) {
  const none = !options.some((o) => o.v === value);
  return (
    <div role="radiogroup" aria-label={label} data-testid={testid} onKeyDown={arrowPick}
      className="grid gap-1 rounded-[10px] bg-[#ECE4D8] p-1" style={{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}>
      {options.map((o, i) => (
        <button key={o.v} type="button" role="radio" aria-checked={value === o.v} onClick={() => onPick(o.v)} tabIndex={roving(value === o.v, none && i === 0)}
          className={`ccj-press min-h-[44px] rounded-lg px-1 text-sm ${value === o.v ? "bg-white font-bold text-ink shadow-[0_1px_3px_rgba(42,18,19,0.14)]" : "font-medium text-ink-soft"}`}>
          {o.text}
        </button>
      ))}
    </div>
  );
}

export type Scope = { area: Area; onArea: (a: Area) => void; kind: string; kinds: string[]; onKind: (k: string) => void; sido: string | null };

export default function FindSteps({ form, values, onChange, income, onIncome, scope, step, onStep, onDone, onCancel, busy, error, note }: {
  form: Form;
  values: Values;
  onChange: (v: Values) => void;
  income: Income;
  onIncome: (i: Income) => void;
  scope: Scope;                     // 4번째 질문 아래 '어떤 공고를 볼까요?'(지역·임대/분양)
  step: number;
  onStep: (n: number) => void;
  onDone: () => void;
  onCancel?: () => void;            // 결과가 있을 때(조건 수정) 첫 단계에서 뒤로 = 결과로 돌아가기
  busy: boolean;
  error: string;
  note?: ReactNode;
}) {
  const [miss, setMiss] = useState("");
  const [tab, setTab] = useState<"range" | "exact">(income?.mode === "exact" ? "exact" : "range");
  const [homeUnknown, setHomeUnknown] = useState(false);   // 집 소유 '잘 모르겠어요'를 직접 골랐나(처음 값도 모름이라 따로 기억)
  const title = useRef<HTMLHeadingElement>(null);
  const first = useRef(true);
  useEffect(() => {
    setMiss("");
    if (first.current) first.current = false;
    else title.current?.focus();                       // 단계가 바뀌면 새 질문으로(화면 읽기 프로그램도 따라온다)
  }, [step]);
  useEffect(() => { if (income?.mode === "exact") setTab("exact"); }, [income]);

  const set = (name: string, v: unknown) => onChange({ ...values, [name]: v });
  const marital = form.fields.find((f) => f.name === "marital_status");
  const home = form.fields.find((f) => f.name === "master.home_household");
  const exact = String(values[INCOME_EXACT] ?? "");

  function next() {
    if (step === 0 && !values["master.birth_date"]) return setMiss("생년월일을 숫자 8자리로 넣어 주세요 — 예) 19980301");
    if (step === 1 && values["marital_status"] === "혼인중" && !values["marriage_date"]) return setMiss("혼인신고일을 넣어 주세요.");
    if (step === 2) {
      if (!income) return setMiss("하나를 골라 주세요. 모르면 '잘 모르겠어요'를 고르세요.");
      if (income.mode === "exact" && !digits(exact)) return setMiss("금액을 넣거나 '대략 고르기'에서 골라 주세요.");
    }
    setMiss("");
    if (step < STEPS - 1) onStep(step + 1);
    else onDone();
  }
  function back() {
    if (step > 0) onStep(step - 1);
    else onCancel?.();
  }
  function pickRange(i: number) {
    onIncome({ mode: "range", i });
    if (exact) set(INCOME_EXACT, "");                 // 범위를 고르면 정확한 금액은 비운다(정확한 값이 범위보다 앞선다)
  }
  function pickUnknown() {
    onIncome({ mode: "unknown" });
    if (exact) set(INCOME_EXACT, "");
  }

  const head = (q: string, sub?: string) => (
    <div className="space-y-1.5">
      <h1 ref={title} tabIndex={-1} className="text-[25px] font-black leading-snug tracking-tight text-ink outline-none" data-testid="step-title">{q}</h1>
      {sub && <p className="text-sm text-ink-soft">{sub}</p>}
    </div>
  );

  let body: ReactNode;
  if (step === 0) {
    body = (
      <>
        {head("생년월일을 알려 주세요", "공고마다 그 공고 기준 만 나이로 계산해요")}
        <DateText id="step-birth" className={input} value={String(values["master.birth_date"] ?? "")} label="생년월일" birthday
          max={today()} maxMsg="오늘보다 늦은 생년월일은 넣을 수 없습니다." onChange={(v) => set("master.birth_date", v)} />
      </>
    );
  } else if (step === 1) {
    const m = String(values["marital_status"] ?? "");
    const opts = (marital?.options ?? []).map(String);
    body = (
      <>
        {head("혼인 상태를 골라 주세요")}
        <div role="radiogroup" aria-label="혼인 상태" className="flex flex-col gap-2" onKeyDown={arrowPick}>
          {opts.map((o, i) => (
            <Opt key={o} on={m === o} tab={roving(m === o, !opts.includes(m) && i === 0)} onPick={() => onChange({ ...values, marital_status: o,
              ...(o === "혼인중" ? {} : { marriage_date: "" }) })}>{MARITAL[o] ?? o}</Opt>
          ))}
        </div>
        {m === "혼인중" && (
          <div className="ccj-in space-y-1.5">
            <label htmlFor="step-marriage" className="block text-sm font-bold text-ink">혼인신고일</label>
            <DateText id="step-marriage" className={input} value={String(values["marriage_date"] ?? "")} label="혼인신고일"
              max={today()} maxMsg="오늘보다 늦은 날짜는 넣을 수 없습니다." onChange={(v) => set("marriage_date", v)} />
          </div>
        )}
      </>
    );
  } else if (step === 2) {
    body = (
      <>
        {head("한 달 소득은 어느 정도예요?", "세대 전체 · 세금 떼기 전")}
        <div role="tablist" aria-label="입력 방식" className="grid grid-cols-2 gap-1 rounded-[10px] bg-[#ECE4D8] p-1" onKeyDown={arrowPick}>
          {(["range", "exact"] as const).map((t) => (
            <button key={t} type="button" role="tab" aria-selected={tab === t} tabIndex={roving(tab === t)}
              onClick={() => { setTab(t); if (t === "exact") onIncome({ mode: "exact" }); else if (income?.mode === "exact") onIncome(null); }}
              className={`min-h-[40px] rounded-lg text-sm ${tab === t ? "bg-white font-bold text-ink shadow-[0_1px_3px_rgba(42,18,19,0.14)]" : "font-medium text-ink-soft"}`}>
              {t === "range" ? "대략 고르기" : "정확히 입력"}
            </button>
          ))}
        </div>
        {tab === "range" ? (
          <div role="radiogroup" aria-label="월소득 범위" className="flex flex-col gap-2" onKeyDown={arrowPick}>
            {INCOME_RANGES.map((r, i) => (
              <Opt key={r.label} on={income?.mode === "range" && income.i === i} onPick={() => pickRange(i)}
                tab={roving(income?.mode === "range" && income.i === i, income?.mode !== "range" && income?.mode !== "unknown" && i === 0)}>{r.label}</Opt>
            ))}
            <Unknown on={income?.mode === "unknown"} onPick={pickUnknown} tab={roving(income?.mode === "unknown")} />
          </div>
        ) : (
          <div className="space-y-1.5">
            <label htmlFor="step-income" className="block text-sm font-bold text-ink">세대 월평균소득 합계</label>
            <div className="flex items-center gap-2">
              <input id="step-income" inputMode="numeric" className={input} value={money(exact)} placeholder="예) 5,200,000"
                data-testid="income-exact" onChange={(e) => set(INCOME_EXACT, digits(e.target.value))} />
              <span className="text-sm text-ink-soft">원</span>
            </div>
            {digits(exact) && <p className="text-sm text-ink-soft">약 {Math.round(Number(digits(exact)) / 10000).toLocaleString("ko-KR")}만 원</p>}
          </div>
        )}
      </>
    );
  } else {
    const area = String(values["residence_area"] ?? UNKNOWN);
    const h = String(values["master.home_household"] ?? UNKNOWN);
    const homeOpts = (home?.options ?? []).map(String);
    const homeNone = !homeOpts.includes(h) && !(h === UNKNOWN && homeUnknown);   // 아직 아무것도 안 고름 → Tab은 첫 칸에
    body = (
      <>
        {head("사는 곳을 알려 주세요", "주민등록 기준")}
        <select aria-label="사는 곳" className={input} value={area} data-testid="step-region"
          onChange={(e) => onChange({ ...values, residence_area: e.target.value, residence_city: UNKNOWN })}>
          <option value={UNKNOWN}>{form.unknown}</option>
          {Object.entries(form.region_groups).map(([g, names]) => (
            <optgroup key={g} label={g}>
              {names.map((n) => <option key={n} value={n}>{g === "경기도" ? `경기 ${n}` : n}</option>)}
            </optgroup>
          ))}
        </select>
        <div className="space-y-2 pt-3">
          <h2 className="text-lg font-black text-ink">집이 있나요?</h2>
          <p className="text-sm text-ink-soft">세대원 한 명이라도 집(지분·분양권 포함)이 있으면 &lsquo;집이 있어요&rsquo;</p>
          <div role="radiogroup" aria-label="집 소유" className="flex flex-col gap-2" onKeyDown={arrowPick}>
            {homeOpts.map((o, i) => (
              <Opt key={o} on={h === o} tab={roving(h === o, homeNone && i === 0)}
                onPick={() => { setHomeUnknown(false); set("master.home_household", o); }}>{HOME[o] ?? o}</Opt>
            ))}
            <Unknown on={h === UNKNOWN && homeUnknown} tab={roving(h === UNKNOWN && homeUnknown)}
              onPick={() => { setHomeUnknown(true); set("master.home_household", UNKNOWN); }} />
          </div>
        </div>
        <div className="mt-3 space-y-2.5 border-t border-[#E0D6C8] pt-4" data-testid="step-scope">
          <h2 className="text-base font-bold text-ink">어떤 공고를 볼까요?</h2>
          <p className="text-sm text-ink-soft">지역</p>
          <Seg label="지역" testid="step-area" value={scope.area} onPick={scope.onArea}
            options={(["capital", "mine", "all"] as Area[]).filter((a) => a !== "mine" || scope.sido).map((a) => ({ v: a, text: areaText(a, scope.sido) }))} />
          <p className="text-sm text-ink-soft">임대·분양</p>
          <Seg label="임대·분양" testid="step-kind" value={scope.kind} onPick={scope.onKind}
            options={scope.kinds.map((k) => ({ v: k, text: k }))} />
        </div>
      </>
    );
  }

  return (
    <div className="mx-auto w-full max-w-md" data-testid="find-steps">
      <div className="flex items-center gap-2">
        <button type="button" onClick={back} aria-label={step > 0 ? "이전 질문" : "결과로 돌아가기"} data-testid="step-back"
          className={`ccj-press -ml-2 flex h-11 w-11 items-center justify-center rounded-full text-ink hover:bg-black/5 ${step === 0 && !onCancel ? "invisible" : ""}`}>
          <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </button>
        <div role="progressbar" aria-label={`조건 입력 ${STEPS}개 중 ${step + 1}번째`} aria-valuemin={0} aria-valuemax={STEPS} aria-valuenow={step + 1}
          className="grid flex-1 grid-cols-4 gap-1" data-testid="step-progress">
          {Array.from({ length: STEPS }, (_, i) => (
            <span key={i} className={`h-1 rounded-sm ${i <= step ? "bg-jadan" : "bg-[#DDD3C9]"} ${i === step ? "ccj-fill" : ""}`} />
          ))}
        </div>
        <span className="w-11 text-center text-sm font-bold text-ink-soft">{step + 1}/{STEPS}</span>
      </div>

      <div key={step} className="ccj-in mt-6 flex flex-col gap-3">{body}</div>

      {(miss || error) && <p role="alert" className="mt-4 text-sm text-red-700">{miss || error}</p>}
      {/* 휴대폰은 화면 아래(아래 메뉴 바로 위 — 글자를 넣는 동안 메뉴가 숨으면 맨 아래, globals.css --ccj-tabbar)에 붙여 둔다.
          마지막 질문('어떤 공고를 볼까요?'까지)이 길어도 누를 곳이 보이게 */}
      <div className="sticky bottom-[var(--ccj-tabbar)] z-10 -mx-4 mt-3 bg-gradient-to-t from-hwaseonji from-70% to-transparent px-4 pb-4 pt-3 sm:static sm:mx-0 sm:mt-6 sm:bg-none sm:p-0">
        <button type="button" onClick={next} disabled={busy} data-testid="step-next"
          className="ccj-press flex min-h-[56px] w-full items-center justify-center rounded-[10px] text-[17px] font-black text-white shadow-[0_8px_20px_rgba(74,26,16,0.25)] disabled:opacity-60"
          style={{ background: "linear-gradient(160deg, #8E3B24 0%, #6E2A1A 60%, #4A1A10 100%)" }}>
          {step < STEPS - 1 ? "다음" : busy ? "찾는 중…" : "공고 찾기"}
        </button>
      </div>
      {note && <div className="mt-3 text-center text-xs text-ink-soft">{note}</div>}
    </div>
  );
}
