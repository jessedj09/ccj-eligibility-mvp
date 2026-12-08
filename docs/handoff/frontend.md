# 화면(web/) 인계 — 'CCJ 화면 개선' 세션 (2026-12-08)

## 1. 역할
- 청약 포청천 공개 화면 web/(Next.js 15, Vercel https://ccj-umber.vercel.app) 담당. 판정 로직은 API(FastAPI, Render)에만 있고 화면은 서버 양식대로 그린다. 입력 항목 추가·변경은 src/form_spec.py(뒷단 몫).
- 작업 폴더 D:/AICode_study/Proejct_CCJ_front(worktree), 과제마다 새 브랜치 front-*. 다른 세션이 web/을 고칠 때는 시작 전에 이 세션과 파일·순서를 맞춘다. 사용자에게는 한국어로 쓴다.

## 2. 진행 중 작업
- 병합 안 된 변경 없음. master = 647f5fe. 작업 폴더는 front-date-text(=647f5fe), 커밋 안 된 변경 없음.
- 원격의 front-city-form·front-find-actions·front-find-keep은 다른 브랜치로 대체돼 쓰지 않는다(지울지는 사용자 확인). 빈 폴더 D:/AICode_study/Proejct_CCJ_frontx는 잠겨 남은 것이라 지워도 된다.

## 3. 확정된 결정(사용자)과 이유
- 화면 원칙(12-06): 서브기능은 최소화하고 목적 기능의 사용성에 집중한다. 액션이 많으면 사용자가 헷갈리기 때문. 그래서 흥신소 '자세히' 링크와 '분석 요청' 버튼을 뺐고, /find/all은 주소로만 들어간다.
- 흥신소 조회 유지: sessionStorage 'ccj.find/1'(같은 탭만 — 공용 PC에서 다음 사람에게 남지 않게). 결과는 보관하지 않고 돌아오면 다시 찾는다. '입력 지우기' 버튼은 없다. localStorage를 쓰려면 사용자에게 위험을 설명하고 결정을 받는다.
- 재판소 '흥신소 결과로 돌아가기' 링크는 이 탭에 조회가 있을 때만 보인다. 새 탭·받은 주소에서는 빈 화면으로 이어지기 때문.
- 거주 시·군(A안): 추가 질문에서만 묻고(ask_only), 시·도별로 좁혀 시·도 이름을 뗀 채 보인다. 거주지를 바꾸면 비우고, 옛 지역 이름은 region_aliases로 새 이름으로 바꾼다. 운영에서는 시·군을 읽는 공고가 아직 적어 드물게 나온다(예상 동작).
- 날짜 칸: 숫자 8자리 한 칸(web/src/components/DateText.tsx). 휴대폰 달력은 이번 달부터 떠서 불편하고, GOV.UK·USWDS도 직접 입력을 권하며, 한국은 연·월·일 순서라 한 칸이 익숙하다. 생년월일·혼인신고일·자녀·졸업일에 적용했고, /find/all 기준일과 What-if는 달력을 그대로 둔다. 보내는 값은 YYYY-MM-DD.
- 백로그(기록만, 필요할 때 사용자와 결정): What-if 위치(후보: /me, '지원 어려움' 카드), /find/all 기본 보기가 0건인 문제.

## 4. 남은 할 일(우선순위순)
1. /admin '서비스 관리' — 뒷단 back-admin이 master에 들어오면 시작한다(뒷단이 알려 줌). 사용자 결정(12-08): 관리자 로그인 시 메뉴에 표시, 탭 셋(공고 현황 / 사업별 자동 판정 멈춤·켜기 / 이용 집계+회원 목록).
   - 메뉴 표시는 GET /me의 admin으로 정한다. 관리자가 아니면 /admin/*가 404이므로 일반 없는 페이지처럼 처리하고, noindex를 단다.
   - 응답이 store=false면 안내 한 줄만 보인다(503은 POST만). 멈춤은 확인을 한 번 묻는다. web/api/account 중계의 ALLOWED에 admin/... 경로를 더한다.
   - 시험: API 환경변수 CCJ_ADMIN_EMAILS=<e2e 가입 메일>. API 약속 전문은 'CCJ 뒷단 개선'에 받는다.
2. /privacy 운영자 열람 문구 — 운영 세션이 사용자 승인을 받아 넘겨준다. 회원 목록 탭은 이 문구가 배포된 뒤에 배포한다.
3. 백로그는 사용자가 꺼낼 때 한다.

## 5. 주의사항
- 병합은 매번 사용자 승인을 받는다. `git fetch` → master가 움직였으면 rebase하고 시험·CI를 다시 → `git push origin <sha>:master`(fast-forward만, force 금지). git add .와 git stash는 쓰지 않는다(파일 이름 지정). Project_CCJ_note/·_vault-test/·기획서/·sample_new/·review_modu/는 커밋하지 않는다.
- 시험: `cd web && npx tsc --noEmit && npm run lint && npx playwright test`(PC·휴대폰 둘 다). 먼저 `netstat -ano | grep -E ":(8765|3100) .*LISTEN"`로 포트를 본다. 다른 세션의 서버가 떠 있으면 그 서버를 재사용해 시험이 줄줄이 실패하므로, 그 세션에 꺼 달라고 한다.
- 배포 확인(병합 뒤): Vercel status, Render deployment 'master - ccj-api', https://ccj-api-s87k.onrender.com/health, master CI(tests.yml 4개). 운영 화면은 조회만 한다(가입·업로드 금지).
- 운영 DB(Neon) 쓰기, 워크플로 변경, 비밀값 사용은 각각 사용자 승인을 받는다. 비밀값은 출력하지 않는다. src/analysis.py의 CODE와 rules/는 손대지 않는다.
- 병합 알림 대상: ProjectCCJ_Ops(운영), CCJ 뒷단 개선, 판정 및 UX 개선(옛 '2단계 API 판정자'). 계정을 바꾸면 세션 이름이 달라질 수 있다.
- 예정: 12-12 무렵 사용자와 실시간 공고 일주일 점검(운영 세션 주관). 파싱 병합 뒤 재분석 중에는 흥신소 카드 일부가 이전 판으로 보일 수 있다(STALE_OK).
