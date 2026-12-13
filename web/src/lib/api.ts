// 판정 API(api/main.py) 호출과 응답 형식. 화면은 판정 로직을 갖지 않는다 — 받은 결과를 보여 주기만 한다.
export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export type Window = { start: string; end: string; page: number };

export type Identification = {
  status: "REGISTERED" | "SAME_NOTICE_OTHER_FILE" | "UNREGISTERED" | "UNREADABLE" | "NOT_NOTICE";
  notice_id: string | null;
  reason: string;
  issuer: string | null;
  program: string | null;
  announcement: string | null;
  pages: number;
  windows: Window[];
  similar: string[];
  /** 이 등록 공고의 정정 공고로 보임(파일 이름) — 옛 등록 규칙 대신 이 파일로 판정(피드백 B3) */
  corrects?: string | null;
};

export type UnsupportedLayer = { name: string; note: string; page: number | null };

type RegisteredJudge = { notice_id: string; title: string; layers: string[]; unsupported_layers: UnsupportedLayer[] };

export type Judge =
  | ({ by: "registered" } & RegisteredJudge)
  | ({ by: "confirm" } & RegisteredJudge)
  | { by: "analysis"; program: string; announcement_date: string; layers: string[]; grades: Record<string, string> }
  | { by: "none"; reason: string; auto_public?: boolean; supported_programs?: string[]; registered?: number };

export type UploadResult = { sha256: string; identification: Identification; judge: Judge };

/** 재판소를 주소로 바로 열 때(GET /target, 첫 화면 '지금 모집 중' 카드) — /upload의 judge와 같은 모양(분석 공고는 sha256을 더함).
 *  없거나·사업 멈춤·자동 판정 공개 전이면 404("이 공고는 지금 바로 판정할 수 없습니다. 공고문 PDF를 올려 주세요."). */
export type TargetInfo =
  | ({ by: "registered" } & RegisteredJudge)
  | { by: "analysis"; sha256: string; program: string; announcement_date: string; layers: string[]; grades: Record<string, string> };

/** 첫 화면 '지금 모집 중'(GET /live/summary, v5 B3) — 조건을 받지 않는다. 카드는 최대 4장. */
export type LiveCard = {
  org: string | null; region: string | null; type: string | null; title: string;
  badge: string; urgent: boolean; deadline: string | null; url: string | null; sha: string | null; notice_id: string | null;
};
export type LiveSummary = { at: string; count: number; live_ok: boolean; cards: LiveCard[] };

export type FieldType = "age" | "select" | "tri" | "bool" | "int" | "amount" | "car" | "date" | "children" | "region";

export type Field = {
  name: string;
  label: string;
  type: FieldType;
  section: string;
  options?: (string | number)[];
  default?: string | number | boolean;
  unknown?: boolean;
  nullable?: boolean;
  min?: number;
  max?: number;
  help?: string;
  /** 입력 도움말 '자세히' — 공고마다 되풀이되는 산정 규정(접힌 목록) */
  detail?: string[];
  scope?: string[];
  show_if?: { field: string; in: (string | number)[] };
  /** 선택지를 다른 항목 값으로 좁힌다(A안 거주 시·군 — 거주 시·도별 목록, docs/15). 값이 묶음에 없으면 모름. */
  options_by?: { field: string; groups: Record<string, string[]> };
  /** 처음 입력 화면에는 그리지 않고 추가 질문(정보가 필요할 때)에서만 묻는다(A안 사용자 결정 (가)). */
  ask_only?: boolean;
};

export type Form = {
  announcement_date: string | null; // 찾기 양식(/match/form)은 공고·계층이 없다
  layer: string | null;
  notes: string[];
  sections: string[];
  section_titles: Record<string, string>;
  collapsed?: string[];
  region_options: string[];
  region_groups: Record<string, string[]>;
  /** 옛 지역 이름 → 새 이름(예: 광주광역시·전라남도 → 전남광주통합특별시). 불러온 파일·보관값을 새 이름으로 바꿔 보인다. */
  region_aliases?: Record<string, string>;
  unknown: string;
  fields: Field[];
  /** 추가 확인 사실 입력란 이름의 머리(예: "fact.") — 이 항목은 profile이 아니라 요청의 facts로 보낸다 */
  fact_prefix?: string;
  /** 구역 → '모두 해당 없음' 버튼 글 */
  all_none?: Record<string, string>;
};

export type Reason = { rule_id: string; description: string; source_ref: string };
export type Review = Reason & { code: string; detail: string };
export type Track = { track_id: string; label: string; verdict: string; failed: Reason[]; unknown: Reason[]; review: Review[] };

