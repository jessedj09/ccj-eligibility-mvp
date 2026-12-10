# 인계: 로그인·회원가입 운영 세션 (2026-12-11 기준)

## 1. 역할
- 12-10 사용자 결정으로 생긴 세션(계정 전환 때 임시로 연 운영 세션이 바뀜). 운영 조정은 ProjectCCJ_Ops가 맡는다.
- 맡는 것: 회원가입·로그인·비밀번호 재설정·인증 메일이 운영에서 제대로 도는지(src/accounts.py, src/mailer.py, api/accounts_api.py,
  web /signup·/login·/reset, docs/11-account-setup.md), 메일 도메인과 화면 주소(justicepo.com) 운영.
- 겹침: src/·api/는 'CCJ 뒷단 개선', web/은 'CCJ 화면 개선'이 담당한다. 손대기 전에 그 세션과 Ops에 알린다. 작업 폴더는 worktree `Proejct_CCJ_signup`.

## 2. 끝난 것
- **회원가입 장애 해결(12-10)**. 원인은 둘이었다. ① Render에 메일 환경변수 3개가 없었다(사용자가 넣음). ② urllib 기본 User-Agent를
  Resend 앞단 Cloudflare가 403 error 1010으로 막았다 → `src/mailer.py`에 User-Agent 지정(master `7e1f6d4`, 시험 1개). 운영 가입 성공(사용자 확인).
- **도메인 justicepo.com**(가비아에서 구매, 가비아 네임서버). DNS 레코드:
  - 메일: Resend 도메인 `mail.justicepo.com`(도쿄, Verified) — TXT `resend._domainkey.mail`(DKIM), CNAME `rsend.mail`·`send.mail`, TXT `_dmarc`(p=none).
  - 화면: 루트 A 2개(Vercel 추천 값), `www` CNAME(Vercel) → www는 justicepo.com으로 308.
- **Render**: `CCJ_MAIL_BACKEND=resend`, `RESEND_API_KEY`, `CCJ_MAIL_FROM`(표시 이름 '청약 포청천', mail.justicepo.com의 no-reply 주소).
  키는 Sending access + 이 도메인만 쓰도록 권했다(실제 권한은 사용자 확인 필요). `CCJ_CORS_ORIGINS`에 https://justicepo.com·https://www.justicepo.com 추가, 옛 주소 유지.
- **Vercel** 프로젝트 `ccj`에 justicepo.com·www 추가. 확인: HTTPS 정상, / ·/find·/login·/privacy 200, API CORS는 새·옛 주소 허용·그 밖 거부.
- Resend 보관: 메일·로그 30일(Free·Pro·Scale), 데이터 미국 저장 → 처리방침 수탁자 줄 반영(`031eabe`, Ops).

## 3. 대기
- **old-host-redirect `aa03daf`(병합 보류)**: web/vercel.json host 조건 redirect — ccj-umber.vercel.app → justicepo.com 같은 경로로 308, `/api/cron/`만 제외.
  이유: Vercel Cron은 운영 배포 주소(*.vercel.app일 수 있음)로 오고 3xx를 따라가지 않으며 로그에도 안 남는다(Vercel 문서) → 도메인 설정으로
  통째로 이동하면 수집이 조용히 멈출 수 있다. 브랜치 CI 4개·Vercel 미리보기 빌드 성공.
- 사용자가 새 주소를 3일 쓴 뒤 **12-13 무렵 결정** → master 위로 다시 올림(새 이름 브랜치)·CI → 승인 → fast-forward → 옛 주소 이동 확인 →
  다음 수집 회차에 collect-live-notices workflow_dispatch 실행 확인.
- 승인 대기(B안): 발송 실패 이유를 로그에(주소 제외), 실패 시 저장한 코드 삭제(1분 재요청 막힘 해소), /health에 메일 켜짐 여부.
- 선택: API도 api.justicepo.com으로(NEXT_PUBLIC_API_URL·CORS 함께 바꿈 — 따로 진행). 옛 브랜치 mail-user-agent(5988f21) 삭제는 12-12 정리 목록.

## 4. 주의
- 비밀값(키·DB 주소)과 회원 이메일은 출력·기록하지 않고 저장소에 쓰지 않는다. Render·Vercel 환경변수와 Resend 키는 사용자가 대시보드에서 직접 넣는다(채팅에 붙이게 하지 않음).
- Render는 Free 플랜이라 SMTP 포트가 막혀 있다(Gmail SMTP 불가). Resend 무료 한도는 팀 전체 하루 100통·월 3,000통이고, 같은 팀의 다른 도메인과 나눠 쓴다.
- 가비아 DNS: 호스트 칸엔 앞부분만, CNAME 값 끝에 점. 메일 레코드 4줄은 지우지 않는다. 운영 가입 시험은 운영 DB에 실제 회원을 만든다.
- 승인이 각각 필요: master 병합, 운영 DB 읽기·쓰기, 환경변수 변경, 키의 새 용도. git add .·stash·force push 금지.
