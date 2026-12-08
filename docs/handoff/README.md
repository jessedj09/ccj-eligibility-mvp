# 인수인계 전체 현황 — 청약 포청천(CCJ) · 2026-12-08 밤 기준

> 계정 전환 전 정리다. 세션별 세부는 같은 폴더의 파일 5개에 있고, 이 문서는 그 요약과 서비스 전체 상태를 담는다.
> 정리는 운영 세션 `ProjectCCJ_Ops`가 했다.
> **이 저장소는 공개 저장소다.** 이 폴더에는 비밀값을 쓰지 않는다. 환경변수는 이름과 용도만 적는다.

| 파일 | 세션(12-08 이름) |
|---|---|
| [frontend.md](frontend.md) | CCJ 화면 개선 — web/ |
| [backend.md](backend.md) | CCJ 뒷단 개선 — src/·api/ |
| [judge-ux.md](judge-ux.md) | 판정 및 UX 개선(옛 '2단계 API 판정자') |
| [code-review.md](code-review.md) | 코드 및 성능 검토 |
| [parsing.md](parsing.md) | 공고문 파싱 LLM 모델(12-08 밤 종료) |

## 1. 서비스 구성과 배포 상태

| 구성 | 어디서 | 주소·위치 | 비고 |
|---|---|---|---|
| 공개 화면 | Next.js 15 · Vercel | https://ccj-umber.vercel.app (`web/`) | 흥신소(공고 찾기)·재판소(공고 판정)·회원·내 조건 |
| 판정 API | FastAPI · Render 싱가포르(무료, 잠듦) | https://ccj-api-s87k.onrender.com (`api/`) | `/health`는 DB 무접촉(화면이 서버 깨우기용). `ccj-api.onrender.com`은 **다른 주소** |
| DB | Neon PostgreSQL 싱가포르 | — | 회원·내 조건(암호화)·수집 공고·분석·판정 기록 |
| 수집 | Vercel Cron(KST 9·12·15·18·21시) → GitHub `collect-live-notices` | `.github/workflows/collect-live-notices.yml` | 판 파일(analysis.CODE)이 바뀐 master push도 바로 실행. GitHub 예약(정시+30분)은 예비 |
| 문장 판정 | GitHub `api-judge`(수집이 끝나면 자동) | `.github/workflows/api-judge.yml` | Claude 판정자 둘(`api-opus-5-5-high`·`api-sonnet-5-5-high`). 1회 공고 20건·$2, 월 한도 $80 |
| 휴면 계정 정리 | GitHub `purge-accounts`(매주) | `.github/workflows/purge-accounts.yml` | 1년 미접속 파기 |
| 시험 | GitHub `tests`(모든 push) | `.github/workflows/tests.yml` | pytest·web·docker·ui-smoke 4개 |
| 운영자 화면 | Streamlit Community Cloud 비공개 앱 + 비밀번호 | `app.py`·`ops/` | 12-08 Running(사용자 확인). master push마다 다시 배포. Next.js `/admin`으로 옮기는 중 |

**지금 상태(12-08 23시 무렵)**
- master: `647f5fe`(③ 날짜 칸 직접 입력). master CI, Render, Vercel 모두 성공. `/health` ok(공고 75건).
- 12-08에 master에 들어간 것(순서대로): `d244d6d` 판정 기록 정리②, `34bd2fc` 화면 A안, `b179f64` 뒷단 A안, `e739152` 흥신소 조회 유지(②-B), `429de45` 재판소 돌아가기 링크 보완, `b47aad7` 고령자복지 표기 보강, `647f5fe` 날짜 칸.
- 마지막 수집(12-08 21:42 KST, run 48062381395): 자동 분석 12건 중 ok 9, blocked 3. 확정 판정 범위 **86%**(분석 25 / 판정 대상 29), 분석 대기 4건.
  - 남해창선·영월주천 고령자복지 2건: 둘 다 ok·partial. 예비 판정 비교는 각 120건에 놓침 0.
  - blocked 3건(익산평화·의정부우정 A-1·울산태화강변 A-2BL)은 분양 잔여세대·추가 모집이다. 12-06 결정에 따른 범위 밖 처리로, 흥신소에는 '실제 공고문 확인필요'로 보인다. 할 일 없음.
- 마지막 판정(run 48063128043): 2건 15문장, 두 판정자 모두 성공, $0.2474.

**병합 대기 브랜치**