export type Result = {
  notice_id: string;
  layer: string;
  verdict: "ELIGIBLE" | "INELIGIBLE" | "NEEDS_INFO" | "MANUAL_REVIEW" | "NOT_OFFERED";
  headline: string;
  score: number | null;
  matched: Reason[];
  failed: Reason[];
  unknown: Reason[];
  review: Review[];
  tracks: Track[];
  notes: string[];
  /** kind: 보류 갈래(R-②) — input 입력하면 판정 / source 원문 확인 / ambiguous 해석이 갈림 / self_report 자기신고 / input_check 입력 확인 */
  display: { group: string; title: string; icon: string; todo: string; kind?: string | null };
  checks: { kind: string; page: number | null; text: string }[];
  common_note: string;
  /** 무엇으로 판정했는가(피드백 B2) — 판정 시각·계층·공고일·엔진 판, 등록 공고면 규칙 판·원문 지문, 올린 공고면 분석 판. */
  basis?: {
    judged_at: string; layer: string; announcement_date: string; engine_version: string;
    by: "registered" | "analysis"; notice_id?: string; title?: string; rule_version?: string; source_sha256?: string;
    sha256?: string; program?: string; analysis_version?: string;
  };
  /** '정보 부족' 조건마다 그 조건이 읽는 입력 항목(피드백 B1) — 화면은 지금 '모름'인 항목만 다시 묻는다. */
  questions?: { rule_id: string; description: string; source_ref: string; fields: string[] }[];
  /** 이 판정에 쓴 사업(판정 틀)의 검증 상태(R-⑤) — 독립 검증 완료 / 검증 중 / 정확도 점검 중. 판정은 바꾸지 않는다. */
  verification?: { template: string; status: "verified" | "in_progress" | "paused"; label: string; note: string } | null;
  /** R-③ 공고 단위 해소 — 운영 검토로 '조건 아님'이라 확인할 곳에서 뺀 문장(active 확정 / provisional 교차 확인 중), 판단이 갈린 문장(disputed),
   *  두 판정자 모두 '계산 바꿈'으로 본 산정 방법 문장(compute — '산정 기준 확인', 보류하지 않음 — 서버 compute-not-hold 12-13). 올린 공고만. */
  resolved?: { page: number; sentence: string; status: "active" | "provisional" | "disputed" | "compute"; label: string }[];
};

export type Target = { notice_id: string } | { sha256: string };

/** 내 조건 저장 파일(ccj-profile/1) — 판정 API /match·/whatif 요청 본문과 같은 형식. 서버는 저장하지 않는다. */
export type ProfileFile = {
  schema: "ccj-profile/1"; master: Record<string, unknown>; common: Record<string, unknown>;
  /** 추가 확인 사실(예/아니오, 모름은 null) — 없으면 모두 모름 */
  facts?: Record<string, boolean | null>;
};

export type ScheduleStatus = {
  code: "OPEN" | "UPCOMING" | "CLOSED" | "UNKNOWN";
  text: string;
  applicable: boolean;
  window: { label: string; start: string; end: string } | null;
};

export type Explanation = Omit<Result, "display" | "checks" | "common_note">;

export type MatchItem = {
  notice_id: string;
  title: string;
  layer: string;
  verdict: Result["verdict"];
  issuer: string | null;
  program: string | null;
  announcement_date: string;
  display: Result["display"];
  eligible_tracks: string[];
  schedule: ScheduleStatus;
  windows: { label: string; start: string; end: string }[];
  schedule_note: string | null;
  explanation: Explanation;
};

export type Threshold = {
  field: string;
  label: string;
  scope: string;
  current: number;
  limit: number;
  review_limit: number | null;
  gap: number;
};

export type NearMiss = { notice_id: string; title: string; layer: string; condition: string; after: string; thresholds: Threshold[] };

export type MatchResult = {
  at: string;
  only_open: boolean;
  counts: Partial<Record<Result["verdict"], number>>;
  notices_total: number;
  schedule_counts: { OPEN: number; UPCOMING: number; CLOSED: number };
  missing_inputs: Record<string, number>;
  /** 보류(정보 부족)를 만든 입력 항목 이름 → 그 때문에 멈춘 공고·계층 수(피드백 B1 — 화면이 그 항목만 다시 묻는다) */
  missing_fields?: Record<string, number>;
  common_note: string;
  whatif_caveat: string;
  matches: MatchItem[];
  near_misses: NearMiss[];
};

export type Scenario = "marry" | "prenuptial" | "move" | "separate";

