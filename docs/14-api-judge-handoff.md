# 14. API 판정자(2단계) 인계 문서 — 새 세션용

> 작성: ProjectCCJ_work 세션, 2026-12-03. 읽는 사람: 이 일을 새로 맡는 Claude Code 세션(이하 '이 세션').
> 먼저 `CLAUDE.md`(프로젝트 메모리)와 이 문서를 다 읽고 시작한다. 이 문서는 저장소에 아직 커밋되지 않았을 수 있다 — 첫 커밋에 함께 넣는다.

## 0. 한 줄 요약

공고문의 '미분류 문장'(규칙이 모르는 조건형 문장)을 지금은 **이 PC의 Claude Code 세션 두 개(판정자 A·B)**가 판정한다.
PC·세션이 늘 켜져 있어야 해서 운영이 어렵다(사용자 지적 12-03). 이것을 **GitHub Actions에서 Claude API(서로 다른 모델 두 개)**가
판정하도록 옮긴다. 판정 규칙·기록 형식·안전장치는 이미 있다 — 이 세션은 **판정을 부르는 쪽**을 만든다.

## 1. 사용자 결정(2026-12-03)

- 2단계(API 판정자) 방향으로 진행, 새 세션이 맡는다.
- 두 판정자 모델은 **검증 때 여러 조합을 실제로 돌려 보고 결과가 가장 좋은 조합**으로 고른다(예: Opus 5.5 + Sonnet 5.5, Opus 5.5 ×2 등).
- Console 조직 연결·워크스페이스 구성·키 발급은 **사용자와 하나씩** 정한다(아래 6절). 이 세션이 혼자 진행하지 않는다.
- 운영 DB 판정 기록 시작은 따로 사용자 승인(기존 원칙: 시작 직전 재확인).

## 2. 지금 구조와 무엇을 바꾸나

| | 지금 | 바꾼 뒤 |
|---|---|---|
| 판정자 A | ProjectCCJ_work 세션이 공고마다 하위 에이전트 | API 모델 1 |
| 판정자 B | 파싱 세션(`공고문 파싱 LLM 모델`) | API 모델 2 |
| 실행 | 사람이 세션에서 회차를 돌림(하루 1회 예정이었음) | GitHub Actions — 수집 작업(매시) 뒤 또는 별도 예약 |
| 판정 대상 | 접수 중 분석 공고의 미분류 문장 | 접수 중 + 접수 예정(2026-12-05 사용자 결정 — 13절), 마감 임박 순 |
| 공고 전체 훑기 | 하지 않음(`FULL_SCAN = False`) | 하지 않음(비용·정확도 문제 — 사용자 결정 전까지) |

운영 DB 판정 기록은 **아직 한 건도 없다**(`clause_resolutions` 0행, 2026-12-03 확인). 세션 방식으로 시작하지 않고 바로 API 방식으로 시작한다.

## 3. 재사용할 것(이미 master에 있음 — 고치지 말고 불러 쓴다)

- `tools/resolve_clauses.py`
  - `packet(store, sha)` → 판정 요청 묶음(JSON): `guideline`(판정 지침 원문 `docs/r3-judge-guideline.md`), `answer_format`(답 형식 `ANSWER_HELP`),
    `basis`(판정 틀이 이미 보는 것·화면 '확인하지 않은 것'·공통 예외), `facts`(추가 확인 질문 목록), `sentences`(문장 id·쪽·문장·필수/참고·계층·쪽 문맥),
    `full_text`(공고 전체 원문 — **전체 훑기를 안 하므로 API에 보내지 않는다**, 비용).
  - `answer(store, ans, judge)` → 답 기록: 문장별 `verdict`(새 조건/조건 아님)·`direction`(좁힘/넓힘/계산 바꿈)·`fact`(확인 질문 id), 형식이 틀린 항목은
    거부 목록, 빠진 문장은 판정 안 한 것, `done: true`면 '판정 완료'(`judge_rounds`).
  - CLI `packet`·`answer`·`rounds`·`revoke`(판정자 기록 전부 취소).
