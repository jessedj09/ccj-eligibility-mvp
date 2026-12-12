"use client";
// 판정 API /form이 준 양식대로 입력란을 그린다 — 어떤 항목을 언제 묻는지는 서버(src/form_spec.py)가 정한다.
import { useMemo } from "react";
import type { Field, Form } from "@/lib/api";
import DateText from "@/components/DateText";
import { arrowPick, roving } from "@/lib/roving";

export type Values = Record<string, unknown>;
type AgeValue = { mode: "birth" | "age"; birth: string; age: string };
type ChildrenValue = { has: boolean; dates: string[] };

export const UNKNOWN = "__unknown__";

// 모르면 비워 두는 횟수 칸 — 서버 양식 기본값 0을 채우면 청약통장 '예'를 고르는 순간 '0개월·0회'로 보내져, 가입 기간·납입 횟수를
// 보는 공고(N43 등)가 틀린 '지원 불가'가 된다(검토 12-13). 비워 두면 모름(null) — 갈리면 서버가 추가 질문으로 묻는다.
const BLANK_INT = new Set(["subscription_months", "subscription_payment_count"]);

export function initialValues(form: Form): Values {
  const v: Values = {};
  for (const f of form.fields) {
    switch (f.type) {
      case "age":
        v[f.name] = { mode: "birth", birth: "", age: "" } satisfies AgeValue;
        break;
      case "children":
        v[f.name] = { has: false, dates: [] } satisfies ChildrenValue;
        break;
      case "bool":
        v[f.name] = Boolean(f.default);
        break;
      case "int":
        v[f.name] = BLANK_INT.has(f.name) ? "" : String(f.default ?? f.min ?? "");
        break;
      case "select":
        v[f.name] = f.default !== undefined ? String(f.default) : UNKNOWN;
        break;
      case "tri":
      case "region":
        v[f.name] = UNKNOWN;
        break;
      case "car":
        v[f.name] = { unknown: false, amount: "" };
        break;
      default:
        v[f.name] = "";
    }
  }
  return v;
}

export function visible(f: Field, values: Values): boolean {
  if (!f.show_if) return true;
  return f.show_if.in.map(String).includes(String(values[f.show_if.field]));
}

/** 선택지 — options_by가 있으면 기준 항목의 지금 값에 해당하는 묶음만(없으면 빈 목록) */
export function optionsOf(f: Field, values: Values): (string | number)[] {
  if (f.options_by) return f.options_by.groups[String(values[f.options_by.field])] ?? [];
  return f.options ?? [];
}

/** 기준 항목(options_by.field)이 바뀌어 지금 값이 새 묶음에 없게 된 항목은 모름으로 비운다(거주지를 바꾸면 시·군을 비움). */
export function clearDependents(form: Form, prev: Values, next: Values): Values {
  let out = next;
  for (const f of form.fields) {
    const by = f.options_by?.field;
    if (!by || prev[by] === next[by] || out[f.name] === UNKNOWN || out[f.name] === undefined) continue;
    if (!optionsOf(f, out).map(String).includes(String(out[f.name]))) out = { ...out, [f.name]: UNKNOWN };
  }
  return out;
}

const digits = (s: string) => s.replace(/[^0-9]/g, "");

/** 입력값 → 판정 API의 profile(HouseholdProfile 항목). 숨긴 항목·모름은 null(또는 뺀다).
 * 추가 확인 사실(form.fact_prefix로 시작하는 항목)은 profile이 아니라 facts로 — 모름은 null. */
