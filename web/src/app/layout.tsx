import type { Metadata } from "next";
import { East_Sea_Dokdo, Noto_Sans_KR, Song_Myung } from "next/font/google";
import Link from "next/link";
import AccountNav from "@/components/AccountNav";
import BrandMark from "@/components/BrandMark";
import MainNav from "@/components/MainNav";
import ServerWaking from "@/components/ServerWaking";
import "./globals.css";

const SERVICE = "청약 포청천";
const TAGLINE = "청약 지원자격 판정 AI";

// 글꼴(v5, 12-12 사용자 결정): 본문 Noto Sans KR, 붓글씨 East Sea Dokdo는 로고·첫 화면 제목 한 줄·흥신소/재판소 이름·도장에만.
// 한글 글꼴은 글자 묶음별로 나뉘어 필요한 묶음만 내려받는다(preload 없음). 굵기는 시안이 쓰는 400·500·700·900만(semibold는 700으로 보임).
// 붓글씨는 block — 첫 방문 때 cursive 대체 글꼴로 잠깐 보였다 바뀌는 것보다 짧게 비어 있는 편이 덜 어색하다(검토 제안, 12-12).
const noto = Noto_Sans_KR({ weight: ["400", "500", "700", "900"], display: "swap", preload: false, variable: "--font-noto" });
const dokdo = East_Sea_Dokdo({ weight: "400", display: "block", preload: false, variable: "--font-dokdo" });
// 편액 글씨(첫 화면 '공명정대' 한 곳) — 그 화면에서만 내려받는다
const songMyung = Song_Myung({ weight: "400", display: "swap", variable: "--font-songmyung" });

export const metadata: Metadata = {
  title: `${SERVICE} — ${TAGLINE}`,
  description: "LH·SH 입주자모집공고문 원문을 근거로 청약 지원 자격을 판정합니다.",
};

// 신청은 공식 사이트에서(바닥글) — 이 서비스는 판정만 한다
const OFFICIAL = [
  { href: "https://apply.lh.or.kr", label: "LH청약플러스" },
  { href: "https://www.i-sh.co.kr", label: "SH 인터넷청약" },
  { href: "https://www.myhome.go.kr", label: "마이홈포털" },
  { href: "https://www.applyhome.co.kr", label: "청약홈" },
];

// 머리띠·바닥글(v5 F1 → v8): 흑적 바탕에 구름 무늬(머리띠), 먹 칸 '포' + 금박 붓글씨 로고, 메뉴 흥신소·재판소, 오른쪽은 로그인만(회원가입은 로그인 화면에서 — 12-12 사용자 결정).
// 바닥글 '판정 오류 알리기'는 받을 창구가 생길 때까지 두지 않는다(12-12 사용자 결정).
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    // 바깥 바탕은 흑적 — iOS에서 끝까지 당겨 튕길 때 머리띠·바닥글 밖으로 드러나는 곳이 같은 색이게(본문은 body의 한지색)
    <html lang="ko" className={`${noto.variable} ${dokdo.variable} ${songMyung.variable} bg-meok`}>
      <body className="flex min-h-screen flex-col bg-hwaseonji text-ink antialiased">
        <header className="ccj-cloud overflow-hidden bg-meok text-white">
          {/* overflow-hidden: 로고 금박의 붉은 번짐이 아래 밝은 바탕으로 새지 않게(휴대폰 아래 고정 메뉴는 화면 기준이라 잘리지 않는다) */}
          <div className="mx-auto flex max-w-7xl items-center gap-x-9 px-4 sm:min-h-[76px] sm:px-8">
            <Link href="/" className="flex min-h-[56px] items-center focus-visible:outline-offset-[-3px] sm:min-h-[60px]" aria-label={`${SERVICE} — ${TAGLINE}`}>
              <BrandMark />
            </Link>
            {/* 메뉴 — 넓은 화면은 머리띠 오른쪽, 휴대폰은 화면 아래 고정 3칸(흥신소·재판소·로그인/내 조건, v5 F3-3c 12-12 사용자 결정) */}
            <div data-testid="site-nav"
              className="ccj-tabbar fixed inset-x-0 bottom-0 z-40 grid grid-cols-3 border-t border-[#3E1C1D] bg-meok px-2 pb-[calc(10px+env(safe-area-inset-bottom))] pt-1
                sm:static sm:z-auto sm:flex sm:flex-1 sm:items-center sm:gap-x-9 sm:border-0 sm:bg-transparent sm:p-0">
              <div className="col-span-2 sm:flex sm:flex-1 sm:justify-end"><MainNav /></div>
              <AccountNav />
            </div>
          </div>
        </header>
        <ServerWaking />
        <main className="flex-1">{children}</main>
        {/* 휴대폰은 아래 메뉴 높이(70px + 기기 아래 여백)만큼 바닥글 아래를 비워 둔다 — 마지막 줄이 가려지지 않게, 빈 곳도 바닥글 색으로 */}
        <footer className="bg-meok pb-[calc(70px+env(safe-area-inset-bottom))] text-[#CFC3BC] sm:pb-0">
          <div className="mx-auto flex max-w-7xl flex-col gap-3.5 px-4 pb-9 pt-10 text-[13px] leading-relaxed sm:px-8">
            <BrandMark size="sm" />
            <p>판정은 참고용이에요. 최종 자격은 공고 기관의 서류 심사로 확정돼요. 판정에 입력한 정보는 저장하지 않고, 로그인해 저장한 내 조건만 암호화해 보관해요.</p>
            <p>
              신청은 공식 사이트에서:{" "}
              {OFFICIAL.map((o, i) => (
                <span key={o.href}>
                  {i > 0 && " · "}
                  <a href={o.href} target="_blank" rel="noreferrer" className="text-[#E4D9D2] underline-offset-2 hover:underline">{o.label}</a>
                </span>
              ))}
            </p>
            <div className="flex flex-wrap gap-x-5 gap-y-2 border-t border-[#2A221E] pt-3.5">
              <Link href="/about" className="text-[#E4D9D2] hover:text-white">서비스 소개</Link>
              <Link href="/terms" className="text-[#E4D9D2] hover:text-white">이용약관</Link>
              <Link href="/privacy" className="font-bold text-white">개인정보처리방침</Link>
            </div>
          </div>
        </footer>
      </body>
    </html>
  );
}