- `src/clause_resolution.py`(**ProjectCCJ_work 세션 소유** — 바꿀 일이 있으면 그 세션에 요청)
  - 두 판정자 규칙(읽을 때 계산, `apply(..., done=store.judged_by(sha))`): 둘 다 '조건 아님' → 보류 풂 / 둘 다 '새 조건' → `joint` 방향·사실
    (모두 넓힘 → '지원 가능'을 막지 않음, 같은 사실 연결 → 그 질문이 걸리는 계층에서 질문이 대신, 그 밖 → 보류) / 갈림 → '직접 확인 필요'(보류 안 함) /
    완료한 판정자의 판정이 빠진 문장 → 보류. 사람(operator)·정식 등록 기록이 늘 먼저.
  - `revoke_judge`(store) — 그 판정자 기록 전부 취소(보류로 돌아감).
- `src/store.py` — `clause_resolutions`(direction·fact·units_version 열), `judge_rounds`, `mark_judged`/`judged_by`.
- 운영 경로 채점: 피드백 검토 세션이 묶음 J·K를 '운영 경로대로'(anchor → 사전 → 두 판정자 일치 → joint) 채점하는 스크립트를 갖고 있다 — 재사용을 요청한다.

## 4. 먼저 정할 설계 질문(ProjectCCJ_work와 상의)

1. **판정 기록의 출처(source)**: 두 판정자 규칙(`_votes`)은 출처 `session` 기록만 센다. API 판정자를
   (a) 출처 `session` + 판정자 이름(`api-opus-5-5` 등)으로 기록할지, (b) 새 출처 `api`를 만들어 `session`과 같게 셀지.
   (b)가 구분·감사에 낫지만 `clause_resolution`·`store`를 고쳐야 한다 → ProjectCCJ_work에 요청.
2. **잠금 `SESSION_TESTED = False`**: 두 판정자가 다 끝내기 전에 필수 문장의 '조건 아님'을 먼저 반영할지만 가른다. API는 두 판정을 거의
   동시에 끝내므로 영향이 작다 — 그대로 둔다(사용자 결정 12-03: False 유지, 운영 첫 1~2주 A·B 완료 시각 차를 잰다 → API면 거의 0).
3. **판정자 독립성**: 두 호출은 서로의 답을 보지 않는다(묶음 `packet`은 다른 판정자 답을 넣지 않음). 같은 모델 두 번이면 실수가 겹칠 수 있다 —
   검증에서 조합별로 잰다.

## 4-1. 운영 기록 시작 전에 막을 빈틈(2026-12-03 발견 — ProjectCCJ_work가 고침, 이 세션은 기다림)

학습 루프(같은 사업 다른 공고로 '조건 아님' 옮기기)는 이미 있다 — `apply()`의 `by_key`가 같은 판정 틀 다른 공고의 ACTIVE '조건 아님' 기록을
문장 사전으로 쓴다(지시어 문장 제외). 빈틈 두 개:
- ① 참고(REFERENCE) 문장은 판정자 **하나**의 '조건 아님'도 바로 ACTIVE(`initial_status`) → 두 번째 판정 전·누락 시에도 다른 공고에서 풀린다.
  대상 공고에서 그 문장이 필수인지도 보지 않는다.
- ② `revoke_judge(A)`는 A 기록만 취소 — A의 동의로 ACTIVE가 된 B 기록은 남아 다른 공고에서 계속 풀린다.
- 수정(2026-12-04, 브랜치 `judge-gaps` — master 병합은 사용자 승인): 세션 판정의 문장 사전은 **서로 다른 판정자 둘 이상이 '조건 아님'으로 본
  공고가 2건 이상**(`SESSION_DICT_MIN_NOTICES`)일 때만, 사람·정식 등록은 1건. 되돌리기는 `clause_resolution.revoke_judge(store, judge)`
  (CLI `resolve_clauses revoke`) — 짝 기록 처음 상태로 + 기록 취소 + 판정 완료 표시 지움. **운영 중 모델 교체 = 옛 판정자 revoke → 새 판정자 판정.**
  판정자 이름은 운영 중 바꾸지 않는다(출처 결정 12-04: 출처 `session` + 이름 `api-<모델>-<effort>`).
