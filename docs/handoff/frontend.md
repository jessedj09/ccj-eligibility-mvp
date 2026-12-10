# 화면(web/) 인계 — 'CCJ 화면 개선' 세션 (2026-12-11)

## 1. 역할
- 청약 포청천 공개 화면 web/(Next.js 15, Vercel) 담당. 판정 로직은 API(FastAPI, Render)에만 있고 화면은 서버 양식·응답대로 그린다. 입력 항목 추가·변경은 src/form_spec.py(뒷단 몫).
- 작업 폴더 D:/AICode_study/Proejct_CCJ_front(worktree), 과제마다 새 브랜치 front-*. 다른 세션이 web/을 고칠 때는 시작 전에 이 세션과 파일·순서를 맞춘다. web/vercel.json은 로그인·회원가입 세션의 old-host-redirect가 맡는다(고칠 일이 생기면 운영에 먼저). 사용자에게는 한국어로 쓴다.

## 2. 진행 중 작업
- B단계 흥신소 결과 3상태 화면 — 브랜치 front-b3(서버 쪽 b-stage-status3-r 94d9941 위, 아직 커밋 안 함). 바꾸는 파일: web/src/lib/api.ts(3상태 타입), web/src/components/FindList.tsx(탭·새 카드), web/src/app/find/page.tsx(찾은 뒤 입력칸 접기), e2e find-main·find-keep 등 고칠 예정.
  - 시안 https://claude.ai/artifact/WPND2Aa4rV2piqeQz9Q4TH. 필드 계약은 '판정 및 UX 개선'(status3·hint·hint_text·next_action·check_rank, 응답 status3_labels/order/counts/hint_count/keys·unjudged_count).
  - 병합은 서버·화면 브랜치를 함께, 둘 다 CI·검토 통과 뒤 운영이 사용자 승인을 받는다. master가 움직였으면 서버 브랜치가 먼저 master 위로 옮기고 front-b3를 그 위로 다시 올린다.
- 보류(12-10 사용자 결정): /admin '서비스 관리' front-admin(a7effe7)·front-admin-r(bbe61cb, 7ec9015 위, CI 성공·검토 통과). 운영 Render에 CCJ_ADMIN_EMAILS·관리자 계정이 없고, 관리자 계정·관리자 메뉴(회원 관리 등 핵심만)는 나중에 사용자와 함께 정한다. 다시 시작할 때 그때 master 위로 cherry-pick.
- 끝남: '내 조건' 이름 통일 0dce465, 처리방침·가입 동의 문구(메일 수탁자 Resend, 국가명은 표 '국가' 칸에만) 031eabe — 둘 다 master.

## 3. 확정된 결정(사용자)과 이유
- 화면 원칙(12-06): 서브기능 최소화, 목적 기능 사용성 집중(액션이 많으면 헷갈림). 흥신소 '자세히'·'분석 요청'은 뺐다.
- B단계(12-10·12-11): 상태 3개 지원 가능/확인 필요/지원 어려움. 예비 '지원 가능'은 '확인 필요' 맨 위 + "최근 같은 사업 공고 기준 조건 충족" 표시(청년매입임대 제외). 추가 질문은 보류 공고만 최대 2개, '확인 필요' 탭 안. 찾은 뒤 입력칸은 '내 조건 한 줄 + 조건 수정'으로 접는다. 처음 열 탭은 공고 있는 첫 칸. '공고문 올리면 바로 확정' 단추는 없애고 다음 할 일 문구를 재판소 글자 링크로.
- 흥신소 조회 유지는 sessionStorage 'ccj.find/1'(같은 탭만 — 공용 PC 보호). localStorage는 사용자에게 위험 설명 후 결정.
- 날짜 칸: 숫자 8자리 한 칸(DateText.tsx), 보내는 값 YYYY-MM-DD. 거주 시·군은 추가 질문에서만.

## 4. 남은 할 일(우선순위순)
1. B단계 화면 마무리 → 시험(PC·휴대폰) → 검토('코드 및 성능 검토') → 운영에 알림.
2. 추가 확인(FACTS) 제목의 '확인 필요' 말 겹침 정리 — 문구는 src/form_spec.py FACTS_TITLE_ALL(뒷단·판정 세션과 맞춤).
3. /admin 재개(사용자가 꺼낼 때), 회원 목록 탭은 /privacy 운영자 열람 문구 배포 뒤. C단계(입력 단순화 — 대학생 부모 가구원 안내 등)는 운영 지시 뒤.
4. 백로그(사용자가 꺼낼 때): What-if 위치, /find/all 기본 보기 0건, 메뉴 이름·첫 화면.

## 5. 주의사항
- 병합은 매번 사용자 승인. `git fetch` → rebase → 시험·CI 다시 → `git push origin <sha>:master`(fast-forward만). git add .·git stash 금지(파일 이름 지정).
- 시험: `cd web && npx tsc --noEmit && npm run lint && npx playwright test`. 먼저 `netstat -ano | grep -E ":(8765|3100) .*LISTEN"`로 포트 확인. 브랜치를 바꾼 뒤 tsc가 .next/types의 옛 파일로 실패하면 web/.next/types를 지운다.
- 배포 확인: Vercel status, Render 'master - ccj-api', /health, master CI 4개. 운영 화면은 조회만.
- 운영 DB 쓰기·워크플로 변경·비밀값 사용은 각각 사용자 승인. src/analysis.py CODE·rules/는 손대지 않는다.
- 알림 대상: ProjectCCJ_Ops, CCJ 뒷단 개선, 판정 및 UX 개선, 검토는 코드 및 성능 검토.