export type WhatIfParams = {
  marriage_date?: string | null;
  spouse_income?: number | null;
  spouse_assets?: number | null;
  spouse_car?: number | null;
  spouse_has_home?: boolean;
  dual_income?: boolean;
  region?: string | null;
};

type Counts3 = { ELIGIBLE: number; HOLD: number; INELIGIBLE: number };
type NoticeRef = { notice_id: string; title: string; layer: string };

export type WhatIfResult = {
  scenario: Scenario;
  name: string;
  caveat: string;
  before: Counts3;
  after: Counts3;
  gained: NoticeRef[];
  lost: (NoticeRef & { reason: string })[];
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

// 서버 시동 안내 — 판정 서버(Render 무료 요금제)는 15분 쉬면 잠들고, 그 뒤 첫 요청은 20초~1분 걸린다.
// 잠들어 있을 수 있을 때(처음이거나 마지막 응답이 14분 넘게 전) 요청이 SLOW_MS보다 오래 걸리면 화면(ServerWaking)이 안내한다.
// 서버가 깨어 있는데 느린 요청(큰 PDF 올리기 등)에는 안내하지 않는다.
export const SLOW_MS = 2500;
// 요청 시간 제한(2026-12-06) — 서버가 끝내 답하지 않을 때 끝없이 기다리지 않게. 잠든 서버 시동(최대 1분)을 넘는 90초,
// 공고문 올리기는 처음 올리는 큰 공고 분석(1~2분)에 시동까지 더해 5분. 넘으면 오류 문구만 보이고, 다시 누르는 것은 원래 버튼으로.
export const TIMEOUT_MS = 90_000;
export const UPLOAD_TIMEOUT_MS = 300_000;
const AWAKE_MS = 14 * 60 * 1000;
let lastResponse = 0;
let waiting = 0;
const listeners = new Set<(waking: boolean) => void>();

export function onWaking(fn: (waking: boolean) => void): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

function setWaiting(delta: number) {
  waiting += delta;
  listeners.forEach((fn) => fn(waiting > 0));
}

const waitText = (ms: number) => (ms >= 60_000 && ms % 60_000 === 0 ? `${ms / 60_000}분` : `${Math.round(ms / 1000)}초`);

async function call<T>(path: string, init?: RequestInit, timeoutMs = TIMEOUT_MS): Promise<T> {
  let res: Response;
  let flagged = false;
  const timer = Date.now() - lastResponse > AWAKE_MS
    ? setTimeout(() => { flagged = true; setWaiting(1); }, SLOW_MS) : undefined;
  const abort = new AbortController();
  const limit = setTimeout(() => abort.abort(), timeoutMs);
  try {
    res = await fetch(API_BASE + path, { ...init, signal: abort.signal });
    lastResponse = Date.now();
  } catch {
    if (abort.signal.aborted) {
      throw new ApiError(0, `판정 서버가 ${waitText(timeoutMs)} 동안 응답하지 않았습니다. 잠시 뒤 다시 눌러 주세요.`);
    }
    throw new ApiError(0, `판정 서버(${API_BASE})에 연결할 수 없습니다. 서버가 켜져 있는지 확인하세요.`);
  } finally {
    clearTimeout(timer);
    clearTimeout(limit);
    if (flagged) setWaiting(-1);
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    throw new ApiError(res.status, detail);
  }
  return body as T;
}

export function upload(file: File): Promise<UploadResult> {
  const fd = new FormData();
  fd.append("file", file);
  return call("/upload", { method: "POST", body: fd }, UPLOAD_TIMEOUT_MS);
}

export function getTarget(target: Target): Promise<TargetInfo> {
  const q = "notice_id" in target ? `notice_id=${encodeURIComponent(target.notice_id)}` : `sha256=${encodeURIComponent(target.sha256)}`;
  return call(`/target?${q}`);
}

export function liveSummary(): Promise<LiveSummary> {
  return call("/live/summary");
}

export function getForm(target: Target, layer: string): Promise<Form> {
  const q = new URLSearchParams({ layer, ...target });
  return call(`/form?${q}`);
}

export function evaluate(target: Target, layer: string, profile: Record<string, unknown>,
  facts?: Record<string, boolean | null>): Promise<Result> {
  return call("/evaluate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...target, layer, profile, ...(facts && Object.keys(facts).length ? { facts } : {}) }),
  });
}

export function getMatchForm(): Promise<Form> {
  return call("/match/form");
}

const post = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export function match(profile: ProfileFile, at: string | null, onlyOpen: boolean): Promise<MatchResult> {
  return call("/match", post({ profile, at, only_open: onlyOpen }));
}