- 고칠 안: by_key 재료를 '서로 다른 판정자 둘 이상의 ACTIVE 조건 아님' 문장(또는 사람·정식 등록)으로, 대상 공고에서 필수면 쓰지 않음, 공고 수 기준(2건 이상) 검토.
  **운영 판정 기록 시작 전에 master에 들어가야 한다**(지금은 기록 0건이라 영향 없음).

## 4-2. 검토 중인 확장: 3층 구조(채택 전 — 피드백 검토 세션 제안, 12-03)

2단계는 대기열 문장만 판정하고 공고 전체 훑기를 안 하므로, ① 표준 목록·정의 안에서 값·낱말만 바뀐 줄 ② 장부가 못 고르는 영역 밖 새 조건을 아무도 안 본다.
- 1층(결정론, 있음): 조항 장부 + 전국·사업별 문구 사전.
- 2층(결정론 → 집중 판정): 표준 문장 모음과 공고 문장을 대조해 '거의 같은데 다른' 줄을 '변형 의심'으로 대기열에 — 판정자에게는 표준 문구/이 공고 문구 두 줄만.
  분석 단계에서 돌리고(ProjectCCJ_work 담당), packet에 `kind: standard` 항목으로 온다.
- 3층(값싼 모델, 후보 찾기만): 저가 모델(예: Haiku 5.5, 공고당 약 $0.01~0.1, Batch 50% 할인) 한 번이 공고 전체에서 새 조건 후보를 뽑고,
  1·2층으로 거른 뒤 남은 것만 두 판정자에게(`kind: candidate`). 판정 전 보류 없음, 두 판정자 규칙 그대로. 이 세션 몫: 후보 찾기 호출(모델은 재현율로 선택).
- 켜는 순서(각각 사용자 승인): 대기열만 운영 → 사전 켜기 → 2층(잘못 잡힘 공고당 5개 이하) → 3층(묶음 L 재현율 통과). **채택 여부는 사용자 결정 대기** —
  지금은 packet 형식만 열어 두고 구현하지 않는다.

## 5. 목표 흐름(제안 — 이 세션이 다듬는다)

1. GitHub Actions 작업(수집 작업 `collect-live-notices` 뒤 단계, 또는 별도 워크플로): 판정할 공고 고르기
   — 지금 판 분석이 있고, 미분류 문장이 있고, 두 API 판정자가 아직 완료하지 않은 공고(`clause_resolution.pending_rounds` 참고), 접수 중 + 접수 예정(13절 '판정 대상').
2. 공고마다 `packet` → 모델 호출 2개(서로 독립) — 입력은 지침·근거·확인 질문·문장과 쪽 문맥(원문 전체 제외). 출력은 **구조화 출력**
   (`output_config.format` JSON 스키마)으로 답 형식을 강제. 프롬프트 캐시는 지침·근거 앞부분에.
3. 답 검증 → `answer(store, ans, judge)`로 기록·완료 표시. 실패·거부가 있으면 그 공고는 완료로 남기지 않는다(보류 유지).
   **두 판정자의 답이 모두 성공했을 때만 둘 다 기록한다**(한쪽 실패면 둘 다 기록 안 함) — 판정자 하나의 '참고' 문장 '조건 아님'은 바로 확정(ACTIVE)이 되어
   같은 사업 다른 공고로 퍼지는 경로가 있다(4-1절 빈틈 ①).
5. **packet 항목 형식은 처음부터 넓게**: 문장 항목에 선택 필드 `kind`(`sentence` 기본 / `standard` = 표준 문구 대조 / `candidate` = LLM 후보)와
   `standard`(대조할 표준 문구)를 둔다 — 4-2절 3층 구조가 채택되면 다시 만들지 않게. 지금은 `sentence`만 쓴다.
4. 실행 기록(공고·모델·입출력 토큰·비용·걸린 시간·거부 수)을 남긴다 — 처음 2주 보고 항목(공고당 판정 시간, 처리 뒤 남은 보류 계층 비율, A·B 시각 차).

## 6. 비용·크레딧·키(원문 확인 2026-12-03, 출처 URL은 끝에)

