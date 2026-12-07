// 흥신소 조회 유지(과제 ②-B, 2026-12-06 사용자 결정) — 같은 탭에서 재판소 등 다른 화면에 다녀와도 입력·거르기를 되살린다.
// sessionStorage(탭을 닫으면 지워짐)만 쓴다: 공용 PC에서 다음 사람에게 남지 않고, 오래된 값으로 판정되지 않게. 탭을 닫아도 남길 조건은
// 로그인 '내 조건'·'내 조건 파일로 저장'이 맡는다. 결과는 담지 않는다 — 돌아오면 다시 찾는다(재판소에서 올린 공고가 확정으로 바뀌어 보이게).
// 입력은 저장 파일 형식(ccj-profile/1)으로 담아, 되살릴 때 저장 파일 불러오기와 같은 길(fromFile → valuesFrom: 양식에 없는 항목은 버리고
// 옛 지역 이름은 region_aliases로)을 지난다.
import type { ProfileFile } from "@/lib/api";

const KEY = "ccj.find/1";

export type Kept = { profile: ProfileFile; kind: string; area: string; ran: boolean; at: string | null };

export function loadKept(): Kept | null {
  try {
    const raw = window.sessionStorage.getItem(KEY);
    if (!raw) return null;
    const k = JSON.parse(raw) as Kept;
    return k && k.profile?.schema === "ccj-profile/1" && typeof k.kind === "string" && typeof k.area === "string" ? k : null;
  } catch {
    return null;                       // 저장소를 못 쓰거나(사생활 보호 모드 등) 형식이 다르면 처음부터
  }
}

export function saveKept(k: Kept): void {
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify(k));
  } catch {
    // 보관하지 못해도 화면은 그대로 쓴다
  }
}
