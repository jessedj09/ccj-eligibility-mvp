"use client";
// 청약 흥신소(주 흐름, 2026-11-10 결정) — 기본 자격조건 → 지금 모집 중인 LH·SH 공고 목록(판정 API /find).
// 첫 화면 양식은 서버(/find/form)가 정하고, 값은 전체 찾기 양식(/match/form) 이름으로 들고 있어 추가 질문·저장 파일·회원 '내 조건'이 그대로 맞는다.
// 입력한 조건은 서버에 저장하지 않는다(로그인해 '내 조건'에 저장한 경우만 — 민감 항목 제외).
// 2026-12-06 사용자 결정(액션 최소화): '자세히'(/find/all — 전체 조건·지난 공고·What-if) 링크를 뺐다. 그 화면은 주소로만 남는다.
// v5 F3-1(2026-12-12 사용자 결정): 첫 입력은 4단계(생년월일·혼인·소득·사는 곳과 집, components/FindSteps) — 나머지는 추가 질문으로만.
// 묻지 않은 가구원수·청약통장·자녀는 답하기 전까지 null로 보낸다(lib/findSteps LATER). 거르기(관심 공고·지역)는 결과 위로 옮겼다.
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import FindList from "@/components/FindList";
import FindSteps from "@/components/FindSteps";
import FindWait from "@/components/FindWait";
import ProfileForm, { initialValues, toProfile, valuesFrom, type Values } from "@/components/ProfileForm";
import { AccountError, getMe, getProfile, type Me } from "@/lib/account";
import { ApiError, findOpen, getFindForm, getMatchForm, health, type FindForm, type FindResult, type Form } from "@/lib/api";
import { loadKept, saveKept } from "@/lib/findKeep";
import { INCOME_EXACT, incomeFrom, incomeText, laterFrom, LATER, withSteps, type Income } from "@/lib/findSteps";
import { fromFile, toFile } from "@/lib/profileFile";
import { revealOnNarrow } from "@/lib/reveal";

const CAPITAL = ["서울특별시", "경기도", "인천광역시"];
type Area = "capital" | "mine" | "all";

// 판정이 묻는 엔진 항목 → 찾기 양식 이름(본인·세대를 따로 묻는 항목은 둘 다)
const ASK: Record<string, string[]> = {
  home_ownership: ["master.home_self", "master.home_household"], monthly_income: ["master.income_household", "master.income_self"],
  total_assets: ["master.assets_household", "master.assets_self"], car_value: ["master.car_household", "master.car_self"],
  age: ["master.birth_date"], has_children: ["children_birth_dates"], youngest_child_birth_date: ["children_birth_dates"],
};