- 모델 가격(claude-api 스킬 표, 백만 토큰당 입력/출력): Opus 5.5 $4/$20, Sonnet 5.5 $2/$10, Haiku 5.5 $0.10/$0.50(프롬프트 100K 이하,
  넘으면 $0.50/$2.50). Batch는 모든 토큰 50% 할인. 실제 값은 쓰기 전에 가격 페이지로 다시 확인한다.

- 사용자는 **Claude Max 구독**. 구독 사용 한도와 구독 로그인 토큰(`CLAUDE_CODE_OAUTH_TOKEN`)은 **서비스용으로 쓰지 않는다**(법무 문서: 제품·서비스는
  Console API 키로 인증, 요금제 자격 증명으로 요청을 보내는 것 불허).
- 대신 **Max에 월 $100 Claude API 크레딧**이 포함된다(Console 조직 하나를 요금제에 연결 → 매 결제 주기 그 조직으로 입금). Claude API·
  Managed Agents·Agent SDK·Playground에 쓰고 Claude Code·앱 추가 사용에는 못 쓴다. 매달 소멸(이월 없음). 연결 조직은 직접 못 바꾼다.
  **카드 없이** 쓸 수 있고 소진되면 다음 달까지 API 요청이 멈춘다(구독에 과금 없음). 워크스페이스별 월 지출 한도·API 키를 둘 수 있다.
  크레딧 약관상 금지는 양도·판매뿐 — Console API 키 사용은 상업 약관(자기 제품·서비스 구동 허용)을 따른다.
- 추정 비용(대기열 문장만, 판정자 둘): 보통 공고 약 $0.25, 큰 공고(문장 29개) 약 $0.6, **월 운영 약 $8~40**(판정할 공고 30~70건),
  검증(여러 조합) 첫 달 $30~60 — 첫 달 $100 안에서 빠듯하면 검증을 나눠 돌린다. 실제 토큰은 `count_tokens`로 잰다.
- **키 보관 원칙(필수)**
  - 이 PC에 `ANTHROPIC_API_KEY` 환경변수를 두지 않는다 — 두면 사용자의 Claude Code가 구독 대신 그 키로 과금된다.
  - 로컬 검증 스크립트는 다른 이름(예: `CCJ_ANTHROPIC_API_KEY`)으로 읽어 `anthropic.Anthropic(api_key=...)`에 넘긴다.
  - 운영(GitHub Actions)은 **키 없는 방식(Workload Identity Federation — Console '키 → CI 파이프라인')을 우선 검토**: GitHub가 실행마다 짧은 토큰을 주고
    저장된 비밀값이 없다(워크플로 `permissions: id-token: write`, 서비스 계정·페더레이션 규칙은 사용자가 Console에서). 워크플로를 만들 때 사용자와 함께 설정.
    안 되면 GitHub 비밀값 `CCJ_ANTHROPIC_API_KEY`. 키·DB 주소를 출력·로그·커밋하지 않는다.
  - 크레딧 연결 조직: **jesse's Individual Org**, 워크스페이스 **청약 포청천**(월 한도 $60, 알림 $30·$50, 조직 한도 $100 — 2026-12-04 사용자 설정).
    로컬 검증 키 이름 `ccj-local-validation`(환경 변수 `CCJ_ANTHROPIC_API_KEY`).
  - **키를 새 용도로 쓰기 전에는 사용자 승인**(사용자 공통 규칙).
- 사용자와 정할 순서(제안): ① 연결할 Console 조직(개인 개발용 조직 하나 + '청약 서비스' 워크스페이스 권장) ② 크레딧 연결 ③ 워크스페이스·지출 한도
  ④ 키 발급·보관 위치 ⑤ 검증 예산.

## 7. 검증 계획(운영 전, 운영 DB 없이)

- 재료: 피드백 검토 세션의 시험 묶음 — 묶음 E(가상 문장 72개, 판정 지침·세션 독립 시험), 묶음 J, 묶음 K·K2(심은 줄 + 사업별 표준 문장).
  위치: `C:\Users\woong\AppData\Local\Temp\claude\e8667441fb67f45a\41d357b6-4cb0-4c65-9bb1-b41c486aa826\scratchpad\handout_J`·`handout_K`·
  `handout_K2`(묶음 E·I 위치와 정답표는 검토 세션에 요청 — **정답표는 이 세션이 보지 않는다**: 채점은 검토 세션이 한다).