| 브랜치 | 커밋 | 상태 | 다음 |
|---|---|---|---|
| `cache-gen` | 9f9faf8 + 2a5e5ed | CI 성공, 운영 세션 충돌 확인 끝 | **사용자 병합 승인 대기**(운영 DB에 표 1·함수 1·트리거 5 추가) → 병합 뒤 `/health/gens` 첫 응답 확인 |
| `back-admin` | 9778683 | CI 성공 | cache-gen 뒤 rebase → 시험 수 갱신 → 사용자 승인 |
| `review/eval-r4` | ecc0b6e | 로컬만(push 안 함) | docs/13 하나. 병합은 사용자 승인 |
| `handoff-docs` | (이 문서) | — | cache-gen 병합 뒤 master에 fast-forward(사용자 승인) |

**알려진 문제**
- **회원가입 불가.** 운영 메일 발송이 설정되지 않았다. 원인은 둘 중 하나다: Render에 메일 환경변수 3개가 없거나, Resend가 도메인 인증 전이라 계정 본인 주소로만 보낸다.
  해결책 후보와 함께 사용자 확인을 기다린다([backend.md](backend.md) 4절 1).

## 2. 세션별 역할과 다음 할 일

계정을 바꾸면 세션 이름과 ID가 달라질 수 있다. 세션끼리 보내는 메시지의 받는 이름도 새 이름으로 맞춘다.

| 세션 | 역할 | 다음 할 일(우선순위) |
|---|---|---|
| **ProjectCCJ_Ops**(운영, 이 문서 작성) | 조정: 착수·병합 알림 받기, 충돌 확인, 병합 뒤 CI·Render·Vercel·수집 확인, 메인 폴더 `D:\AICode_study\Proejct_CCJ`를 master에 맞춤, 기획서(로컬 `기획서/`, 커밋 안 함, .md·.docx 함께), 주간 점검 주관 | ① cache-gen 병합 뒤 확인 ② back-admin 충돌 확인 ③ 기획서에 12-08 병합분 일괄 반영(관리자 페이지는 '진행 중') ④ 처리방침 보완 문구 사용자 승인 → 화면 세션 ⑤ 12-12 주간 점검 ⑥ handoff-docs를 master에 |
| **CCJ 화면 개선** ([frontend.md](frontend.md)) | web/ 전체(Next.js). 다른 세션이 web/을 고칠 땐 이 세션과 파일·순서를 먼저 맞춤 | ① `/admin` '서비스 관리' 화면(back-admin 병합 뒤, 탭 셋) ② `/privacy` 운영자 열람 문구(회원 목록 탭보다 먼저 배포) ③ 백로그는 사용자가 꺼낼 때 |
| **CCJ 뒷단 개선** ([backend.md](backend.md)) | src/·api/·rules/reference(백엔드) | ① 회원가입 메일 문제(사용자 답 대기) ② back-admin 병합 ③ 재분석 확정 확인(공개 /find로) ④ 사용자 결정 대기 항목 정리 |
| **판정 및 UX 개선** ([judge-ux.md](judge-ux.md)) | 판정 운영(실행마다 보고, 비용, 키, 안전 스위치 측정, 비상 CLI 절차서), 판정 결과가 보이고 읽히는 방식(UX). 판정 쪽 표·도구 담당 | ① cache-gen 병합(승인 뒤) ② 판정 실행마다 보고·검토 세션에 run_id ③ 12-12 주간 숫자 ④ 개선 ① 산정 문장이 공고 전체를 보류로 붙잡는 문제 측정 → ② 3층 kind 막음 풀기 ③ 정의·산정형 새 조건(파싱과) ④ DB 비밀번호 교체 목록·API 전용 DB 계정 |
| **코드 및 성능 검토** ([code-review.md](code-review.md)) | 독립 검토(코드는 고치지 않음). 판정 결과 표본 대조, 결과는 docs/13 | ① run_id마다 1~2일 안에 대조(누적 108·틀림 0, 150까지 전수) ② 12-08 발견 2건 수정판 확인 ③ dict-general 재배치판 확인 ④ 판정 완료 시각 차 보고 |
| **공고문 파싱 LLM 모델** ([parsing.md](parsing.md)) | 추출기 `tools/sheet_extract.py`. 12-08 밤 세션 종료 | parsing.md의 '남은 확인'(두 공고 판정 가능 여부·비용)은 12-08 21:42 수집에서 이미 끝남(1절). 추출기 일이 생기면 새 세션 필요 |

## 3. 예정된 운영 일정

