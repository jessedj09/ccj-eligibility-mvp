# 인계: 'CCJ 뒷단 개선' 세션 (2026-12-11 기준, master 6976e4d)

## 1. 역할
- worktree `d:\AICode_study\Proejct_CCJ_back` — 백엔드(src/·api/·rules/reference·관련 tests). web/은 'CCJ 화면 개선', 판정 운영·UX는
  '판정 및 UX 개선'(옛 2단계 API 판정자), tools/sheet_extract.py는 '공고문 파싱 LLM 모델', 메일·가입은 '로그인·회원가입 운영',
  조정·기획서·인계 커밋은 운영 세션 `ProjectCCJ_Ops`.
- 착수 전 파일 목록, 병합 전후 알림은 ProjectCCJ_Ops에. 병합 뒤 알림 대상: ProjectCCJ_Ops·CCJ 화면 개선·판정 및 UX 개선.
- 작업 폴더는 지금 master 6976e4d(detached). 새 일은 master에서 새 브랜치로.

## 2. 진행 중
- 없음. 병합 대기 건 없음.

## 3. 확정·완료(12-10)
- 서비스 관리 API master f7ca437: api/admin_api.py·tests/test_admin_api.py, src/accounts.py(is_admin_email·members), render.yaml(CCJ_ADMIN_EMAILS).
  기능 셋 — 공고 현황·사업별 자동 판정 멈춤·켜기·이용 집계+회원 목록(이메일·가입일·마지막 로그인·조건 수, 조건 내용 없음).
  관리자 = 회원 중 Render 환경변수 CCJ_ADMIN_EMAILS(저장소에 이메일 안 둠). 비관리자는 모든 /admin 404, 로그엔 회원 id만.
- 베타 UX A단계(뒷단 몫) master 7ec9015: src/form_spec.py 도움말 한 줄(≤50자, 시험 test_help_is_one_short_line)·나머지는 detail('자세히').
  판정자 입력(judge_context.basis)이 읽는 HOUSEHOLD_HELP·OWNERSHIP_EXCEPTIONS·ASSET_EXCLUSIONS는 그대로(판정 입력 불변).
  도움말에 결과 상태 이름('확인 필요' 등) 넣지 않음(화면 B단계 전 어긋남 방지, 사용자 선택).
- 같은 커밋: /admin을 공개 /openapi.json·/docs에서 숨김(APIRouter include_in_schema=False). 운영 반영 확인(/admin 경로 0개).
- 시험 수: 7ec9015 때 2082 통과·33 건너뜀. 지금 master CLAUDE.md는 2100 통과·33 건너뜀(이후 다른 세션 병합 반영).

## 4. 남은 할 일
1. 사용자 몫: Render에 CCJ_ADMIN_EMAILS 넣고 그 이메일로 가입(메일 발송은 7e1f6d4로 고쳐짐). 관리자 전용 계정 권장.
2. 미룬 과제(화면 B·C단계와 함께): 대학생은 따로 사는 부모도 가구원수에 넣는다는 안내, FACTS 제목(FACTS_TITLE_ALL·form_for)에 남은 '확인 필요' 문구.
3. 12-12 정리 목록(운영 세션): 쓰지 않는 브랜치 back-help-admin·back-beta-help(-r·-r2)·back-admin-hide(-r·-r2)·back-admin(-r).
4. 사용자 결정 대기: `back-preview-region` 삭제, Streamlit Cloud 앱 삭제·DB 비밀번호 교체, 관리자 감사 기록 보관(지금 Render 로그 한 줄).
5. 재분석 확인: 영구임대 6·공공임대 2 확정 여부(docs/15 5절, 공개 API /find로 — DB 읽지 않고).

## 5. 주의
- 운영 DB: 읽기 전 사용자 승인, 읽기만. 주소는 Proejct_CCJ/.streamlit/secrets.toml DATABASE_URL — 값 출력 금지. 시험은 conftest가 NullStore.
- 승인 필요: master 병합, 워크플로 변경·켜기, 운영 DB 읽기·쓰기, 비밀값 새 용도. 다른 세션이 받은 승인은 이 세션 승인이 아님.
  API 키 출력 금지, PC에 ANTHROPIC_API_KEY 두지 않음. 저장소는 공개 — 비밀값·관리자 이메일 넣지 않음, 이메일 로그 금지.
- git: add . 금지(파일 이름 지정), stash 금지, force push 금지(다시 올린 브랜치는 새 이름). 병합 = fetch → rebase·전체 시험 → 사용자 승인 → `git push origin <커밋>:master`(ff만) → 배포 확인 → 알림.
- 판 파일(analysis.CODE: regions.json·cities.json·sheet_extract·src/extra_facts.py 등)·rules/notices를 바꾸면 재분석·판정자 비용. UNITS/NORMALIZE 올림은 약 $2.1 — 미리 알림.
- 배포 확인: master CI 4개(pytest·web·ui-smoke·docker), Render /health·/form·/openapi.json, Vercel. 환경변수는 사용자가 Render 대시보드에서 직접.
- 이 파일은 커밋하지 않음 — 운영 세션이 모아 커밋.