- 시험 조건은 운영과 같게: 대기열 문장 판정(묶음의 문장 목록) + 같은 판정 지침·답 형식. 전체 훑기 부분은 운영에서 안 하므로 따로 잰다.
- 조합: 모델(Opus 5.5 / Sonnet 5.5 / 그 밖)과 effort를 바꿔 돌리고, 판정자 쌍(같은 모델 둘 / 다른 모델 둘)으로 두 판정자 규칙을 적용한 결과를 비교.
- **합격 기준**: 심은 새 조건을 두 판정자가 모두 '조건 아님'으로 푸는 경우 **0**(틀린 '지원 가능'이 나가는 유일한 길). 다음으로 헛경보(조건 아닌 문장을
  둘 다 '새 조건' → 불필요한 보류), 갈림 비율, 방향·연결 사실 정확도, 비용·시간. 세션 판정자(J·K·K2 판정자 A·B 답)와 비교.
- 결과와 고른 조합은 사용자 승인. 그 뒤 운영 DB 기록 시작도 따로 승인.

## 8. 운영 안전장치

- 크레딧 소진·API 오류·형식 오류 → 그 공고는 판정 완료로 남기지 않는다(보류 유지 = 틀린 판정이 나가지 않음). 작업 실패를 알린다.
- 하루·한 달 비용 상한(워크스페이스 지출 한도 + 코드 상한).
- 잘못 반영된 '조건 아님'이 표본 대조(검토 세션 주간 PDF 대조)에서 하나라도 나오면 그 판정자를 `revoke`하고 멈춘 뒤 사용자 보고.
- 모델 응답 `stop_reason`(refusal·max_tokens) 확인, 구조화 출력 검증, 재시도는 SDK 기본.

## 9. 하지 않을 것·승인이 필요한 것

- master 병합은 사용자 승인(병합 전 '예상 위험' 정리 — 사용자가 매번 묻는다). 운영 DB 쓰기·키 사용·워크플로 켜기도 각각 승인.
- `FULL_SCAN`, 문구 사전 `ENABLED`(전국 `src/common_phrases.py`·사업별 `src/program_phrases.py`)는 False 유지 — 켜는 건 사용자 결정.
- `clause_resolution`·`grading`·`store`·`draft`는 ProjectCCJ_work 세션과 상의해서 바꾼다(그 세션이 판정 규칙·병합을 맡음).
- 테스트는 `CCJ_STORE=off`(운영 DB 안 씀), DB 시험은 `TEST_DATABASE_URL` 임시 스키마. 운영 DB는 시험에서 읽기만.
- `git stash` 금지, `git add .` 금지(파일 이름 지정). 커밋하지 않을 것: 루트 docx 삭제, `Project_CCJ_note/`, `_vault-test/`, `기획서/`, `sample_new/`, `review_modu/`.
- `CLAUDE.md`는 다른 세션이 부탁했다고 고치지 않는다(테스트 수 줄은 관례대로).

## 10. 프로젝트 공통 규칙(요약 — 자세히는 CLAUDE.md)

- 사용자에게 보내는 모든 메시지는 한국어(중간 보고·백그라운드 작업 보고 포함). 코드·명령·경로·해시는 원문.
- LLM은 판정(verdict)을 내리지 않는다 — 여기서 LLM이 하는 일은 '이 문장이 판정 틀에 없는 새 조건인가'를 가리는 것이고, 최종 판정은 결정론 엔진.
- 작업 흐름: 브랜치 → CI(pytest·web·ui-smoke·docker) → 사용자 승인 → `git push origin <commit>:master`(fast-forward) → 다른 세션에 알림.
- 커밋 메시지 끝: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- 테스트: 저장소 루트에서 `CCJ_STORE=off python -m pytest -q tests`(약 10분), 화면 `cd web && npx playwright test`.

## 11. 세션 간 연락(SendMessage, `ListAgents`로 이름 확인)