| 언제 | 무엇 | 누가 |
|---|---|---|
| 매일 KST 9·12·15·18·21시 | 수집 → 자동 분석(1회 16건) → api-judge | 자동. 판정 및 UX 개선이 결과 보고 |
| **12-09 09시** | 정기 수집에서 분석 대기 4건이 처리되는지, api-judge 건수·비용 확인. cache-gen이 그 전에 병합되면 판정 출력에 '노출 시간' 줄이 처음 나옴 | 판정 및 UX 개선 · 운영 |
| 12-09 이후 | cache-gen 병합(승인 뒤) → back-admin 병합 → `/admin` 화면(처리방침 문구 먼저) | 판정 및 UX 개선 → 뒷단 → 화면 |
| **12-12 무렵** | 주간 점검: 하루 수집 횟수·Vercel 예약 기록, 노출 시간·`/health/gens` p50/p95, 확정 판정 범위(잔여세대·추가 모집 따로), 월 비용, Streamlit 클라우드 앱 삭제·DB 비밀번호 교체 결정, 병합된 옛 브랜치 정리, 관리자 감사 기록 보관 방식 | 운영 주관, 판정 및 UX 개선이 숫자 제공 |
| **12-16** | 남해창선·영월주천 고령자복지 접수일·마감. 다음 수집(12-17 09시)에서 두 공고가 마감으로 바뀌어 판정 대상(접수 중·예정만)과 확정 판정 범위 분모에서 빠지는지 확인 | 운영 · 판정 및 UX 개선 |
| 2027-01-03 | 이 PC의 로컬 검증용 Claude 키 만료. 만료 뒤 필요할 때 새로 만든다(12-05 결정) | 사용자 |
| 2027-03-05 | 수집 시작용 GitHub 토큰(`GH_COLLECT_DISPATCH_TOKEN`) 만료. 전에 새로 만들어 Vercel에 넣어야 수집이 계속됨 | 사용자 |
| 베타 공개 전 | 메일 도메인 인증, 처리방침의 개인정보 보호책임자, 관리자 페이지 완성, Render 유료 전환 검토 | 사용자 · 각 세션 |

## 4. 환경변수·API 키 목록 (이름과 용도만 — 값은 여기에 쓰지 않는다)

비밀값은 사용자가 각 대시보드에서 직접 만들고 넣는다. 세션은 값을 보거나 출력하지 않고, 새 용도로 쓰기 전에 사용자 승인을 받는다.

**Render(판정 API)**

| 이름 | 용도 |
|---|---|
| `DATABASE_URL` | 운영 DB(Neon) 주소. 비밀 |
| `CCJ_CORS_ORIGINS` | API를 부를 수 있는 화면 주소(쉼표로 여럿) |
| `CCJ_AUTO_JUDGE_PUBLIC` | 미등록 공고 자동 판정 공개(=1, 일반 설정) |
| `CCJ_PROFILE_KEY` | 내 조건 암호화 키. **잃거나 바꾸면 저장한 조건을 못 연다**. 비밀 |
| `CCJ_MAIL_BACKEND` · `RESEND_API_KEY` · `CCJ_MAIL_FROM` | 인증 코드 메일 발송(Resend). 없으면 가입·비밀번호 재설정이 멈춤. 키는 비밀 |
| `CCJ_ADMIN_EMAILS` | 관리자 이메일 목록(back-admin 병합 뒤 필요). 저장소에 두지 않음 |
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

## 7. 계정 전환 때 챙길 것

- **옛 세션 임시 폴더(scratchpad)는 새 계정에서 접근하지 못하거나 지워질 수 있다.**
  - 검토 세션의 표본 대조 도구와 장부(`ops_check.py`·`verified.json`·`runs/`)는 먼저 저장소 밖의 안전한 곳으로 복사한다. 경로는 [code-review.md](code-review.md) 2절. 홀드아웃 정답은 저장소·다른 세션에 두지 않는다.
  - 판정 세션의 로컬 시험용 PostgreSQL(EDB 압축본)은 새 계정에서 다시 풀거나 CI로 시험한다.
- **사용자 결정 대기**:
  - cache-gen 병합 승인
  - 처리방침 보완 문구
  - Streamlit 클라우드 앱 삭제·DB 비밀번호 교체
  - 회원가입 메일 해결책((가) 도메인+Resend 인증 / (나) Gmail SMTP / (다) 임시로 관리자만)
  - 관리자 전용 계정
  - 지울 브랜치: `back-preview-region`, 화면 옛 브랜치 3개, 병합된 옛 브랜치 100여 개
  - 검토 발견 ① 계층 쪽 범위 빈틈의 담당(파싱 세션 종료로 미정)
  - EDB 압축본 사용 확인
  - `review/eval-r4` 병합
