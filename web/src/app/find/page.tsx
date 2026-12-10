"use client";
// 청약 흥신소(주 흐름, 2026-11-10 결정) — 기본 자격조건 → 지금 모집 중인 LH·SH 공고 목록(판정 API /find).
// 첫 화면 양식은 서버(/find/form)가 정하고, 값은 전체 찾기 양식(/match/form) 이름으로 들고 있어 추가 질문·저장 파일·회원 '내 조건'이 그대로 맞는다.
// 입력한 조건은 서버에 저장하지 않는다(로그인해 '내 조건'에 저장한 경우만 — 민감 항목 제외).
// 2026-12-06 사용자 결정(액션 최소화): '자세히'(/find/all — 전체 조건·지난 공고·What-if) 링크를 뺐다. 그 화면은 주소로만 남는다.
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import FindList from "@/components/FindList";
import ProfileForm, { clearDependents, initialValues, toProfile, valuesFrom, type Values } from "@/components/ProfileForm";
import { AccountError, getMe, getProfile, type Me } from "@/lib/account";
import { ApiError, findOpen, getFindForm, getMatchForm, type FindForm, type FindResult, type Form } from "@/lib/api";
import { loadKept, saveKept } from "@/lib/findKeep";
import { fromFile, toFile } from "@/lib/profileFile";
import { revealOnNarrow } from "@/lib/reveal";