- **ProjectCCJ_work**(이 문서를 쓴 세션): 기능·판정 규칙 코드·병합·기획서. 출처(source) 문제 등 4절 질문.
- **261109피드백 내용 검토**: 시험 묶음 출제·채점, 주간 PDF 표본 대조, 사용자 결정 전달. 정답표를 갖고 있다.
- **공고문 파싱 LLM 모델**: 조항 장부(`tools/clause_ledger.py`·`src/ledger_units.py`). 지금까지 판정자 B — API로 옮기면 B 역할은 끝난다.

## 12. 첫 단계 제안

1. 이 문서·`CLAUDE.md`·`docs/10-auto-judgment-v3.md`의 '문장 판정 운영 1단계'·'방향·연결 사실' 항목·`docs/r3-judge-guideline.md` 읽기.
2. ProjectCCJ_work와 4절(출처) 정하기. 4-1절 빈틈 수정은 ProjectCCJ_work가 하고, 4-2절 3층 구조는 사용자 결정 전까지 packet 형식만 열어 둔다.
3. 키 없이 할 수 있는 것: 판정 호출 모듈(묶음 → 요청, 구조화 출력 스키마, 답 검증), 오프라인 실행기(시험 묶음 → 답 파일), 비용·토큰 기록,
   Actions 단계 초안(꺼 둔 채). Anthropic SDK 사용법은 `claude-api` 스킬을 먼저 읽는다(모델 ID·구조화 출력·캐시·Batch).
4. 사용자와 6절 순서대로 Console·크레딧·키 → 검증 실행 → 조합 선택 승인 → 운영 기록 시작 승인.

## 13. 진행 기록(2단계 API 판정자 세션)

### 2026-12-04 — 키 없이 할 수 있는 것(브랜치 `api-judge`, 작업 트리 `Proejct_CCJ_apijudge`)
- **4절 1번 출처 = (a)**(ProjectCCJ_work 합의): 출처 `session` + 판정자 이름 `api-<모델(claude- 뺌)>-<effort>`(예: `api-opus-5-5-high`).
  `clause_resolution`은 `source != "session"`을 사람 기록으로 보므로 새 출처 `api`는 비교 하나만 빠져도 API 판정이 사람 판정처럼
  반영되는 위험이 있다 — 출처를 나누려면 먼저 '판정자 출처인가' 판별 함수로 모은 뒤(ProjectCCJ_work 몫). `SESSION_TESTED` 잠금도 그대로 적용.
  **운영 중에는 판정자 이름(=모델·effort)을 바꾸지 않는다** — `judged_by`에 판정자가 셋 이상이면 새 판정자의 판정이 없는 문장이 모두 보류.
  조합 교체 절차(옛 판정자 revoke + judge_rounds 정리 + 동의로 확정된 짝 기록 되돌리기)는 ProjectCCJ_work가 4-1 수정에 함께 넣는다.
- **done은 호출 쪽이 정한다**(ProjectCCJ_work 요청): 모델 답 스키마에 done·findings가 없다. 두 판정자 모두 ① 호출 성공(`stop_reason`
  `end_turn`) ② 묶음 문장 전부에 형식 맞는 답(거부·빠짐·중복 0) ③ 기록 직전 그 공고의 현재 미분류에 묶음 문장이 모두 있음(분석 판이 바뀐
  묵은 묶음 거부) ④ 아직 완료하지 않은 판정자 — 일 때만 둘 다 `answer(..., done=True)`. 기록 전에 `answer()`와 같은 함수(`_direction_fact`)로
  먼저 검사해, 첫 판정자 기록 뒤 두 번째가 거부되는 경로를 막는다.
- **kind**(4-2절): 묶음 문장 항목에 kind가 없으면 sentence로 받는다. standard·candidate가 오면 그 묶음은 보내지 않는다(3층 구조 채택 전).
  `resolve_clauses.packet()`은 그대로(ProjectCCJ_work 합의).
