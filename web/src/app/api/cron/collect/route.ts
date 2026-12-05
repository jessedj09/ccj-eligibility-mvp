// 공고 수집 예약 실행(Vercel Cron → GitHub Actions collect-live-notices) — 2026-12-05 사용자 결정.
// GitHub 예약(schedule)은 붐비면 버려져 하루 18번 설정에 실제 2~5번만 돌았다. Vercel Cron(web/vercel.json, KST 9·12·15·18·21시,
// 무료 요금제는 정한 시각부터 59분 안)이 이 경로를 부르면 수집 워크플로 하나만 고정 입력으로 시작한다.
// - 예약 전용 암호 CRON_SECRET: Vercel이 예약 호출에 'Authorization: Bearer <CRON_SECRET>'를 붙인다. 없거나 다르면 거절.
// - GitHub 토큰 GH_COLLECT_DISPATCH_TOKEN: 이 저장소 하나·Actions 쓰기만·만료 기한(사용자가 직접 만들어 Vercel 환경변수에 넣음).
//   서버에서만 읽고 응답·로그에 내보내지 않는다. 이 경로는 다른 워크플로(판정자 등)를 부를 수 없다.
import { timingSafeEqual } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

const REPO = "jessedj09/ccj-eligibility-mvp";
const WORKFLOW = "collect-live-notices.yml";
const REF = "master";

function sameSecret(given: string, expected: string): boolean {
  const a = Buffer.from(given);
  const b = Buffer.from(expected);
  return a.length === b.length && timingSafeEqual(a, b);
}

export async function GET(req: NextRequest) {
  const secret = process.env.CRON_SECRET;
  const token = process.env.GH_COLLECT_DISPATCH_TOKEN;
  if (!secret || !token) {
    return NextResponse.json({ detail: "예약 실행이 설정되지 않았습니다." }, { status: 503 });
  }
  if (!sameSecret(req.headers.get("authorization") ?? "", `Bearer ${secret}`)) {
    return NextResponse.json({ detail: "권한이 없습니다." }, { status: 401 });
  }
  let res: Response;
  try {
    res = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
      method: "POST",
      headers: {
        Accept: "application/vnd.github+json",
        Authorization: `Bearer ${token}`,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ccj-collect-cron",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ ref: REF }),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json({ detail: "GitHub에 연결하지 못했습니다." }, { status: 502 });
  }
  if (res.status !== 204) {
    // 실패 원인을 Vercel 예약 기록에서 볼 수 있게 상태 코드만 남긴다(토큰·응답 본문은 남기지 않음)
    return NextResponse.json({ detail: "수집 작업을 시작하지 못했습니다.", github_status: res.status }, { status: 502 });
  }
  return NextResponse.json({ dispatched: WORKFLOW, ref: REF }, { status: 202 });
}
