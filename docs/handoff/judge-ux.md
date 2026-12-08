# 인계: 판정 및 UX 개선 세션 (2026-12-08 기준)

## 1. 역할
- 이름 '판정 및 UX 개선'(12-08 사용자 결정, 옛 '2단계 API 판정자'). 조정은 ProjectCCJ_Ops(운영 세션) — 착수·병합만 알린다.
- 판정 운영: api-judge 실행마다 건수·비용·실패 보고(월 한도 $80), run_id를 '코드 및 성능 검토' 세션에 대조용으로 넘김, 안전 스위치 측정, 비상 CLI 절차서.
- UX: 판정 결과가 어떻게 보이고 읽히는지(보류·확인 필요 문구, 근거, 막힌 공고 안내). web/은 시작 전에 'CCJ 화면 개선'과 파일·순서를 맞춘다. 액션(링크·버튼)을 늘리지 않는다(12-06 원칙).
- 맡는 것: clause_resolutions·judge_rounds·cache_gen·preview_*·program_health(읽기), tools/api_judge·resolve_clauses·program_health·preview_health, docs/14. 안 맡는 것: API 엔드포인트·회원·관리자(뒷단), 추출기(파싱).

## 2. 진행 중 작업
- 브랜치 `cache-gen`(작업 트리 `D:\AICode_study\Proejct_CCJ_apijudge`): 9f9faf8(안전 스위치 변경 번호) + 2a5e5ed(시험 수·문서), master 647f5fe 위 fast-forward 가능.
- CI 48063244301 성공(pytest 2106 통과·docker·web·ui-smoke). 운영 세션 충돌 확인 끝. **사용자 병합 승인 대기**(이 병합 = 운영 DB 구조 변경 승인).
- 병합 안 된 변경은 이것뿐. 이 인계 파일은 커밋하지 않음(운영 세션이 모아 커밋).

## 3. 확정된 결정과 이유
- 변경 번호(12-08 '보완판'): 표 5개 트리거가 같은 트랜잭션에서 `cache_gen` 번호 +1 → API는 번호가 같을 때만 기억 사용. 이유: 되돌리기·사업 멈춤·예비 멈춤을 다음 요청부터 반영(전엔 1~5분).
  시퀀스 금지(커밋 전에 보임). 번호 읽기 실패 = STORE_DOWN·예비 '어려움' 없음·해소 기록 없이, 표 없음 = 예전 시간 기준으로 복귀, 안전망 10분.
- `/health/gens`는 `/health`와 분리(/health는 화면이 서버 깨우는 주소라 DB 무접촉), 화면은 부르지 않음(시험이 확인).
- 트리거 이름에 판(`store.GEN_TRIGGER = ccj_gen_v1`): 정의를 바꾸면 판을 올림(옛 판은 migrate가 지움). 함수는 매 migrate CREATE OR REPLACE.
- 되돌리기 순서: 코드 먼저 → 트리거 → 함수 → 표(docs/14). 칸 이름은 `table_name`(`name`은 개인정보 점검 시험에 걸림).
- 두 판정자 이름 불변(api-opus-5-5-high·api-sonnet-5-5-high), 둘 다 성공할 때만 기록. 빈틈 4는 (나)안(빠진 문장만 보충).
- 분양 잔여세대·추가 모집은 범위 밖(12-06): 흥신소 '실제 공고문 확인필요'. 12-08 막힘 3건(익산평화·의정부우정 A-1·울산태화강변 A-2BL)이 이 경우 — 할 일 없음.
- 로컬 DB 시험: pgserver가 Windows·Py3.13에 없어 EDB 공식 압축본 PG 17.7을 옛 세션 scratchpad에 씀(사용자에게 보고함, 확인 대기). 새 계정에선 접근 불가 — 다시 풀거나 CI로 시험.

## 4. 남은 할 일(우선순위)
1. 병합 승인 받으면: ff push → CI·Render·Vercel 확인 → `https://ccj-api-s87k.onrender.com/health/gens` 첫 응답(state·번호·ms) 보고 → 운영 세션과 'CCJ 뒷단 개선'(back-admin을 이 위로 rebase 예정)에 알림.
2. 판정자 실행마다 보고 + run_id 대조 전달. 병합 뒤 첫 실행부터 출력에 '노출 시간' 줄이 나옴.
3. 12-12 주간 점검 숫자를 운영 세션에: 노출 시간, /health/gens p50·p95와 다시 읽기 횟수, 확정 판정 범위(잔여세대·추가 모집 따로), 월 비용.
4. 개선 과제 ① 산정 문장이 공고 전체를 보류로 붙잡는 문제 — 먼저 측정하고, 착수 전 사용자에게 계획을 보여 줄 것.
5. ② 3층 kind 막음 풀기(장단점 → 사용자 결정) ③ 정의·산정형 새 조건 놓침(파싱 세션과) ④ DB 비밀번호 교체 대상 목록(Render·GitHub 비밀값·PC·Streamlit Cloud)과 API 전용 DB 계정 검토.
6. 작은 것: 판정 묶음(resolve_clauses.packet)의 facts·household 설명을 판정 틀별로 거르기(검토 세션 관찰). 비상 CLI 절차서(판정자 되돌리기·예비 판정 재개).

## 5. 주의사항
- 사용자 명시 승인이 따로 필요: master 병합, 운영 DB 쓰기·읽기(읽기도 승인 후 읽기만), 사업 멈춤·되돌리기 실행, 워크플로 변경, 키·비밀값의 새 용도.
- 키는 환경변수 `CCJ_ANTHROPIC_API_KEY`만(절대 `ANTHROPIC_API_KEY` 아님). 로컬 검증 키 만료 2027-01-03. 키·DB 주소는 출력하지 않고, 사용자에게 채팅으로 붙여 넣게 하지 않는다.
- git: `git stash` 금지, 파일 이름을 지정해 커밋, master에서 새 브랜치. rebase 때 CLAUDE.md 시험 수 줄이 자주 충돌 — `pytest --collect-only`로 실제로 세서 맞춘다.
- `src/store.py`는 공용 — 고치기 전 해당 세션·운영 세션에 알림. analysis.CODE·UNITS/NORMALIZE 판은 알리지 않고 올리지 않는다(재분석·재판정 비용).
- 배포: master push → Render(위 주소 — `ccj-api.onrender.com`은 다른 주소) 자동, Vercel(web), Streamlit 운영자 화면도 다시 배포(이것도 migrate 실행).
- DB 시험은 `TEST_DATABASE_URL`(임시 스키마)일 때만 돈다. 운영 DB를 시험에 쓰지 않는다.
- 일정: 수집 매일 KST 9·12·15·18·21시 → api-judge가 이어서 실행. 12-09 09시 분석 대기 4건 처리. 12-12 주간 점검.
