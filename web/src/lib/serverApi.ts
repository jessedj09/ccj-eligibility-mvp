// 서버에서만 쓰는 판정 API 주소·로그인 쿠키 이름 — 회원 중계(/api/account)와 서비스 관리(/admin) 서버 화면이 같이 쓴다.
export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
export const SESSION_COOKIE = "ccj_session";