export function toProfile(form: Form, values: Values): {
  profile: Record<string, unknown>; facts: Record<string, boolean | null>; errors: string[];
} {
  const profile: Record<string, unknown> = {};
  const facts: Record<string, boolean | null> = {};
  const errors: string[] = [];
  for (const f of form.fields) {
    if (!visible(f, values)) continue;
    const v = values[f.name];
    if (form.fact_prefix && f.name.startsWith(form.fact_prefix)) {
      facts[f.name.slice(form.fact_prefix.length)] = v === "yes" ? true : v === "no" ? false : null;
      continue;
    }
    switch (f.type) {
      case "age": {
        const a = v as AgeValue;
        if (a.mode === "birth") {
          if (!a.birth) errors.push("생년월일을 넣어 주세요.");
          else profile.birth_date = a.birth;
        } else {
          if (a.age === "") errors.push("나이를 넣어 주세요.");
          else profile.age = Number(a.age);
        }
        break;
      }
      case "children": {
        const c = v as ChildrenValue;
        if (c.has && c.dates.some((d) => !d)) errors.push("자녀 생년월일(태아는 출산예정일)을 모두 넣어 주세요.");
        profile[f.name] = c.has ? c.dates.filter(Boolean) : [];
        break;
      }
      case "bool":
        profile[f.name] = v === null ? null : Boolean(v);      // null = 잘 모르겠어요(추가 질문의 세 갈래) — 서버는 모름으로 판정
        break;
      case "int":
        profile[f.name] = v === "" ? null : Number(v);
        break;
      case "select": {
        const opt = optionsOf(f, values).find((o) => String(o) === v);
        profile[f.name] = v === UNKNOWN || opt === undefined ? null : opt;
        break;
      }
      case "region":
        profile[f.name] = v === UNKNOWN ? null : v;
        break;
      case "tri":
        profile[f.name] = v === "yes" ? true : v === "no" ? false : null;
        break;
      case "amount":
        profile[f.name] = v === "" ? null : Number(digits(String(v)));
        break;
      case "car": {
        const c = v as { unknown: boolean; amount: string };
        profile[f.name] = c.unknown ? "확인불가" : c.amount === "" ? null : Number(digits(c.amount));
        break;
      }
      case "date":
        if (!v && !f.nullable) errors.push(`${f.label}을(를) 넣어 주세요.`);
        profile[f.name] = v || null;
        break;
    }
  }
  return { profile, facts, errors };
}

/** toProfile의 반대 — 항목 값(불러온 저장 파일 등) → 입력란 값. 없는 항목·null은 모름(또는 기본값). */
export function valuesFrom(form: Form, profile: Record<string, unknown>): Values {
  const v = initialValues(form);
  const alias = form.region_aliases ?? {};
  for (const f of form.fields) {
    const raw = profile[f.name];
    const x = typeof raw === "string" && alias[raw] ? alias[raw] : raw;     // 옛 지역 이름(저장 파일·보관값) → 새 이름
    if (x === undefined || x === null) continue;
    switch (f.type) {
      case "children": {
        const dates = Array.isArray(x) ? x.map(String) : [];
        v[f.name] = { has: dates.length > 0, dates } satisfies ChildrenValue;
        break;
      }
      case "tri":
        v[f.name] = x === true ? "yes" : x === false ? "no" : UNKNOWN;
        break;
      case "bool":
        v[f.name] = Boolean(x);
        break;
      case "car":
        v[f.name] = x === "확인불가" ? { unknown: true, amount: "" } : { unknown: false, amount: String(x) };
        break;
      case "age":
        v[f.name] = { mode: "age", birth: "", age: String(x) } satisfies AgeValue;
        break;
      default:
        v[f.name] = String(x);
    }
  }
  return v;
}

// 오늘(이 기기의 날짜) YYYY-MM-DD — 생년월일 상한
const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

const input =
  "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-base sm:text-sm focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600";

function money(s: string): string {
  const d = digits(s);
  return d ? Number(d).toLocaleString("ko-KR") : "";
}

// 추가 질문 칸의 제목 — 질문 말투와 짧은 안내(운영 12-13: 짧은 안내 말투). 서버 양식의 이름은 입력 화면용이라 길다.
// 예·아니오 항목은 세 갈래 단추, 값이 더 있는 항목(주거급여: 수급자·수급권자·해당없음)은 고르기 상자 그대로 제목만 바꾼다.
const ASK_TEXT: Record<string, { q: string; help: string }> = {
  dual_income: { q: "맞벌이인가요?", help: "본인과 배우자 모두 근로·사업소득이 있으면 맞벌이예요." },
  // 행복주택은 입주 전까지 가입을 증명하면 되지만, 분양·공공임대(50년·10년·뉴홈 등)는 공고일 기준 가입·기간·횟수를 본다(검토 12-13, 사용자 결정 (B) 문구)
  has_subscription_account: { q: "지금 청약통장이 있나요?", help: "행복주택은 보통 입주 전까지 가입하면 돼요. 분양·공공임대는 공고일 기준으로 봐요." },
  // 규칙은 수급자·수급권자 모두 받는다(「주거급여법」 제2조 제2·3호) — '받고 있나요?'만 물으면 자격만 있는 수급권자가 '해당없음'을 고른다(검토 12-13)
  housing_benefit_status: { q: "주거급여를 받거나 받을 자격이 있나요?", help: "받는 사람은 '수급자', 받을 자격이 있는 사람은 '수급권자'예요(「주거급여법」)." },
};
const TRI: [string, boolean | null][] = [["예", true], ["아니오", false], ["잘 모르겠어요", null]];