export function whatIf(profile: ProfileFile, scenario: Scenario, params: WhatIfParams, at: string | null,
  onlyOpen: boolean): Promise<WhatIfResult> {
  return call("/whatif", post({ profile, scenario, ...params, at, only_open: onlyOpen }));
}

/** 화면을 열자마자 서버를 깨운다 — 사용자가 입력하는 동안 시동이 끝나게. 실패해도 조용히 둔다(실제 요청이 오류를 보인다). */
export function wake(): void {
  call("/health").catch(() => {});
}

/** 서버가 답하는지 — 흥신소 기다림 화면의 '서버 연결' 단계(실제 응답으로만 넘어간다) */
export function health(): Promise<unknown> {
  return call("/health");
}

// ---------------------------------------------------------------- 청약 흥신소 주 흐름(2026-11-11 — 판정 API /find, src/find.py)
export type FindGroup = "eligible" | "likely" | "needs_info" | "verify" | "unlikely" | "unjudged";
export type FindLayer = { layer: string; result: FindGroup; verdict: string | null; reasons?: string[]; status3?: Status3 | null };
/** 화면 3상태(B단계, 2026-12-10 사용자 결정 — src/find.py three_state). null = 판정하지 않는 사업(칸에서 빼고 맨 아래 한 줄). */
export type Status3 = "eligible" | "check" | "unlikely";
/** 확인 필요 카드의 다음 할 일 — info: 알려 주면 판정(fields), source: 공고문에서 확인, upload: 공고문 올리면 판정, notice: 공식 공고 확인 */
export type NextAction = { kind: "info" | "source" | "upload" | "notice"; text: string; fields: { field: string; label: string }[] };
export type FindCard = {
  key: string; source: string; external_id: string; title: string; issuer: string | null; program: string | null;
  kind: "임대" | "분양"; region: string | null; announced: string | null;
  schedule: { code: "open" | "upcoming" | "unknown"; text: string; days: number | null; start: string | null; end: string | null };
  url: string | null; basis: "confirmed" | "preview" | "none"; basis_note: string;
  preview_from: { notice_id: string; title: string; announced: string } | null; registered_id: string | null;
  result: FindGroup; label: string; layers: FindLayer[]; related: { title: string; url: string | null }[];
  /** 마이홈 보조 정보(묶음 C — LH 공고만): 단지 주소·임대보증금·월임대료(원, [최소, 최대])·공급 세대수 */
  info?: { address?: string; more_addresses?: number; deposit?: [number, number]; rent?: [number, number]; supply?: number;
    complexes?: string[]; myhome_url?: string } | null;
  /** 공고문 분석 상태(묶음 F, src/find.py analysis_state) — 판정 틀이 있는데 이 공고문으로 확정하지 못한 카드만, 그 밖은 null.
   * upload=false(blocked·unused)면 올려도 같은 결과 — '공고문 올리면 바로 확정'을 보이지 않는다(막힌 이유는 basis_note에 있음). */
  analysis?: { state: "no_pdf" | "queued" | "failed" | "blocked" | "unused"; upload: boolean; reason: string | null } | null;
  status3: Status3 | null; hint: "recent_ok" | null; hint_text: string | null; next_action: NextAction | null; check_rank: number | null;
  /** 충족한 조건(판정 세션 find-met — 최대 3개, 무주택→소득→자산→나이→거주지→자동차 순). 확정·지원 가능/확인 필요 카드만, 그 밖은 [] */
  met?: string[];
  /** 올려서 분석한 공고로 확정한 카드의 sha256(재판소 /court?sha256=로 열기) — 서버가 싣기 전에는 없음 */
  sha256?: string | null;
};
export type FindResult = {
  at: string; collected_at: string | null; stale: boolean; notice: string | null;
  labels: Record<FindGroup, string>; groups: FindGroup[]; collapsed: FindGroup[];
  counts: Record<FindGroup, number>; questions: { field: string; label: string; notices: number }[]; items: FindCard[];
  status3_labels: Record<Status3, string>; status3_order: Status3[]; status3_counts: Record<Status3, number>;
  status3_hint_count: number; status3_keys: Record<Status3, string[]>; unjudged_count: number;
};
export type FindForm = Form & { filters: { kind: { label: string; options: string[]; default: string } } };

export function getFindForm(): Promise<FindForm> {
  return call("/find/form");
}

export function findOpen(profile: ProfileFile, opts: { at?: string | null; regions?: string[] | null; kind?: string | null }): Promise<FindResult> {
  return call("/find", post({ profile, at: opts.at ?? null, regions: opts.regions ?? null, kind: opts.kind ?? null }));
}