const card = "rounded-lg border border-slate-200 bg-white p-5 shadow-sm";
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
  const listRef = useRef<HTMLDivElement>(null);
  const at = useRef<string | null>(null);
  const kept = useRef<"pending" | "restored" | "fresh">("pending");   // 이 탭에서 쓰던 조회를 되살렸는가(과제 ②-B)
  const searched = useRef(false);                                      // 이 탭에서 찾기를 했는가(돌아오면 다시 찾을지)

  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("at");      // 기준일(점검·지난 날 보기) — 없으면 지금
    at.current = q && /^\d{4}-\d{2}-\d{2}$/.test(q) ? `${q}T12:00:00+09:00` : null;
    Promise.all([getFindForm(), getMatchForm()]).then(([b, f]) => {
      setBasic(b);
      setFull(f);
      setValues(initialValues(f));
      setKind(b.filters.kind.default);
    }).catch((e: ApiError) => setError(e.message));
    getMe().then(setMe).catch(() => setMe(null));
  }, []);

  // 같은 탭에서 쓰던 조회 되살리기(재판소 등에 다녀왔을 때) — 입력·거르기를 채우고, 찾았던 조회면 다시 찾는다(결과는 보관하지 않음)
  useEffect(() => {
    if (!full || !basic || kept.current !== "pending") return;
    const k = loadKept();
    kept.current = k ? "restored" : "fresh";
    if (!k) return;
    try {
      setValues(valuesFrom(full, fromFile(k.profile)));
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

  // 입력·거르기를 이 탭에 보관(되살린 뒤부터 — 처음 빈 값으로 보관값을 덮지 않게)
  useEffect(() => {
    if (!full || kept.current === "pending") return;
    saveKept({ profile: toFile(toProfile(full, values).profile), kind, area, ran: searched.current, at: at.current });
  }, [full, values, kind, area, result, busy]);

  // 저장한 조건으로 바로 목록: ?profile=… 이 있으면 그것, 로그인했고 대표 조건(완성)이 있으면 그것.
  // 이 탭에서 쓰던 조회를 되살렸으면 대표 조건으로 덮지 않는다(주소의 ?profile=은 사용자가 고른 것이라 그대로)
  useEffect(() => {
    if (!full) return;
    const explicit = new URLSearchParams(window.location.search).get("profile");
    if (!explicit && kept.current === "restored") return;
    const id = explicit ?? me?.profiles.find((p) => p.is_main && p.status === "done")?.id;
    if (!id) return;
    getProfile(id).then((p) => {
      setValues(valuesFrom(full, fromFile(p.profile)));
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

  const regions = area === "all" ? null : area === "capital" ? CAPITAL : sido ? [sido] : null;

  // fresh: 새로 찾기(입력칸 접고 탭을 처음으로) — 추가 질문 '다시 판정'·거르기 바꾸기는 지금 탭·펼침 그대로
  async function run(scroll = true, fresh = true) {
    if (!full) return;
    const { profile, errors } = toProfile(full, values);
    if (errors.length) {
      setError(errors.join(" "));
      return;
    }
    searched.current = true;
    setBusy(true);
    setError("");
    try {
      const r = await findOpen(toFile(profile), { at: at.current, regions, kind: kind === "둘 다" ? null : kind });
      setResult(r);
      setJudged(profile);
      if (fresh) {
        setEditing(false);
        setRunId((n) => n + 1);
      }
      if (scroll) setTimeout(() => revealOnNarrow(listRef.current), 0);
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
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
  const basicForm: Form = { ...basic, fields: basic.fields };
  const areaLabel: Record<Area, string> = { capital: "수도권(서울·경기·인천)", mine: sido ? `내 시·도(${sido})` : "내 시·도(거주지 선택)", all: "전국" };
  const formOpen = !result || editing;
  const chips = judged ? summaryOf(judged, at.current).concat(kind === "둘 다" ? [] : [kind], [areaLabel[area]]) : [];
  const asking = ask && result && (
    <div className="rounded-lg border border-amber-300 bg-white p-4 sm:p-5" data-testid="find-questions">
      <h2 className="text-base font-bold sm:text-lg">{ask.fields.length > 1 ? "두 가지만" : "한 가지만"} 더 알려 주시면 더 판정합니다</h2>
      <p className="mb-3 mt-0.5 text-sm text-slate-600">{result.questions.map((q) => `${q.label}(공고 ${q.notices}건)`).join(" · ")}</p>
      <ProfileForm form={ask} values={values} onChange={setValues} asking />
      <div className="mt-4 flex justify-end">
        <button type="button" onClick={() => run(false, false)} disabled={busy} data-testid="find-rejudge"
          className="min-h-[44px] w-full rounded-md bg-blue-700 px-6 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-50 sm:w-auto">
          다시 판정
        </button>
      </div>
    </div>
  );

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div>
        <h1 className="text-xl font-bold sm:text-2xl">청약 흥신소 <span className="text-base font-medium text-slate-500">지금 지원 가능한 LH·SH 공고</span></h1>
        {!result && (
          <p className="mt-1 text-sm text-slate-600">
            기본 조건만 넣으면 지금 모집 중인 공고를 판정해 드립니다. 모르는 항목은 &lsquo;모름&rsquo;으로 두세요 — 더 필요한 정보는 결과에서 여쭙니다.
          </p>
        )}
      </div>

      {result && judged && (
        <section aria-label="입력한 조건" data-testid="find-summary"
          className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3 shadow-sm">
          <span className="hidden text-sm text-slate-500 sm:inline">내 조건</span>
          {/* 휴대폰은 한 줄 글, 넓은 화면은 칩(시안) */}
          <span className="flex-1 text-sm leading-relaxed text-blue-900 sm:hidden">{chips.join(" · ")}</span>
          {chips.map((t) => (
            <span key={t} className="hidden rounded-full bg-blue-50 px-2.5 py-1 text-sm text-blue-900 sm:inline">{t}</span>
          ))}
          <button type="button" onClick={() => setEditing((e) => !e)} aria-expanded={editing} data-testid="find-edit"
            className="shrink-0 sm:ml-auto min-h-[44px] rounded-md border border-blue-200 bg-white px-4 text-sm font-medium text-blue-700 hover:bg-blue-50">
            {editing ? "접기" : "조건 수정"}
          </button>
        </section>
      )}
      {loaded && !formOpen && <p className="text-sm text-green-800" data-testid="profile-loaded">{loaded}</p>}

      {formOpen && (
        <div className={card} data-testid="find-basic">
          {loaded && <p className="mb-3 text-sm text-green-800" data-testid="profile-loaded">{loaded}</p>}
          <ProfileForm form={basicForm} values={values} onChange={(v) => setValues(clearDependents(full, values, v))} />
          <fieldset className="mt-5 space-y-2 text-sm">
            <legend className="mb-1 font-medium">{basic.filters.kind.label}</legend>
            <div className="flex flex-wrap gap-4">
              {basic.filters.kind.options.map((o) => (
                <label key={o} className="flex items-center gap-1">
                  <input type="radio" name="kind" checked={kind === o} onChange={() => setKind(o)} />{o}
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset className="mt-4 space-y-2 text-sm">
            <legend className="mb-1 font-medium">지역</legend>
            <div className="flex flex-wrap gap-4">
              {(["capital", "mine", "all"] as Area[]).map((a) => (
                <label key={a} className="flex items-center gap-1">
                  <input type="radio" name="area" checked={area === a} onChange={() => setArea(a)} />{areaLabel[a]}
                </label>
              ))}
            </div>
          </fieldset>
          <button type="button" onClick={() => run()} disabled={busy} data-testid="find-run"
            className="mt-6 w-full rounded-md bg-blue-700 py-2.5 font-semibold text-white hover:bg-blue-800 disabled:opacity-50">
            {busy ? "찾는 중…" : "지금 지원 가능한 공고 찾기"}
          </button>
          {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
          <p className="mt-3 text-xs text-slate-500">
            {me ? <>저장한 조건은 <Link href="/me" className="underline">내 조건</Link>에서 고칠 수 있습니다.</>
              : <>입력한 조건은 서버에 저장하지 않습니다.</>}
          </p>
        </div>
      )}
      {error && !formOpen && <p role="alert" className="text-sm text-red-700">{error}</p>}

      {result && (
        <div ref={listRef} className="scroll-mt-4">
          <FindList key={runId} result={result} questions={asking} />
        </div>
      )}
    </div>
  );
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
  const income = p["master.income_household"];
  if (typeof income === "number") out.push(`세대 월소득 ${Math.round(income / 10000).toLocaleString("ko-KR")}만 원`);
  return out;
}
