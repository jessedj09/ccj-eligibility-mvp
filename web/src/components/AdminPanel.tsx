"use client";
// 서비스 관리 화면(관리자만 — app/admin/page.tsx가 서버에서 확인) — 12-08 사용자 결정, 기능은 셋만.
//   ① 공고 현황: 지금 모집 중인 공고마다 분석 상태(확정·대기·막힘·사업 멈춤·문장 판정 대기)
//   ② 사업 판정: 사업별 자동 판정 비교 결과, 멈춤·다시 켜기(확인 한 번 묻기 — 바꾸는 것은 이것 하나)
//   ③ 이용 집계: 날짜별 업로드·판정 건수(최근 14일). 회원 목록은 처리방침에 운영자 열람 문구가 들어간 뒤에 연다.
// 저장소에 붙지 않았으면(store=false — 시험·DB 장애) 안내 한 줄만 보이고, 멈춤·켜기는 막는다(API가 503).
import { useEffect, useState } from "react";
import {
  AccountError, adminNotices, adminPrograms, adminSetPaused, adminUsage,
  type AdminNotices, type AdminPrograms, type AdminUsage,
} from "@/lib/account";

const card = "rounded-lg border border-slate-200 bg-white p-5 shadow-sm";
const TABS = [
  { key: "notices", label: "공고 현황" },
  { key: "programs", label: "사업 판정" },
  { key: "usage", label: "이용 집계" },
] as const;
type Tab = (typeof TABS)[number]["key"];

const day = (s: string | null) => (s ? s.slice(0, 10) : "—");
const errText = (e: unknown) => (e instanceof AccountError ? e.message : "불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.");

function NoStore() {
  return <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900" data-testid="admin-nostore">저장소에 연결되지 않아 저장된 기록을 볼 수 없습니다.</p>;
}

