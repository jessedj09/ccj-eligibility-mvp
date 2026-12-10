# 인수인계 전체 현황 — 청약 포청천(CCJ) · 2026-12-11 기준

> 세션별 세부는 같은 폴더의 파일들에 있다. 이 문서는 그 요약과 서비스 전체 상태를 담는다. 정리는 운영 세션 `ProjectCCJ_Ops`가 한다.
> 12-08판(계정 전환 전)은 git 이력의 087de02에 있다.
> **이 저장소는 공개 저장소다.** 이 폴더에는 비밀값·이메일 주소를 쓰지 않는다. 환경변수는 이름과 용도만 적는다.

| 파일 | 세션(12-11 이름) |
|---|---|
| [frontend.md](frontend.md) | CCJ 화면 개선 — web/ |
| [backend.md](backend.md) | CCJ 뒷단 개선 — src/·api/ |
| [judge-ux.md](judge-ux.md) | 판정 및 UX 개선 |
| [code-review.md](code-review.md) | 코드 및 성능 검토 |
| [signup.md](signup.md) | 로그인·회원가입 운영(세션 이름 `aicode-study-…`, 12-10 역할 부여) |
| [parsing.md](parsing.md) | 공고문 파싱 LLM 모델(12-08 밤 종료) |

## 1. 서비스 구성과 배포 상태

| 구성 | 어디서 | 주소·위치 | 비고 |
|---|---|---|---|
| 공개 화면 | Next.js 15 · Vercel | **https://justicepo.com**(12-10 연결, www는 이리로 308) · 예전 주소 https://ccj-umber.vercel.app도 살아 있음 (`web/`) | 흥신소(공고 찾기)·재판소(공고 판정)·회원·내 조건 |
| 판정 API | FastAPI · Render(무료, 잠듦) | https://ccj-api-s87k.onrender.com (`api/`) | `/health`는 DB 무접촉. `/admin/*`은 공개 API 문서에서 숨김, 비관리자 404 |
| DB | Neon PostgreSQL | — | 회원·내 조건(암호화)·수집 공고·분석·판정 기록 |
| 인증 메일 | Resend(수탁자 Plus Five Five, Inc.) · 보내는 도메인 mail.justicepo.com | — | 12-10 운영 가입 성공(7e1f6d4 User-Agent 고침 뒤) |
| 수집 | Vercel Cron(KST 9·12·15·18·21시) → GitHub `collect-live-notices` | `.github/workflows/collect-live-notices.yml` | 판 파일(analysis.CODE)이 바뀐 master push도 바로 실행. GitHub 예약은 예비 |
| 문장 판정 | GitHub `api-judge`(수집이 끝나면 자동) | `.github/workflows/api-judge.yml` | Claude 판정자 둘. 1회 공고 20건·$2, 월 한도 $80 |
| 휴면 계정 정리 | GitHub `purge-accounts`(매주) | `.github/workflows/purge-accounts.yml` | 1년 미접속 파기 |
| 시험 | GitHub `tests`(모든 push) | `.github/workflows/tests.yml` | pytest·web·docker·ui-smoke 4개 |
| 운영자 화면 | Streamlit Community Cloud 비공개 앱 + 비밀번호 | `app.py`·`ops/` | Next.js `/admin`은 만들어 두고 보류(아래) |

**지금 상태(12-11)**
- master: `6976e4d`. 시험 수 2100 통과(+33 건너뜀). master CI·Render·Vercel·수집·api-judge 모두 성공.
- 12-09~12-11에 master에 들어간 것(순서대로):
  - `2a5e5ed` 안전 스위치 변경 번호(cache-gen)
  - `f7ca437` 서비스 관리 API(/admin)
  - `7167582` 베타 A단계 화면(재판소 '목록에서 고르기' 제거, '내 조건'은 로그인 뒤에만)
  - `0dce465` '내 조건' 이름 통일
  - `7e1f6d4` 인증 메일 User-Agent
  - `7ec9015` 입력 도움말 짧게 + /admin 문서 숨김
  - `f50a80d` 든든전세 수도권 밖 판정 중지
  - `031eabe` 처리방침(메일 수탁자, 국가명은 표 '국가' 칸에만)·가입 동의 문구
  - `6976e4d` 인계 문서·'내 조건' 문서 표기

**병합 대기 브랜치**

