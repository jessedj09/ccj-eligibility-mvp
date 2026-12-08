# 인계: 'CCJ 뒷단 개선' 세션 (2026-12-08 기준)

## 1. 역할
- worktree `d:\AICode_study\Proejct_CCJ_back` — 백엔드(src/·api/·rules/reference·관련 tests). web/은 'CCJ 화면 개선', 판정자(api_judge·judge_rounds·store.py 판정 부분)는
  '2단계 API 판정자', tools/sheet_extract.py는 '공고문 파싱 LLM 모델', 조정·기획서·인계 커밋은 운영 세션 `ProjectCCJ_Ops`(옛 ProjectCCJ_work).
- 착수 전 파일 목록, 병합 전후 알림은 ProjectCCJ_Ops에. 병합 뒤 알림 대상: ProjectCCJ_Ops·CCJ 화면 개선·2단계 API 판정자.

## 2. 진행 중
- `back-admin` 9778683(master 647f5fe 위, 원격 push, 브랜치 CI 4개 성공, **병합 전**) — 서비스 관리 API: api/admin_api.py·tests/test_admin_api.py(새),
  src/accounts.py(is_admin_email·members), api/main.py(include_router 2줄), render.yaml(CCJ_ADMIN_EMAILS), docs/11 4절, CLAUDE.md 한 줄. 로컬 pytest 2068 통과·25 건너뜀.
- 병합 순서: 2단계 `cache-gen`(api/main.py·CLAUDE.md 겹침)이 먼저 → 그 위로 rebase → 전체 pytest 실측으로 CLAUDE.md 시험 수 갱신 → 사용자 승인 → fast-forward.
  병합 뒤 화면 세션이 /admin 화면 시작(약속한 API 형식은 admin_api.py 첫 docstring).
- 이 파일(docs/handoff/backend.md)은 커밋하지 않음 — 운영 세션이 모아 커밋.

## 3. 확정된 결정
- A안 시·군 거주 요건 master b179f64(12-08): regions.json은 '전남광주통합특별시' 하나(옛 이름은 aliases), residence_city는 흥신소 추가 질문에서만, NO_STALE_BEFORE 그대로.
- 서비스 관리(12-08): 기능 셋만 — 공고 현황·사업별 자동 판정 멈춤·켜기·이용 집계+회원 목록(이메일·가입일·마지막 로그인·조건 수, 조건 내용 없음).
  관리자 = 회원 중 Render 환경변수 CCJ_ADMIN_EMAILS(DB 역할 칸 없음, 저장소에 이메일 안 둠). 메일 단계 인증 없이 로그인만으로(사용자 선택).
  비관리자는 모든 /admin 404, 로그엔 회원 id만. 예비 재개·판정자 되돌리기·작업 대기열은 CLI 유지. 관리자 전용 계정을 새로 만들기 권장(답 대기).
- 고령자복지 2건 추출 보강은 파싱 세션 담당(parse-elderly-notation). 옛 원격 브랜치 8개 삭제 완료.

## 4. 남은 할 일(우선순위)
1. **회원가입 불가**: 운영 메일 발송 미설정 — 원인은 Render에 CCJ_MAIL_BACKEND·RESEND_API_KEY·CCJ_MAIL_FROM이 없음(㉠) 또는 Resend 도메인 인증 전 제한(㉡).
   사용자 확인 대기 → 해결책 (가) 도메인 구매+Resend 인증(권장) / (나) 서비스 전용 Gmail SMTP(코드 추가) / (다) 임시로 관리자만 Resend 가입 주소로 가입.
   함께 제안(승인 대기): 발송 실패 이유 로그(주소 제외)·실패 시 저장한 코드 삭제(1분 재시도 막힘 해소)·/health에 메일 켜짐 여부.
2. back-admin 병합(위 2절 순서).
3. 재분석 확인: 12-08 09:00 수집 뒤 영구임대 6·공공임대 2가 확정되는지(docs/15 5절, 공개 API /find로 — DB 읽지 않고).
4. 사용자 결정 대기: `back-preview-region`(master에 들어간 묶음 G) 삭제, Streamlit Cloud 앱 삭제·DB 비밀번호 교체(운영 세션 12-12 점검 목록).
5. 관리자 감사 기록이 Render 로그 한 줄뿐(보관 짧음) — 필요하면 표로.

## 5. 주의
- 운영 DB: 읽기 전 사용자 승인, 읽기만. 주소는 Proejct_CCJ/.streamlit/secrets.toml DATABASE_URL — 값 출력 금지. 시험은 conftest가 NullStore.
- 승인 필요: master 병합, 워크플로 변경·켜기, 운영 DB 읽기·쓰기, 비밀값 새 용도. API 키 출력 금지, PC에 ANTHROPIC_API_KEY 두지 않음.
- git: add . 금지(파일 이름 지정), stash 금지, force push 금지(다시 올린 브랜치는 새 이름). 병합 = fetch → rebase·전체 시험 → `git push origin <커밋>:master`.
- 판 파일(analysis.CODE: regions.json·cities.json·sheet_extract 등)·rules/notices를 바꾸면 재분석·판정자 비용. UNITS/NORMALIZE 올림은 약 $2.1 — 미리 알림.
- 배포 확인: master CI, Render /health·/match/form, Vercel. 환경변수(CCJ_ADMIN_EMAILS·메일 3개)는 사용자가 Render 대시보드에서 직접.
- 처리방침 운영자 열람 문구(운영 세션→화면 세션)가 회원 목록 탭 배포 전에 들어가야 함. 12-12 무렵 운영 세션과 수집 일주일 점검.