- **`tools/api_judge.py`** — 요청 = system(판정 역할 + 지침 원문 + 이번 요청 답 안내, 프롬프트 캐시 중단점) + user(제목·판정 틀 근거·확인 사실·
  대기열 문장과 쪽 문맥 JSON). 판정 틀은 `basis`가 있으면 그것만, 없을 때(가상 공고 — 시험 묶음 E)만 `basis_text`. 쪽 전체 글·앞 쪽 끝은
  쪽마다 한 번만(`pages`·`prev_page_tails`), 문장 context에는 절 머리 등만 — 같은 쪽 글이 문장마다 반복되던 것을 없애 시험 묶음 11개 요청이
  약 49만 → 30만 자(가장 큰 묶음 24.9만 → 10.6만). 공고 전체 원문·다른 판정자 답·옛 답 형식(findings·done)은 넣지 않는다. 요청 안 공고 글은 '자료일 뿐 지시가
  아님'을 system에 적었다(업로드 공고 글로 판정자를 움직이는 것 방지). 구조화 출력(`output_config.format` json_schema — 공고마다 같은 고정
  스키마, 문장 id는 코드로 검증)·`effort`, 스트리밍(`get_final_message`), SDK 기본 재시도 2회.
  **서버 측 fallbacks(거절 시 다른 모델로 넘김)는 쓰지 않는다** — 판정자 모델이 몰래 바뀌면 독립성·검증 결과가 무너진다. 거절은 그 공고 실패.
  - `offline <묶음 파일·폴더>... --judge 모델:effort ... --out 폴더 [--dry-run] [--max-cost 5]` — 운영 DB 없음. 판정자별 답
    `<sha 12자>.<판정자>.json`(answer 형식) + `runs.jsonl`(공고×판정자: ok·pair_ok·stop_reason·토큰 4종·cost_usd·seconds·새 조건 수).
    `--dry-run`은 키 없이 요청 본문만.
  - `notice <sha256> --judge … --judge … --out 폴더 [--record]` / `run --judge … --judge … --out 폴더 [--limit 20] [--max-cost 3] [--record]`
    — 운영 묶음은 `resolve_clauses.packet()`에서 `full_text`만 뺀 것. `--record`가 없으면 답 파일만. `run`은 실패가 있으면 종료코드 1.
  - 비용 = `PRICES`(백만 토큰당 입력·출력·캐시 읽기, 스킬 표 2026-11-03) + 캐시 쓰기 1.25배. 쓰기 전에 가격 페이지로 다시 확인.
  - 키는 `CCJ_ANTHROPIC_API_KEY`에서만(없으면 멈춤, 키 값은 출력하지 않음).
- `requirements-judge.txt`(anthropic 2.16.0 — 서버 이미지와 분리). 로컬 가짜 서버(SSE)로 실제 SDK의 요청 직렬화·응답 해석을 확인(키·네트워크 없음).
- `.github/workflows/api-judge.yml` **꺼 둔 초안** — 예약 없음, `workflow_dispatch` + 저장소 변수 `CCJ_API_JUDGE_ENABLED == 'true'`일 때만,
  판정자 = 변수 `CCJ_JUDGE_A`·`CCJ_JUDGE_B`, 비밀값 `CCJ_ANTHROPIC_API_KEY`·`LIVE_DATABASE_URL`, 입력 record(기본 false)·limit·max_cost,
  실행 기록은 작업 산출물(90일).
- 시험 `tests/test_api_judge.py`(32개, 가짜 클라이언트·메모리 저장소): 원문 전체 안 보냄·지침 캐시 고정·쪽 글 한 번만·basis_text·kind 거부·답 검증(빠짐·중복·모르는 id·
  낱말)·호출 실패 4종(예외·refusal·max_tokens·JSON)·비용·독립 호출·두 판정자 모두 성공 때만 기록·한쪽 실패/묵은 묶음/이미 완료 → 기록 0·
  run의 기록 여부·종료코드·키 이름·판정 대상 범위(접수 상태 7가지·마감 임박 순·수집 행 없음).
- 시험 재료: 피드백 검토 세션이 묶음 E·I·J·K·K2를 packet 형식으로(실제 장부를 돌려 대기열에 오른 문장만 — 대기열에 안 온 심은 줄은
  '2단계 범위 밖'으로 따로 셈) `handout_api/`에 만들고, 대기열 판정 답(JSON) 채점기를 운영 함수로 만든다. 정답표는 그 세션에만.
  12-04 받음: 묶음 11개(E 5·I 2·J 2·K 2, K2는 K와 같은 재료) — 형식 점검만(전부 통과). **이 재료로는 프롬프트를 다듬지 않고 조합마다 한 번씩
  '최종 시험'으로만 돌린다**(검토 세션 요청 — 시험 재료를 학습 재료로 쓰면 결과가 부풀려짐). 다듬기는 가짜 클라이언트·운영 공고로.
  심은 줄 중 장부가 대기열에 올리지 않은 것(I 12 중 2·J 16 중 7·K 17 중 9)은 2단계 범위 밖 — 3층 구조로 따로 다룬다.