/** 추가 질문 칸의 예·아니오 — '예 / 아니오 / 잘 모르겠어요' 세 갈래(모르겠어요 = null, 그대로 두면 모름).
 * 체크 상자 하나로는 '모름'을 고를 수 없어, 그대로 두면 '아니오'로 보내던 것을 바로잡는다(맞벌이 모름은 서버가 두 경우로 판정). */
function TriPick({ id, value, set, described }: { id: string; value: unknown; set: (v: boolean | null) => void; described: boolean }) {
  const now = value === true || value === false ? value : null;
  return (
    <div id={id} role="radiogroup" aria-labelledby={`${id}-q`} aria-describedby={described ? `${id}-help` : undefined} onKeyDown={arrowPick}
      className="grid grid-cols-3 gap-1 rounded-[10px] bg-[#ECE4D8] p-1">
      {TRI.map(([t, v]) => (
        <button key={t} type="button" role="radio" aria-checked={now === v} onClick={() => set(v)} tabIndex={roving(now === v)}
          className={`ccj-press min-h-[44px] rounded-lg px-1 text-sm ${now === v ? "bg-white font-bold text-ink shadow-[0_1px_3px_rgba(42,18,19,0.14)]" : "font-medium text-ink-soft"}`}>
          {t}
        </button>
      ))}
    </div>
  );
}