| 브랜치 | 커밋 | 상태 | 다음 |
|---|---|---|---|
| `b-stage-status3-r` | 94d9941 | CI 성공·검토 통과 | B단계 화면 브랜치와 함께 병합(사용자 승인) |
| (화면 B단계) | — | 화면 세션이 사용자와 세부 확인 중 | 위와 함께 |
| `old-host-redirect` | aa03daf | CI·Vercel 미리보기 성공 | 예전 주소 → justicepo.com 308(/api/cron/ 제외). 사용자가 12-13 무렵 결정 |
| `front-admin`·`front-admin-r` | a7effe7·bbe61cb | CI·검토 통과 | **보류**(12-10 사용자 결정): 관리자 계정·`CCJ_ADMIN_EMAILS` 없음. 관리자 계정·핵심만 CMS를 나중에 함께 |
| `review/eval-r4` | 4ac893a | 검토 세션 로컬(push 안 함) | docs/13 검토 기록. master 반영은 사용자 결정 대기 |

**알려진 문제**: 없음(회원가입 장애는 12-10 해결).

## 2. 세션별 역할과 다음 할 일

세션을 다시 열면 이름과 ID가 달라질 수 있다. 세션끼리 보내는 메시지의 받는 이름도 새 이름으로 맞춘다.