export default function Find() {
  const [basic, setBasic] = useState<FindForm | null>(null);
  const [full, setFull] = useState<Form | null>(null);
  const [values, setValues] = useState<Values>({});
  const [kind, setKind] = useState("둘 다");
  const [area, setArea] = useState<Area>("capital");
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<FindResult | null>(null);
  const [judged, setJudged] = useState<Record<string, unknown> | null>(null);   // 이번 결과를 낸 입력(추가 질문은 이것 기준)
  const [me, setMe] = useState<Me | null>(null);
  const [autoRun, setAutoRun] = useState(false);
  const [editing, setEditing] = useState(false);   // 찾은 뒤 '조건 수정'으로 입력칸을 다시 펼쳤는가(B단계 12-11 결정: 찾으면 한 줄로 접기)
  const [runId, setRunId] = useState(0);           // 새로 찾을 때마다 결과 탭을 처음(공고 있는 첫 칸)으로
  const [step, setStep] = useState(0);             // 입력 4단계 중 지금(0부터)
  const [income, setIncome] = useState<Income>(null);
  const [later, setLater] = useState<Set<string>>(() => new Set(LATER));   // 아직 답하지 않은 항목(null로 보냄)
  const [wait, setWait] = useState<{ connected: boolean; result: FindResult | null } | null>(null);   // 새로 찾는 동안 기다림 화면(F3-2)
  const [keepReady, setKeepReady] = useState(false);   // 보관값을 되살린(또는 없음을 확인한) 렌더부터 보관 — 되살리는 그 순간의 옛 값(빈 칸)으로 덮지 않게
  const listRef = useRef<HTMLDivElement>(null);
  const at = useRef<string | null>(null);
  const kept = useRef<"pending" | "restored" | "fresh">("pending");   // 이 탭에서 쓰던 조회를 되살렸는가(과제 ②-B)
  const searched = useRef(false);                                      // 이 탭에서 찾기를 했는가(돌아오면 다시 찾을지)
  const editFrom = useRef<{ values: Values; income: Income; later: Set<string> } | null>(null);   // '조건 수정'을 시작할 때 값 — 취소하면 되돌린다
  const scrollAfter = useRef(false);                                   // 기다림 화면이 끝나면 목록으로 스크롤할지
  const seq = useRef(0);                                               // 마지막으로 보낸 찾기 — 거르기를 잇달아 바꿀 때 늦게 온 앞 응답은 버린다

  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("at");      // 기준일(점검·지난 날 보기) — 없으면 지금
    at.current = q && /^\d{4}-\d{2}-\d{2}$/.test(q) ? `${q}T12:00:00+09:00` : null;
    Promise.all([getFindForm(), getMatchForm()]).then(([b, f]) => {
      setBasic(b);
      setFull(f);
      setValues(blank(f));
      setKind(b.filters.kind.default);
    }).catch((e: ApiError) => setError(e.message));
    getMe().then(setMe).catch(() => setMe(null));
  }, []);

  // 같은 탭에서 쓰던 조회 되살리기(재판소 등에 다녀왔을 때) — 입력·거르기를 채우고, 찾았던 조회면 다시 찾는다(결과는 보관하지 않음)
  useEffect(() => {
    if (!full || !basic || kept.current !== "pending") return;
    const k = loadKept();
    kept.current = k ? "restored" : "fresh";
    setKeepReady(true);                                                  // 아래 되살린 값과 같은 렌더에 반영된다
    if (!k) return;
    try {
      restore(full, fromFile(k.profile));
    } catch {
      kept.current = "fresh";
      return;
    }
    if (basic.filters.kind.options.includes(k.kind)) setKind(k.kind);
    if (k.area === "capital" || k.area === "mine" || k.area === "all") setArea(k.area);
    if (!at.current && k.at) at.current = k.at;
    searched.current = k.ran;
    if (k.ran) setAutoRun(true);
  }, [full, basic]);

  // 입력·거르기를 이 탭에 보관(되살린 값이 반영된 뒤부터 — 처음 빈 값으로 보관값을 덮지 않게)
  useEffect(() => {
    if (!full || !keepReady) return;
    saveKept({ profile: toFile(withSteps(toProfile(full, values).profile, income, later)), kind, area, ran: searched.current, at: at.current });
  }, [full, values, kind, area, result, busy, income, later, keepReady]);

  // 저장한 조건으로 바로 목록: ?profile=… 이 있으면 그것, 로그인했고 대표 조건(완성)이 있으면 그것.
  // 이 탭에서 쓰던 조회를 되살렸으면 대표 조건으로 덮지 않는다(주소의 ?profile=은 사용자가 고른 것이라 그대로)
  useEffect(() => {
    if (!full) return;
    const explicit = new URLSearchParams(window.location.search).get("profile");
    if (!explicit && kept.current === "restored") return;
    const id = explicit ?? me?.profiles.find((p) => p.is_main && p.status === "done")?.id;
    if (!id) return;
    getProfile(id).then((p) => {
      restore(full, fromFile(p.profile));
      setLoaded(`'${p.alias}' 조건으로 입력란을 채웠습니다. 저장하지 않는 민감 항목(수급·장애·국가유공자 등)은 필요하면 직접 넣으세요.`);
      setAutoRun(true);
    }).catch((e: AccountError) => e.status === 401 ? null : setError(e.message));
  }, [full, me]);

  const sido = useMemo(() => {
    const r = values["residence_area"];
    if (typeof r !== "string" || !full) return null;
    if ((full.region_groups["경기도"] ?? []).includes(r)) return "경기도";
    return full.region_options.includes(r) && r !== "해당없음" ? r : null;
  }, [values, full]);

  const regionsOf = (a: Area) => (a === "all" ? null : a === "capital" ? CAPITAL : sido ? [sido] : null);

  // 보관값·저장 조건 → 입력값·소득 답·아직 답하지 않은 항목
  function restore(form: Form, prof: Record<string, unknown>) {
    const v = valuesFrom(form, prof);
    if (prof["household_size"] === null || prof["household_size"] === undefined) v["household_size"] = "";
    setValues(v);
    setIncome(incomeFrom(prof));
    setLater(laterFrom(prof));
  }

  // fresh: 새로 찾기(입력칸 접고 탭을 처음으로) — 추가 질문 '다시 판정'·거르기 바꾸기는 지금 탭·펼침 그대로
  // opts: 방금 바꾼 상태(아직 렌더 전) — 추가 질문에 답한 항목, 4단계를 마치며 정한 지역
  async function run(scroll = true, fresh = true, opts: { later?: Set<string>; area?: Area } = {}) {
    if (!full) return;
    const { profile: raw, errors } = toProfile(full, values);
    if (errors.length) {
      setError(errors.join(" "));
      return;
    }
    const profile = withSteps(raw, income, opts.later ?? later);
    if (raw[INCOME_EXACT] !== null && raw[INCOME_EXACT] !== undefined && income?.mode !== "exact") setIncome({ mode: "exact" });   // 추가 질문에서 정확한 금액을 받았다
    searched.current = true;
    const my = ++seq.current;
    setBusy(true);
    setError("");
    if (fresh) {                                                         // 새로 찾기는 기다림 화면 — 서버 연결은 /health 응답으로
      setWait({ connected: false, result: null });
      health().then(() => { if (my === seq.current) setWait((w) => w && { ...w, connected: true }); }).catch(() => {});
    }
    try {
      const r = await findOpen(toFile(profile), { at: at.current, regions: regionsOf(opts.area ?? area), kind: kind === "둘 다" ? null : kind });
      if (my !== seq.current) return;
      setResult(r);
      setJudged(profile);
      if (fresh) {
        setEditing(false);
        setRunId((n) => n + 1);
        scrollAfter.current = scroll;
        setWait({ connected: true, result: r });                         // 건수를 세어 올린 뒤 결과로(waitDone)
      } else if (scroll) setTimeout(() => revealOnNarrow(listRef.current), 0);
    } catch (e) {
      if (my === seq.current) {
        setError((e as ApiError).message);
        setWait(null);                                                   // 입력 단계로 돌아가 오류를 보인다
      }
    } finally {
      if (my === seq.current) setBusy(false);
    }
  }

  // 저장 조건을 불러왔으면 한 번 바로 판정, 거르기를 바꾸면 다시
  useEffect(() => {
    if (autoRun) {
      setAutoRun(false);
      run(false);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoRun]);
  useEffect(() => {
    if (result) run(false, false);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, area]);

  // 추가 질문은 '이번 결과를 낸 입력'에서 비어 있던 항목 — 값을 넣어도 칸이 사라지지 않고, 다시 찾으면 답한 항목만 빠진다
  const ask = useMemo(() => {
    if (!full || !judged || !result?.questions.length) return null;
    const names = new Set(result.questions.flatMap((q) => ASK[q.field] ?? [q.field]));
    const fields = full.fields.filter((f) => names.has(f.name) && (judged[f.name] === null || judged[f.name] === undefined));
    return fields.length ? { ...full, fields, notes: [], collapsed: [], sections: [...new Set(fields.map((f) => f.section))] } : null;
  }, [full, result, judged]);

  if (!basic || !full) {
    return error ? <p role="alert" className="text-sm text-red-700">{error}</p> : <p className="text-sm text-slate-500">양식을 불러오는 중…</p>;
  }
  const areaLabel: Record<Area, string> = { capital: "수도권(서울·경기·인천)", mine: sido ? `내 시·도(${sido})` : "내 시·도(거주지 선택)", all: "전국" };
  const stepping = !result || editing;
  const chips = judged ? summaryOf(judged, at.current).concat(kind === "둘 다" ? [] : [kind], [areaLabel[area]]) : [];

  // 추가 질문에 '다시 판정' — 보인 항목은 답한 것으로 본다(청약통장 칸을 비워 두면 '없음'). 가구원수처럼 비워 둔 칸은 값이 없어 다시 묻는다.
  function rejudge() {
    const shown = new Set(ask?.fields.map((f) => f.name) ?? []);
    const next = new Set([...later].filter((k) => !shown.has(k)));
    setLater(next);
    run(false, false, { later: next });
  }
  // '조건 수정' — 시작할 때 값을 잡아 두고, '결과로 돌아가기'로 그만두면 되돌린다(고치다 만 값으로 거르기·새로고침이 다시 찾지 않게)
  function startEdit() {
    editFrom.current = { values, income, later };
    setStep(0);
    setEditing(true);
  }
  function cancelEdit() {
    const was = editFrom.current;
    if (was) {
      setValues(was.values);
      setIncome(was.income);
      setLater(was.later);
    }
    editFrom.current = null;
    setEditing(false);
  }
  // 4단계를 마치면 찾는다 — 처음 찾을 때 지역은 사는 곳으로(수도권이 아니면 내 시·도)
  function done() {
    const a: Area = result ? area : sido && !CAPITAL.includes(sido) ? "mine" : "capital";
    if (a !== area) setArea(a);
    run(true, true, { area: a });
  }

  const asking = ask && result && (
    <div className="rounded-lg border border-amber-300 bg-white p-4 sm:p-5" data-testid="find-questions">
      <h2 className="text-base font-bold sm:text-lg">{ask.fields.length > 1 ? "두 가지만" : "한 가지만"} 더 알려 주시면 더 판정합니다</h2>
      <p className="mb-3 mt-0.5 text-sm text-slate-600">{result.questions.map((q) => `${q.label}(공고 ${q.notices}건)`).join(" · ")}</p>
      <ProfileForm form={ask} values={values} onChange={setValues} asking />
      <div className="mt-4 flex justify-end">
        <button type="button" onClick={rejudge} disabled={busy} data-testid="find-rejudge"
          className="min-h-[44px] w-full rounded-md bg-blue-700 px-6 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-50 sm:w-auto">
          다시 판정
        </button>
      </div>
    </div>
  );

  if (wait) {
    return (
      <FindWait connected={wait.connected} result={wait.result} onDone={() => {
        setWait(null);
        if (scrollAfter.current) setTimeout(() => revealOnNarrow(listRef.current), 0);
      }} />
    );
  }
  if (stepping) {
    return (
      <div className="space-y-4 pt-1">
        {loaded && <p className="mx-auto max-w-md text-sm text-green-800" data-testid="profile-loaded">{loaded}</p>}
        <FindSteps form={full} values={values} onChange={setValues} income={income} onIncome={setIncome}
          step={step} onStep={setStep} onDone={done} onCancel={result ? cancelEdit : undefined}
          busy={busy} error={error}
          note={step === 0 && (me ? <>저장한 조건은 <Link href="/me" className="underline">내 조건</Link>에서 고칠 수 있어요.</>
            : <>입력한 조건은 서버에 저장하지 않아요.</>)} />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div>
        <h1 className="text-xl font-bold sm:text-2xl">흥신소 <span className="text-base font-medium text-slate-500">지금 지원 가능한 LH·SH 공고</span></h1>
      </div>

      {judged && (
        <section aria-label="입력한 조건" data-testid="find-summary"
          className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3 shadow-sm">
          <span className="hidden text-sm text-slate-500 sm:inline">내 조건</span>
          {/* 휴대폰은 한 줄 글, 넓은 화면은 칩(시안) */}
          <span className="flex-1 text-sm leading-relaxed text-blue-900 sm:hidden">{chips.join(" · ")}</span>
          {chips.map((t) => (
            <span key={t} className="hidden rounded-full bg-blue-50 px-2.5 py-1 text-sm text-blue-900 sm:inline">{t}</span>
          ))}
          <button type="button" onClick={startEdit} data-testid="find-edit"
            className="shrink-0 sm:ml-auto min-h-[44px] rounded-md border border-blue-200 bg-white px-4 text-sm font-medium text-blue-700 hover:bg-blue-50">
            조건 수정
          </button>
        </section>
      )}
      {loaded && <p className="text-sm text-green-800" data-testid="profile-loaded">{loaded}</p>}

      {/* 거르기 — 바꾸면 바로 다시 찾는다 */}
      <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm" data-testid="find-filters">
        <fieldset className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <legend className="sr-only">{basic.filters.kind.label}</legend>
          <span className="font-medium text-ink-soft" aria-hidden="true">{basic.filters.kind.label}</span>
          {basic.filters.kind.options.map((o) => (
            <label key={o} className="flex min-h-[32px] items-center gap-1">
              <input type="radio" name="kind" checked={kind === o} onChange={() => setKind(o)} />{o}
            </label>
          ))}
        </fieldset>
        <fieldset className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <legend className="sr-only">지역</legend>
          <span className="font-medium text-ink-soft" aria-hidden="true">지역</span>
          {(["capital", "mine", "all"] as Area[]).map((a) => (
            <label key={a} className="flex min-h-[32px] items-center gap-1">
              <input type="radio" name="area" checked={area === a} onChange={() => setArea(a)} />{areaLabel[a]}
            </label>
          ))}
        </fieldset>
      </div>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}

      {result && (
        <div ref={listRef} className="scroll-mt-4">
          <FindList key={runId} result={result} questions={asking} />
        </div>
      )}
    </div>
  );
}

