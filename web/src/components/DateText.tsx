"use client";
// 조건 입력의 날짜 칸(과제 ③, 2026-12-08 사용자 결정) — 달력 대신 숫자 8자리 한 칸(19980301).
// 휴대폰 날짜 달력은 이번 달부터 떠서 1990년대 생년월일까지 한참 넘겨야 한다. 해외 공공 디자인 시스템(GOV.UK·USWDS)도
// 생년월일에는 달력 대신 숫자 직접 입력을 권하고, 한국은 연·월·일 순서라 8자리 한 칸이 익숙하다.
// 칸에는 친 글자를 그대로 두고, 8자리가 맞는 날짜일 때만 바깥에 YYYY-MM-DD를 낸다(보내는 값 형식은 예전 그대로).
// 붙여 넣은 1998-03-01·1998.03.01도 숫자만 골라 읽는다. 맞으면 아래에 '1998년 3월 1일'로 확인, 틀리면 바로 안내.
import { useEffect, useState } from "react";

type Parsed = { iso: string; error: string | null; shown: string | null };

export function parseDate(text: string, max?: string, maxMsg?: string): Parsed {
  const d = text.replace(/\D/g, "");
  if (d.length === 0) return { iso: "", error: null, shown: null };
  if (d.length !== 8) return { iso: "", error: "숫자 8자리로 적어 주세요 — 예) 19980301", shown: null };
  const [y, m, day] = [Number(d.slice(0, 4)), Number(d.slice(4, 6)), Number(d.slice(6, 8))];
  const dt = new Date(Date.UTC(y, m - 1, day));
  if (y < 1900 || dt.getUTCFullYear() !== y || dt.getUTCMonth() !== m - 1 || dt.getUTCDate() !== day)
    return { iso: "", error: "없는 날짜입니다 — 예) 19980301", shown: null };
  const iso = `${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6, 8)}`;
  if (max && iso > max) return { iso: "", error: maxMsg ?? "앞날짜는 넣을 수 없습니다.", shown: null };
  return { iso, error: null, shown: `${y}년 ${m}월 ${day}일` };
}

const digitsOf = (iso: string) => iso.replace(/\D/g, "");

export default function DateText({ id, value, onChange, label, className, max, maxMsg, birthday = false }: {
  id?: string;
  value: string;                      // YYYY-MM-DD 또는 ""
  onChange: (iso: string) => void;
  label: string;
  className: string;
  max?: string;                       // 이 날짜보다 늦으면 받지 않는다(생년월일=오늘)
  maxMsg?: string;
  birthday?: boolean;                 // 본인 생년월일이면 브라우저 자동 완성(생일)
}) {
  const [text, setText] = useState(() => digitsOf(value));
  const [left, setLeft] = useState(false);              // 칸을 떠났을 때만 '8자리' 안내 — 다시 들어와 고쳐 치는 중에는 조용히
  const p = parseDate(text, max, maxMsg);

  // 바깥에서 값이 바뀌면(파일 불러오기·되살리기·다른 칸에 따라 비움) 칸을 맞춘다 — 지금 칸이 낸 값과 같으면 친 글자 그대로
  useEffect(() => {
    if (parseDate(text, max, maxMsg).iso !== value) setText(digitsOf(value));
  }, [value, text, max, maxMsg]);

  const error = p.error && (left || text.replace(/\D/g, "").length >= 8) ? p.error : null;
  const note = id ? `${id}-note` : undefined;
  return (
    <div className="min-w-0 flex-1">
      <input id={id} type="text" inputMode="numeric" autoComplete={birthday ? "bday" : "off"} maxLength={10}
        placeholder="예) 19980301" aria-label={label} aria-invalid={error ? true : undefined} aria-describedby={note}
        className={className} value={text}
        onChange={(e) => {
          const t = e.target.value.replace(/[^\d\-./ ]/g, "");
          setText(t);
          onChange(parseDate(t, max, maxMsg).iso);
        }}
        onFocus={() => setLeft(false)}
        onBlur={() => {
          setLeft(true);
          if (p.iso) setText(digitsOf(p.iso));        // 붙여 넣은 1998-03-01 등은 8자리로 맞춰 보인다
        }} />
      {(error || p.shown) && (
        <p id={note} className={`mt-1 text-xs ${error ? "text-red-700" : "text-emerald-700"}`} data-testid="date-note">
          {error ?? `✓ ${p.shown}`}
        </p>
      )}
    </div>
  );
}