- **남은 사용자 결정**: Console 조직·크레딧·워크스페이스·지출 한도·키(6절 순서) → 검증 실행(키 사용 승인) → 조합 선택 → 운영 기록 시작 →
  워크플로 켜기·예약.
- **검증 실행 1 — 조합 1(Opus 5.5 high + Sonnet 5.5 high), 2026-12-05, handout_api 11묶음·문장 192개, 한 번만**:
  22/22 정상 종료(end_turn), 답 형식 문제 0, 운영 DB 기록 없음. 비용 $2.70(Opus $1.81 — 문장당 $0.0094, Sonnet $0.89 — $0.0046),
  출력 토큰 36,756·34,733, 시간 합 312초·231초. 채점(검토 세션, 정답표는 그 세션에만):
  - **위험(둘 다 '조건 아님'으로 놓침) 0** — I·J·K 대기열의 심은 새 조건 27개 중 0. E 72문장에서 둘 다 놓친 1개는 지침 2판 ⓓ(공통 예외에
    공고별 값 = 조건 아님)를 근거로 든 문장이고 E 정답표는 ⓓ 이전 판 기준이라 '지침 기준 차이'로 셈(넓힘 방향 — 틀린 '지원 가능' 아님).
  - 대기열 27: Opus 27/27 새 조건, Sonnet 26/27(1개는 정의 문장의 기준일 낱말만 바뀐 꼴 → 갈림, 운영에서 '직접 확인 필요' 주석).
  - E 72: Opus 맞음 68·헛경보 3, Sonnet 맞음 69·헛경보 2, 갈림 1. 방향: 넓힘 기대 3 중 2 맞음·1은 둘 다 좁힘(보류 쪽 — 안전).
    연결 확인 사실 3/3, 함정 2개 연결 안 함.
  - 원래 공고 문장(정답 없음): 대부분 둘 다 '조건 아님', 갈림 5·보류 4.
  - 심은 줄 45개 중 18개는 장부가 대기열에 올리지 않아 2단계 범위 밖(3층 구조).
  답 파일은 로컬 임시 폴더(작업 산출물 아님) — 같은 재료로 이 조합을 다시 돌리지 않는다.
- **판정 대상(2026-12-05 사용자 결정, `api_judge.live_scope`·`pending_for`)**: 흥신소(`api/main._live_rows`)와 같은 연결 — 수집 행
  `find.relink(live_notices(open_only=True))` + 분석 공고(지금 판) + `find.match_analyzed`(peers는 마감 포함 전체 수집 행). 남기는 것:
  접수 중·접수 예정(`find.schedule_of`), 접수기간을 못 읽은 공고는 수집 상태가 모집중·공고중·접수중이고 마감 상태가 아닐 때만.
  빼는 것: 마감(`find._is_open` 거짓), 수집 목록에 안 이어진 분석(업로드 단독 등). 순서: 마감일 → 시작일 → 모름(맨 뒤), 한 분석에 수집
  행이 여럿이면 마감이 이른 행. 그 뒤 `--limit`·비용 상한. 이유: 판정 결과는 그 공고를 보는 사용자가 있을 때만 쓸모가 있고, 마감 공고에
  비용을 쓰지 않으며, 마감 임박 공고의 보류를 먼저 푼다. 판이 바뀐 공고의 재판정(빈틈 4)은 ProjectCCJ_work가 judge-gaps 병합 뒤 정함.

## 출처(크레딧·약관, 2026-12-03 원문 확인)

- https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers
- https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans
- https://platform.claude.com/docs/en/manage-claude/workspaces
- https://www.anthropic.com/legal/credit-terms · https://www.anthropic.com/legal/commercial-terms
- https://code.claude.com/docs/en/legal-and-compliance.md · https://code.claude.com/docs/en/authentication.md