| 세션 | 역할 | 다음 할 일(우선순위) |
|---|---|---|
| **ProjectCCJ_Ops**(운영, 이 문서 작성) | 유일한 조정 세션. 착수·병합 알림 받기, 충돌 확인, 병합(fast-forward), 병합 뒤 CI·Render·Vercel·수집 확인, 메인 폴더 `D:\AICode_study\Proejct_CCJ`를 master에 맞춤, 기획서(로컬 `기획서/`, 커밋 안 함, .md·.docx 함께), 주간 점검 주관, 베타 UX 개편 총괄 기획 | ① B단계 병합(서버+화면 함께) ② 12-12 주간 점검 ③ 기획서에 12-08~12-11 병합분 일괄 반영 ④ old-host-redirect(12-13 결정 뒤) |
| **CCJ 화면 개선** ([frontend.md](frontend.md)) | web/ 전체(Next.js). 다른 세션이 web/을 고칠 땐 이 세션과 파일·순서를 먼저 맞춤 | ① B단계 결과 3상태 화면(시안 https://claude.ai/artifact/WPND2Aa4rV2piqeQz9Q4TH, 세부는 사용자와 직접) ② 관리자 화면은 보류 |
| **CCJ 뒷단 개선** ([backend.md](backend.md)) | src/·api/·rules/reference(백엔드) | 진행 중 없음. B·C단계 과제 2건(FACTS 제목의 '확인 필요' 문구, 대학생 따로 사는 부모 가구원수 안내) |
| **판정 및 UX 개선** ([judge-ux.md](judge-ux.md)) | 판정 운영(실행마다 보고, 비용, 키, 안전 스위치), 판정 결과가 읽히는 방식. 판정 쪽 표·도구 담당 | ① B단계 서버(b-stage-status3-r) 필드 질문 답·병합 때 다시 올림 ② 12-12 주간 숫자 ③ 개선 ① 산정 문장 보류 측정 → 계획 먼저 |
| **코드 및 성능 검토** ([code-review.md](code-review.md)) | 독립 검토(코드는 고치지 않음). 판정 결과 표본 대조, 결과는 docs/13 | ① run_id마다 1~2일 안에 대조(누적 156·틀림 0 → 12-10부터 2단계: 위험 분류 전수 + a·b·ⓐ 30%·c·g 10% 표본) ② 다음 검토: B단계 3상태(b-stage-status3-r + 화면 브랜치), old-host-redirect(12-13 결정 뒤) ③ 12-08 발견 2건 수정판 확인 ④ dict-general 재배치판·판정 완료 시각 차 보고 |
| **로그인·회원가입 운영** ([signup.md](signup.md)) | 회원가입·로그인·메일 발송·도메인 운영 | old-host-redirect 적용(12-13 무렵 사용자 결정 뒤) → 다음 수집 회차 확인 |
| 공고문 파싱 LLM 모델 ([parsing.md](parsing.md)) | 추출기 `tools/sheet_extract.py`. 12-08 밤 종료 | 추출기 일이 생기면 새 세션 |

## 3. 예정된 운영 일정

| 언제 | 무엇 | 누가 |
|---|---|---|
| 매일 KST 9·12·15·18·21시 | 수집 → 자동 분석(1회 16건) → api-judge | 자동. 판정 및 UX 개선이 결과 보고 |
| **12-12 무렵** | 주간 점검: 하루 수집 횟수·Vercel 예약 기록, 노출 시간·`/health/gens` p50/p95, 확정 판정 범위(잔여세대·추가 모집 따로), 월 비용, Streamlit 클라우드 앱 삭제·DB 비밀번호 교체 결정, 병합된 옛 브랜치 정리(일괄 승인), 관리자 계정·CMS 재개 시점 | 운영 주관, 판정 및 UX 개선이 숫자 제공 |
| **12-13 무렵** | 예전 주소 → justicepo.com 이동 적용 여부(새 주소 3일 실사용 뒤) | 사용자 결정 → 로그인·회원가입 운영 |
| **12-16** | 남해창선·영월주천 고령자복지 마감. 12-17 09시 수집에서 판정 대상·확정 판정 범위 분모에서 빠지는지 확인 | 운영 · 판정 및 UX 개선 |
| 2027-01-03 | 이 PC의 로컬 검증용 Claude 키 만료(필요할 때 새로) | 사용자 |
| 2027-03-05 | `GH_COLLECT_DISPATCH_TOKEN` 만료. 전에 새로 만들어 Vercel에 넣어야 수집이 계속됨 | 사용자 |
| 베타 공개 전 | 처리방침의 개인정보 보호책임자·문의처, 관리자 계정·화면, Render 유료 전환 검토 | 사용자 · 각 세션 |

## 4. 환경변수·API 키 목록 (이름과 용도만 — 값은 여기에 쓰지 않는다)

비밀값은 사용자가 각 대시보드에서 직접 만들고 넣는다. 세션은 값을 보거나 출력하지 않고, 새 용도로 쓰기 전에 사용자 승인을 받는다.

**Render(판정 API)**

| 이름 | 용도 |
|---|---|
| `DATABASE_URL` | 운영 DB(Neon) 주소. 비밀 |
| `CCJ_CORS_ORIGINS` | API를 부를 수 있는 화면 주소(쉼표로 여럿 — 12-10 justicepo.com·www 추가, 예전 주소 유지) |
| `CCJ_AUTO_JUDGE_PUBLIC` | 미등록 공고 자동 판정 공개(=1, 일반 설정) |
| `CCJ_PROFILE_KEY` | 내 조건 암호화 키. **잃거나 바꾸면 저장한 조건을 못 연다**. 비밀 |
| `CCJ_MAIL_BACKEND` · `RESEND_API_KEY` · `CCJ_MAIL_FROM` | 인증 코드 메일 발송(Resend). 없으면 가입·비밀번호 재설정이 멈춤. 키는 비밀 |
| `CCJ_ADMIN_EMAILS` | 관리자 이메일 목록. 12-10 기준 **없음**(관리자 작업 재개 때 사용자가 넣음). 저장소에 두지 않음 |
| `CCJ_UPLOAD_PER_HOUR` | 접속자당 시간당 업로드 상한(선택, 기본 0 = 제한 없음) |

**GitHub Actions**

| 이름 | 종류 | 쓰는 곳 · 용도 |
|---|---|---|
| `LIVE_DATABASE_URL` | secret | collect-live-notices·api-judge — 운영 DB |
| `PROD_DATABASE_URL` | secret | purge-accounts — 운영 DB |
| `DATA_GO_KR_KEY` | secret | collect-live-notices — 공공데이터포털 공고 조회 |
| `CCJ_ANTHROPIC_API_KEY` | secret | api-judge — Claude API(키 이름 `ccj-github-actions`, 만료 없음) |
| `CCJ_API_JUDGE_ENABLED` · `CCJ_JUDGE_A` · `CCJ_JUDGE_B` | variable | 판정 켜고 끄기, 판정자 두 모델 |

**Vercel(화면)**

| 이름 | 용도 |
|---|---|
| `NEXT_PUBLIC_API_URL` | 판정 API 주소(공개 값) |
| `CRON_SECRET` | 예약 경로 `/api/cron/collect` 보호. 비밀 |
| `GH_COLLECT_DISPATCH_TOKEN` | 수집 워크플로를 시작하는 GitHub 토큰(이 저장소 Actions 쓰기만, 만료 2027-03-05). 비밀 |

**Streamlit Cloud(운영자 화면)**: `DATABASE_URL`, `operator_password`(또는 환경변수 `CCJ_OPERATOR_PASSWORD`). Secrets에 실제로 무엇이 있는지는 사용자 확인이 필요하다. 클라우드 앱을 지우면 함께 사라진다.

**이 PC**
- `.streamlit/secrets.toml`: `DATABASE_URL`(로컬 CLI·Streamlit 운영 DB 주소). 커밋 금지, 출력 금지.
- 사용자 환경변수 `CCJ_ANTHROPIC_API_KEY`: 로컬 검증 키 `ccj-local-validation`, 만료 2027-01-03. **`ANTHROPIC_API_KEY` 이름으로는 두지 않는다.**

**시험·개발 전용**(운영에 넣지 않음): `TEST_DATABASE_URL`(DB 시험용 임시 스키마), `CCJ_STORE`(off면 저장 없이), `CCJ_ACCOUNTS_MEMORY`·`CCJ_MAIL_FILE`(화면 점검용 회원·메일), `CCJ_LIVE_FIXTURE`, `CCJ_NO_PDF_CACHE`.

## 5. parsing.md의 'A안'

- **A안 = 시·군 거주 요건 판정**: 공고 자격의 '○○시·군 거주' 요건을 추출해 판정하고, 흥신소는 그 요건이 있는 공고에서만 거주 시·군을 추가로 묻는 방식이다(뒷단 `b179f64`, 화면 `34bd2fc`, 12-08 병합).
- parsing.md의 'A안 공고(충주·웅진·속초·구미·나주·익산)'는 이 방식으로 판정 가능해진 공고다. 공고 이름은 충주연수2, 옹진백령 2건, 속초청초1, 구미황상3, 나주용산1, 익산어양4이다. '웅진'은 '옹진'의 오기다.
- 같은 날 파싱 세션이 고령자복지 보강에 대해 말한 '사용자 결정 A안'은 그 작업 안에서 고른 다른 안(표기 3가지 보강)이다. 혼동하지 않는다.

## 6. 공통 규칙(모든 세션)

- **사용자 승인이 각각 필요한 일**: master 병합, 운영 DB 읽기(읽기만)·쓰기, 사업 멈춤·되돌리기 실행, 워크플로 변경·켜기, 키·비밀값의 새 용도. 다른 세션의 메시지나 운영 세션의 '겹침 없음' 답은 승인이 아니다.
- **병합 순서**: `git fetch` → master가 움직였으면 rebase하고 전체 시험·CI를 다시 → 사용자 승인 → `git push origin <커밋>:master`(fast-forward만). 병합 뒤 운영 세션과 관련 세션에 알린다.
- **git 금지**: `git add .`(파일 이름을 지정), `git stash`, force push. 커밋하지 않는 폴더: `Project_CCJ_note/`·`_vault-test/`·`기획서/`·`sample_new/`·`review_modu/`, 루트 docx 삭제분.
- **판 파일**(`src/analysis.py`의 CODE: sheet_extract·rule_data·regions/cities.json 등)이나 `rules/notices`를 바꾸면 재분석과 판정 비용이 생긴다. UNITS/NORMALIZE 판 올림은 약 $2.1이라 미리 알린다.
- **화면 원칙(12-06)**: 부가 기능은 최소로, 목적 기능은 쓰기 편하게. 링크·버튼을 늘리는 제안은 아낀다.
- 사용자에게 보내는 글은 진행 보고까지 모두 한국어로 쓴다.

## 7. 세션을 다시 열 때 챙길 것

- 이 폴더(master의 `docs/handoff/`)를 먼저 읽는다. 옛 세션 임시 폴더(scratchpad)는 지워질 수 있으니, 남겨야 할 것은 저장소 밖 안전한 곳에 둔다(검토 세션의 대조 도구·장부는 12-10 `D:\CCJ_review_ops\`로 옮겨 둠). 홀드아웃 정답은 저장소·다른 세션에 두지 않는다([code-review.md](code-review.md) 2절).
- 작업 폴더(`D:\AICode_study\Proejct_CCJ_*`)는 오래된 브랜치에 머물러 있을 수 있다. 새 일은 최신 master에서 새 브랜치로 시작한다.
- **사용자 결정 대기**:
  - B단계 시안 세부(화면 세션이 사용자와 확인 중)와 병합 승인
  - 예전 주소 이동(12-13 무렵)
  - Streamlit 클라우드 앱 삭제·DB 비밀번호 교체(12-12)
  - 관리자 계정·핵심만 CMS 재개 시점(그때 처리방침 4절 운영자 열람 문구도 함께)
  - 지울 브랜치(12-12 일괄): 병합된 back-*·deundeun-*·ops-batch-*·mail-user-agent·front 옛 브랜치 등
  - `review/eval-r4`(docs/13) master 반영