function FieldControl({ id, f, form, value, values, set, tri, described }: {
  id: string; f: Field; form: Form; value: unknown; values: Values; set: (v: unknown) => void; tri: boolean; described: boolean;
}) {
  switch (f.type) {
    case "age": {
      const a = value as AgeValue;
      return (
        <div className="space-y-2">
          <div className="flex gap-4 text-sm">
            {(["birth", "age"] as const).map((m) => (
              <label key={m} className="flex items-center gap-1">
                <input type="radio" name={id} checked={a.mode === m} onChange={() => set({ ...a, mode: m })} />
                {m === "birth" ? "생년월일" : "만 나이"}
              </label>
            ))}
          </div>
          {a.mode === "birth" ? (
            <DateText id={id} className={input} value={a.birth} max={today()} maxMsg="오늘보다 늦은 생년월일은 넣을 수 없습니다."
              onChange={(v) => set({ ...a, birth: v })} label="생년월일" birthday />
          ) : (
            <input id={id} type="number" min={0} max={120} className={input} value={a.age} placeholder="공고일 기준 만 나이"
              onChange={(e) => set({ ...a, age: e.target.value })} aria-label="만 나이" />
          )}
        </div>
      );
    }
    case "select": {
      const opts = optionsOf(f, values);
      const shown = f.options_by && !opts.map(String).includes(String(value)) ? UNKNOWN : String(value);
      // 묶음으로 좁힌 목록은 묶음 이름(시·도)을 떼고 보인다 — '경상북도 포항시' → '포항시'(보내는 값은 정규 이름 그대로)
      const head = f.options_by ? `${String(values[f.options_by.field])} ` : "";
      const label = (o: string | number) => (head && String(o).startsWith(head) ? String(o).slice(head.length) : String(o));
      return (
        <select id={id} className={input} value={shown} onChange={(e) => set(e.target.value)}>
          {(f.unknown || f.options_by) && <option value={UNKNOWN}>{form.unknown}</option>}
          {opts.map((o) => (
            <option key={String(o)} value={String(o)}>{label(o)}</option>
          ))}
        </select>
      );
    }
    case "region":
      return (
        <select id={id} className={input} value={String(value)} onChange={(e) => set(e.target.value)}>
          <option value={UNKNOWN}>{form.unknown}</option>
          <option value={form.region_options[0]}>{form.region_options[0]}</option>
          {Object.entries(form.region_groups).map(([g, names]) => (
            <optgroup key={g} label={g}>
              {names.map((n) => (
                <option key={n} value={n}>{g === "경기도" ? `경기 ${n}` : n}</option>
              ))}
            </optgroup>
          ))}
        </select>
      );
    case "tri":
      return (
        <select id={id} className={input} value={String(value)} onChange={(e) => set(e.target.value)}>
          <option value={UNKNOWN}>{form.unknown}</option>
          <option value="yes">예</option>
          <option value="no">아니오</option>
        </select>
      );
    case "bool":
      if (tri) return <TriPick id={id} value={value} set={set} described={described} />;  // 질문 글(<p id="…-q">)·안내(…-help)는 ProfileForm이 그린다
      return (
        <label className="flex items-center gap-2 text-sm">
          <input id={id} type="checkbox" checked={Boolean(value)} onChange={(e) => set(e.target.checked)} />
          예
        </label>
      );
    case "int":
      return (
        <input id={id} type="number" className={input} min={f.min} max={f.max} value={String(value)}
          placeholder={BLANK_INT.has(f.name) ? "모르면 비워 두세요" : undefined} onChange={(e) => set(e.target.value)} />
      );
    case "amount":
      return (
        <div className="flex items-center gap-2">
          <input id={id} inputMode="numeric" className={input} value={money(String(value))} placeholder="모르면 비워 두세요"
            onChange={(e) => set(digits(e.target.value))} />
          <span className="text-sm text-slate-500">원</span>
        </div>
      );
    case "car": {
      const c = value as { unknown: boolean; amount: string };
      return (
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <input id={id} inputMode="numeric" className={input} disabled={c.unknown} value={money(c.amount)}
              placeholder="없으면 0, 모르면 비워 두세요" onChange={(e) => set({ ...c, amount: digits(e.target.value) })} />
            <span className="text-sm text-slate-500">원</span>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={c.unknown} onChange={(e) => set({ ...c, unknown: e.target.checked })} />
            자동차가액 확인불가
          </label>
        </div>
      );
    }
    case "date":
      return (
        <DateText id={id} className={input} value={String(value)} onChange={set} label={f.label}
          birthday={f.name === "master.birth_date"} {...(f.name.endsWith("birth_date") ? { max: today(), maxMsg: "오늘보다 늦은 생년월일은 넣을 수 없습니다." } : {})} />
      );
    case "children": {
      const c = value as ChildrenValue;
      const max = f.max ?? 8;
      const latest = new Date(Date.now() + 300 * 864e5).toISOString().slice(0, 10);
      return (
        <div className="space-y-2">
          <div className="flex gap-4 text-sm">
            {[false, true].map((has) => (
              <label key={String(has)} className="flex items-center gap-1">
                <input type="radio" name={id} checked={c.has === has}
                  onChange={() => set({ has, dates: has && c.dates.length === 0 ? [""] : c.dates })} />
                {has ? "있음" : "없음"}
              </label>
            ))}
          </div>
          {c.has && (
            <div className="space-y-2">
              {c.dates.map((d, i) => (
                <div key={i} className="flex items-start gap-2">
                  <span className="w-16 pt-2 text-sm text-slate-600">자녀 {i + 1}</span>
                  <DateText className={input} value={d} max={latest} maxMsg="출산예정일은 앞으로 10개월 안의 날짜로 넣어 주세요."
                    label={`자녀 ${i + 1} 생년월일`} onChange={(v) => set({ ...c, dates: c.dates.map((x, j) => (j === i ? v : x)) })} />
                  <button type="button" className="pt-2 text-sm text-slate-500 hover:text-red-600"
                    onClick={() => set({ has: c.dates.length > 1, dates: c.dates.filter((_, j) => j !== i) })}>
                    삭제
                  </button>
                </div>
              ))}
              {c.dates.length < max && (
                <button type="button" className="text-sm text-blue-700 hover:underline"
                  onClick={() => set({ ...c, dates: [...c.dates, ""] })}>
                  + 자녀 추가
                </button>
              )}
            </div>
          )}
        </div>
      );
    }
  }
}

/** asking: 추가 질문 칸이면 true — ask_only 항목(처음 입력 화면에서는 묻지 않는 것)도 그리고, 예·아니오는 세 갈래로 묻는다.
 * triBool: 처음 입력 양식에서도 세 갈래('잘 모르겠어요' = null)로 물을 예·아니오 항목(재판소 맞벌이 — 체크 상자로는 모름을 고를 수 없다).
 * idPrefix: 입력칸 id 앞부분 — 한 화면에 기본 양식과 추가 질문 양식을 함께 그리면 추가 질문 쪽을 바꿔 id가 겹치지 않게 한다. */