// 처음 값 — 가구원수는 비워 둔다(서버 기본값 1을 미리 채우지 않는다: 묻기 전까지 모름)
function blank(f: Form): Values {
  return { ...initialValues(f), household_size: "" };
}

// 접힌 입력칸 한 줄 — 이번 결과를 낸 입력(judged)에서 넣은 값만(모름은 뺀다)
function summaryOf(p: Record<string, unknown>, at: string | null): string[] {
  const out: string[] = [];
  const birth = p["master.birth_date"] ?? p["birth_date"];
  if (typeof birth === "string" && /^\d{4}-\d{2}-\d{2}$/.test(birth)) {
    const ref = at ? at.slice(0, 10) : new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" });
    const [y, m, d] = birth.split("-").map(Number), [ry, rm, rd] = ref.split("-").map(Number);
    out.push(`만 ${ry - y - (rm < m || (rm === m && rd < d) ? 1 : 0)}세`);
  } else if (typeof p["age"] === "number") out.push(`만 ${p["age"]}세`);
  if (typeof p["marital_status"] === "string") out.push(p["marital_status"]);
  const size = p["household_size"], head = p["house_head_status"];
  const hh = [typeof size === "number" ? `${size}인 가구` : null, typeof head === "string" ? head : null].filter(Boolean).join(" · ");
  if (hh) out.push(hh);
  const area = p["residence_area"], city = p["residence_city"];
  if (typeof area === "string" && area !== "해당없음") out.push(`${area}${typeof city === "string" ? ` ${city}` : ""} 거주`);
  if (typeof p["master.home_household"] === "string") out.push(`세대 ${p["master.home_household"]}`);
  const income = incomeText(p);
  if (income) out.push(income);
  return out;
}
