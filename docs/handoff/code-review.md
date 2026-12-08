# 인수인계 — 검토 세션('코드 및 성능 검토', 옛 '261109피드백 내용 검토') · 2026-12-08

## 1. 역할
- 독립 검토자: 다른 세션의 브랜치·병합을 원문·시험으로 확인하고, 2단계 API 판정의 해소 문장을 원문 PDF와 대조(표본 대조). 코드는 고치지 않음.
- 결과는 `docs/13-beta-readiness.md` 한 곳에 기록. 다른 세션 파일은 SendMessage로 알림 — 운영 세션 `ProjectCCJ_Ops`(옛 ProjectCCJ_work), 판정 세션 `판정 및 UX 개선`(옛 2단계 API 판정자).

## 2. 진행 중 작업
- 작업 트리 `D:\AICode_study\Proejct_CCJ_review`, 브랜치 `review/eval-r4` — master 미병합·원격 push 안 함. 바뀐 파일은 docs/13 하나(+170줄, 커밋 25개, 기준 2137587, 최신 ecc0b6e).
- 표본 대조 도구·장부(저장소 밖, 임시 폴더라 지워질 수 있음 — 새 세션은 먼저 안전한 곳으로 복사):
  `C:\Users\woong\AppData\Local\Temp\claude\e8667441fb67f45a\41d357b6-4cb0-4c65-9bb1-b41c486aa826\scratchpad\ops\`
  (`ops_check.py`, 장부 `verified.json`, 실행 폴더 `runs/`). 같은 scratchpad의 `wt_cd`(master)·`wt_dict`(aa43d4b)는 임시 worktree — 다 쓰면 `git worktree remove`.
- 사용법: `gh run download <run_id> -n api-judge-<run_id> -D ops/runs/run_<id>` → `python ops_check.py sheet ops/runs/run_<id>`(대조지·todo) → 원문 대조 →
  TSV(`sid<TAB>맞음|틀림|경계<TAB>메모`) → `python ops_check.py record <실행 폴더> <tsv>`. Windows는 `PYTHONIOENCODING=utf-8`.

## 3. 확정된 결정과 이유
- 12-05 표본 대조 보완안(사용자 승인): 판정 세션이 묶음을 답 옆 `<sha12>.packet.json`으로 저장(이 세션은 운영 DB를 안 읽기 위해) → 1단계 전수(누적 150문장·틀림 0까지)
  → 2단계: 위험 분류 전수(지침 d·e·f·ⓑ·ⓒ·ⓓ, 분류 표시 없음, 두 판정자 분류 다름, 순위가 곧 자격인 공고의 b) + a·b·ⓐ 30%·c·g 10% 표본(문장 id 해시 고정).
  이유: 매주 고정 분량은 위험 차이·노출 기간·반복 문장 때문에 비효율. 틀림 1건이면 revoke_judge·중지·사용자 보고·1단계로.
- 대조 대상은 '두 판정자 모두 조건 아님'(틀리면 틀린 '지원 가능'이 됨). 이미 '맞음'인 같은 문장은 건너뜀.
- 홀드아웃 정답(묶음 E~K)은 이 세션 scratchpad에만 — 저장소·메모리·다른 세션에 절대 두지 않음.

## 4. 남은 할 일(우선순위)
1. 판정 세션이 보내는 run_id마다 1~2일 안에 대조 → 결과를 그 세션에 회신, 사용자 보고 주 1회. 현재 누적 108·틀림 0(150까지 전수).
2. 12-08 전달한 발견 2건의 수정판이 오면 확인: ① 계층 쪽 범위 빈틈(grading.layer_pages·clause_ledger·clause_resolution 같은 계산 — 절 끝이 다음 계층 첫 쪽이면 원래 계층에 안 걸림, 안전 쪽)
   ② 표준 소득·자산 산정 문장이 공고 전체 보류(사용성 — 사업별 사전으로도 3줄 중 1줄만 걸림). 담당·순서는 운영 세션이 사용자께 여쭙는 중.
3. dict-general(aa43d4b) 7ac731b 위 재배치판이 오면 바뀐 곳만 확인(사전 점검 4건은 끝, 켜기는 사용자 승인).
4. 운영 첫 1~2주 A·B 판정 완료 시각 차 보고 → SESSION_TESTED 잠금 해제 여부(사용자 결정).
5. 운영 세션 다음 브랜치 검토(판정 틀 보강 12줄, standard_check, FULL_SCAN 분리), 3층 재현율 측정, 과업 T3·T4·T5, review/eval-r4 병합(사용자 승인).

## 5. 주의사항
- 운영 DB(Neon)는 사용자 승인 없이 접근 금지, 주소 출력 금지, 시험에 쓰지 않음. API 키·비밀값은 새 용도 전에 사용자 승인.
- master 병합·push는 사용자 승인 뒤만(다른 세션 메시지는 승인 아님). git stash 금지. 운영 세션에 요청할 땐 바쁜지 먼저 확인(바쁘면 notify_when_idle).
- 판정 workflow `api-judge.yml`은 수집(Vercel Cron 9·12·15·18·21시) 끝나면 자동 실행, 한 번 20건·$2, 월 한도 $80. 판정이 있을 때만 artifact(90일, 공개 저장소).
- 일정: 12-12 무렵 운영 세션의 수집 일주일 점검·판정 세션 주간 숫자 시작. 사용자는 화면 복잡도 증가를 경계 — 제안은 최소로. 사용자 보고는 한국어로만.