export default function ProfileForm({ form, values, onChange, asking = false, triBool = [], idPrefix = "f-" }: {
  form: Form; values: Values; onChange: (v: Values) => void; asking?: boolean; triBool?: readonly string[]; idPrefix?: string;
}) {
  const bySection = useMemo(() => {
    const m: Record<string, Field[]> = {};
    for (const f of form.fields) if (asking || !f.ask_only) (m[f.section] ??= []).push(f);
    return m;
  }, [form, asking]);
  const tri = (f: Field) => f.type === "bool" && (asking || triBool.includes(f.name));   // 예·아니오 → 세 갈래(제목은 <label>이 아니라 <p id>)
  const askText = (f: Field) => (asking ? ASK_TEXT[f.name] : undefined);
  const titleOf = (f: Field) => askText(f)?.q ?? f.label;                          // 처음 입력 양식은 서버 이름 그대로(다른 칸과 같은 말투)
  const helpOf = (f: Field) => (asking || triBool.includes(f.name) ? ASK_TEXT[f.name]?.help : undefined) ?? f.help;

  return (
    <div className="space-y-6">
      {form.notes.length > 0 && (
        <ul className="space-y-1 rounded-md bg-slate-50 p-3 text-sm text-slate-700">
          {form.notes.map((n) => (
            <li key={n}>📌 {n}</li>
          ))}
        </ul>
      )}
      {form.sections.filter((s) => bySection[s]?.length).map((s) => {
        const grid = (
          <div className="grid grid-cols-1 gap-x-6 gap-y-5 sm:grid-cols-2">
            {bySection[s].filter((f) => visible(f, values)).map((f) => (
              <div key={f.name} className={f.type === "children" ? "sm:col-span-2" : ""} data-field={f.name}>
                {tri(f)
                  ? <p id={`${idPrefix}${f.name}-q`} className="mb-1.5 text-sm font-medium text-slate-800">{titleOf(f)}</p>
                  : <label htmlFor={`${idPrefix}${f.name}`} className="mb-1 block text-sm font-medium text-slate-800">{titleOf(f)}</label>}
                <FieldControl id={`${idPrefix}${f.name}`} f={f} form={form} value={values[f.name]} values={values} tri={tri(f)} described={Boolean(helpOf(f))}
                  set={(v) => onChange(clearDependents(form, values, { ...values, [f.name]: v }))} />
                {f.scope && <p className="mt-1 text-xs text-blue-800">이 계층 기준: {f.scope.join(" / ")}</p>}
                {helpOf(f) && <p id={`${idPrefix}${f.name}-help`} className="mt-1 text-xs text-slate-500">{helpOf(f)}</p>}
                {f.detail && f.detail.length > 0 && (
                  <details className="mt-1 text-xs text-slate-600" data-testid={`detail-${f.name}`}>
                    <summary className="cursor-pointer text-blue-700">자세히</summary>
                    <ul className="mt-1 list-disc space-y-0.5 break-words pl-4">
                      {f.detail.map((d) => <li key={d}>{d}</li>)}
                    </ul>
                  </details>
                )}
              </div>
            ))}
          </div>
        );
        const allNone = form.all_none?.[s];
        const body = allNone ? (
          <div className="space-y-3">
            <button type="button" data-testid="all-none"
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-50"
              onClick={() => onChange({ ...values, ...Object.fromEntries(bySection[s].map((f) => [f.name, "no"])) })}>
              {allNone}
            </button>
            {grid}
          </div>
        ) : grid;
        const title = form.section_titles[s] ?? s;
        // 해당하는 사람만 답하는 구역은 접어 둔다(찾기 양식의 '추가 정보')
        return form.collapsed?.includes(s) ? (
          <details key={s} className="rounded-md border border-slate-200 p-3" data-section={s}>
            <summary className="cursor-pointer text-base font-semibold text-slate-800">{title}</summary>
            <div className="mt-4">{body}</div>
          </details>
        ) : (
          <section key={s} data-section={s}>
            {/* 추가 질문 칸은 항목 이름만으로 충분해 구역 제목을 뺀다(B단계 '짧은 설명') — '모두 해당 없음' 구역은 제목이 뜻을 알려 줘 남긴다 */}
            {(!asking || allNone) && <h3 className="mb-3 border-b border-slate-200 pb-1 text-base font-semibold text-slate-800">{title}</h3>}
            {body}
          </section>
        );
      })}
    </div>
  );
}