function Notices() {
  const [d, setD] = useState<AdminNotices | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { adminNotices().then(setD).catch((e) => setErr(errText(e))); }, []);
  if (err) return <p role="alert" className="text-sm text-red-700">{err}</p>;
  if (!d) return <p className="text-sm text-slate-500">불러오는 중…</p>;
  return (
    <div className="space-y-3" data-testid="admin-notices">
      {!d.store && <NoStore />}
      <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm" data-testid="admin-notice-counts">
        <span className="font-semibold">모집 중 {d.items.length}건</span>
        {Object.entries(d.counts).map(([k, n]) => <span key={k} className="text-slate-600">{d.labels[k] ?? k} {n}</span>)}
      </p>
      <ul className="divide-y divide-slate-100">
        {d.items.map((n, i) => (
          <li key={`${n.title}-${i}`} className="py-2 text-sm" data-testid="admin-notice" data-state={n.state}>
            <div className="flex flex-wrap items-baseline justify-between gap-x-3">
              {n.url ? <a href={n.url} target="_blank" rel="noreferrer" className="font-medium underline hover:text-blue-700">{n.title}</a>
                : <span className="font-medium">{n.title}</span>}
              <span className="shrink-0 rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-700">{n.state_label}</span>
            </div>
            <p className="text-xs text-slate-500">
              {[n.issuer, n.program, n.region].filter(Boolean).join(" · ")} · 접수 {day(n.window_start)} ~ {day(n.window_end)}
              {n.judge_waiting > 0 && <> · 문장 판정 대기 {n.judge_waiting}</>}
            </p>
            {n.reason && <p className="text-xs text-slate-600">{n.reason}</p>}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Programs() {
  const [d, setD] = useState<AdminPrograms | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");
  useEffect(() => { adminPrograms().then(setD).catch((e) => setErr(errText(e))); }, []);

  async function toggle(template: string, name: string, pause: boolean) {
    const ask = pause
      ? `'${name}' 자동 판정을 멈출까요?\n다시 켤 때까지 이 사업 공고는 자동 판정하지 않습니다.`
      : `'${name}' 자동 판정을 다시 켤까요?`;
    if (!window.confirm(ask)) return;
    setBusy(template);
    setErr("");
    try {
      const r = await adminSetPaused(template, pause);
      setD((x) => (x ? { ...x, items: r.items } : x));
    } catch (e) {
      setErr(errText(e));
    } finally {
      setBusy("");
    }
  }

  if (!d) return err ? <p role="alert" className="text-sm text-red-700">{err}</p> : <p className="text-sm text-slate-500">불러오는 중…</p>;
  return (
    <div className="space-y-3" data-testid="admin-programs">
      {!d.store && <NoStore />}
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
      <p className="text-xs text-slate-500">비교 = 예비 판정과 확정 판정을 견준 공고 수(같음·조심·위험).</p>
      <ul className="divide-y divide-slate-100">
        {d.items.map((p) => (
          <li key={p.template} className="flex items-center justify-between gap-3 py-2 text-sm" data-testid="admin-program" data-template={p.template}>
            <div className="min-w-0 flex-1">
              <p className="font-medium">{p.name}</p>
              <p className="text-xs text-slate-500">
                비교 {p.compared} · 같음 {p.same} · 조심 {p.cautious} · <span className={p.danger ? "font-semibold text-red-700" : ""}>위험 {p.danger}</span>
              </p>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <span className={`text-xs ${p.paused ? "font-semibold text-red-700" : "text-emerald-700"}`} data-testid="admin-program-state">
                {p.paused ? `멈춤${p.paused_at ? ` (${day(p.paused_at)})` : ""}` : "켜짐"}
              </span>
              <button type="button" disabled={!d.store || busy !== ""} onClick={() => toggle(p.template, p.name, !p.paused)}
                className="rounded-md border border-slate-300 px-2.5 py-1 text-xs hover:border-blue-500 disabled:cursor-not-allowed disabled:opacity-50">
                {busy === p.template ? "바꾸는 중…" : p.paused ? "다시 켜기" : "멈추기"}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Usage() {
  const [d, setD] = useState<AdminUsage | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { adminUsage().then(setD).catch((e) => setErr(errText(e))); }, []);
  if (err) return <p role="alert" className="text-sm text-red-700">{err}</p>;
  if (!d) return <p className="text-sm text-slate-500">불러오는 중…</p>;
  const sum = d.items.reduce((a, u) => ({ uploads: a.uploads + u.uploads, judged: a.judged + u.judged }), { uploads: 0, judged: 0 });
  return (
    <div className="space-y-3" data-testid="admin-usage">
      {!d.store && <NoStore />}
      <p className="text-sm"><span className="font-semibold">최근 14일</span> 업로드 {sum.uploads} · 판정 {sum.judged}</p>
      {d.items.length > 0 && (
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-slate-500"><tr><th className="py-1">날짜</th><th>업로드</th><th>판정</th><th>판정 못 함</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {d.items.map((u) => <tr key={u.day}><td className="py-1">{day(u.day)}</td><td>{u.uploads}</td><td>{u.judged}</td><td>{u.unjudged}</td></tr>)}
          </tbody>
        </table>
      )}
    </div>
  );
}

export default function AdminPanel() {
  const [tab, setTab] = useState<Tab>("notices");
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold sm:text-2xl">서비스 관리</h1>
      <div className="flex rounded-md bg-slate-100 p-1 text-sm" role="tablist">
        {TABS.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} onClick={() => setTab(t.key)}
            className={`flex-1 rounded px-2 py-1.5 ${tab === t.key ? "bg-white font-semibold shadow-sm" : "text-slate-600"}`}>
            {t.label}
          </button>
        ))}
      </div>
      <section className={card} role="tabpanel">
        {tab === "notices" ? <Notices /> : tab === "programs" ? <Programs /> : <Usage />}
      </section>
    </div>
  );
}
