# 주거·복지 Eligibility 플랫폼 — 프로젝트 메모리

> 이 파일은 Claude Code가 세션 시작 시 자동으로 읽는다. 상세 내용은 각 링크된 문서에
> 있으니, 여기서는 "무엇이 어디 있는지"와 "절대 어기면 안 되는 원칙"만 적는다.

## 한 줄 요약

정부 주거·복지 혜택(LH 행복주택 등)을 사용자 프로필과 대조해 "신청 가능/불가능/추가확인
필요"를 근거와 함께 자동 판정하는 서비스. 핵심 자산은 LLM이 아니라 **결정론적 Rule
Engine**이다.

## 지금 어디까지 왔나

- MVP0 단계: LH 공식 공고문 3건(서울공릉/서울관악봉천/서울번동3)을 실제로 구조화하고,
  Python Rule Engine을 짜서 사람이 손으로 만든 정답지(12개 프로필 × 3개 공고 = 36건)와
  100% 일치하는 것까지 검증 완료.
- Explainability 레이어(`src/explainability.py`) 구현 완료, Streamlit 데모 UI(`app.py`)
  1차 배포 완료(GitHub public repo + Streamlit Community Cloud).
- **MVP0.1(2026-09-19)**: ChatGPT Codex의 MVP0 리뷰를 원문 PDF와 대조해 재현·수정.
  대학생 재학요건, 청년 연령/사회초년생/무주택, 신혼부부 혼인기간, 한부모 자녀연령,
  대학생·청년 자녀가산이 전부 미구현이었던 것을 확인하고 추가했다. 세대주 정보 미상 시
  세대주로 추정하던 버그, 소득/자산 `None`(미입력)을 0으로 취급하며 예외까지 발생시키던
  버그도 수정했다. 상세 내용은 반드시 **[docs/rule-coverage-matrix.md](docs/rule-coverage-matrix.md)**
  를 읽을 것 — 이번 개정으로 확인이 필요한(원문 자체가 모호한) 쟁점들도 함께 정리되어 있다.
- **MVP0.2(2026-09-30, 브랜치 `mvp0.2-manual-review`)**: 설계문서 v0.1의 `MANUAL_REVIEW`를
  구현(대학생·청년 2인+자녀, 청년 세대원+자녀, 사회초년생 자기신고 → 수동 확인). 자녀 "없음"과
  "모름"을 구분하는 `has_children` 추가. **MVP0.1의 N3 자녀 컷오프 1일 오류 수정**(만 7세를
  6세 이하로 통과시키던 버그) — "6세 이하" 컷오프는 공고일 7년 전의 다음 날이라는 공식이 N1
  리터럴을 정확히 재현한다. 독립 검증용 `docs/independent-validation-worksheet.md`,
  LH 질의서 `docs/lh-inquiry-questions.md` 작성. 화면은 Streamlit `AppTest`로 28개
  공고×계층×샘플 조합을 실제 실행해 예외 없음을 확인했다.
- **MVP0.3(브랜치 `mvp0.3-child-count`)**: 출생자녀 가산 대상 자녀 수를 엔진이 직접 계산
  (`children_birth_dates` → `bonus_child_count`). 화면은 자녀별 생년월일만 입력받는다. 입력 폼
  (`st.form`)을 제거해 자녀/혼인 조건부 입력칸이 즉시 나타나도록 고쳤다(폼 안에서는 제출 전까지
  조건부 위젯이 갱신되지 않던 MVP0.1 UX 결함). 자녀 생년월일 검증이 태아(출산예정일)를 오류로
  막던 버그도 수정.
- **B단계(P1~P3 완료)**: 규칙이 `rules/*.json` 데이터가 됐다(설계 `docs/06-rule-data-design.md`). **규칙을 고칠 때는
  파이썬이 아니라 JSON을 고친다.** `src/notices_data.py`는 31줄 호환 계층일 뿐이다. 변경 흐름: JSON 수정 →
  `pytest`(골든 `tests/test_rules_golden.py`가 바뀐 결과를 입력과 함께 보여 줌) → 의도한 변화면
  `python tools/regen_golden.py`로 갱신하고 이유를 커밋에 남긴다. 원문 근거(쪽수·인용문·수치)는 `python tools/verify_sources.py`(pytest `test_source_verify.py`에도 포함)가 공고문 PDF와 자동 대조한다 — 근거를 고치면 이 도구가 통과해야 한다. `source.derivation`(공고문에 없는 지침)은 대조 제외.
  legacy 파이썬 규칙은 P3에서 삭제됐다. 모든 공고는 JSON이 유일한 기준이다.
- **C0(2026-10-15)**: 실제 공고 26건(LH 17·SH 9, `sample_lh/`·`sample_sh/`)을 분석해 일반화 가능성을 정리했다 —
  **[docs/07-notice-generalization.md](docs/07-notice-generalization.md)**(공고별 분석 `docs/notice-analysis/`).
  새 사업유형(매입임대·든든전세·장기전세·미리내집 등)을 넣기 전에 반드시 읽을 것.
- **C1**: LH 행복주택 5건 추가(N4 하남감일·위례, N5 부천영상, N6 서울금천, N7 서울대방, N8 의왕청계2 — 기존 4계층만).
  `tools/gen_c1_notices.py`가 N1/N3 템플릿에서 생성하고 인용문 쪽을 자동 탐색한다. 템플릿과의 판정 동등성은
  `tests/test_c1_notices.py`가 확인한다. 공고에 있지만 아직 구현하지 않은 계층은 `unsupported_layers`로 적고
  화면에 "아직 지원 안 함"으로 보인다(판정하지 않음).
- **C2**: 지역 모델. 1순위 지역만 모집하는 N9 서울가좌(대학생)·N10 서울오류(4계층) 추가. 프로필 지역 필드 5개
  (`residence_area`·`school_area`·`income_base_area`·`spouse_residence_area`·`spouse_income_base_area`), 값은
  `rules/reference/regions.json` 표준 이름(서울·인천 광역, 경기 시·군, 그 밖 시도) 또는 "해당없음", 모름은 None.
  **2026-10-28 결정: 1순위 지역은 본인 거주지로만 판정**(`gen_c1_notices.region_check`) — 거주지가 목록 안이면 충족, 밖이면
  '지원 불가'가 아니라 수동 확인(원문은 소득 근거지·대학 소재지·배우자 지역으로도 가능), 모르면 정보 부족. 그 밖 지역 항목은 묻지 않음.
  지역 `in` 목록의 오타는 로드 시 거부. 조건이 읽는 필드는 `RuleCondition.inputs`/`LayerRuleSet.inputs`에 기록되고,
  화면은 그 계층이 쓰는 지역 질문만 묻는다. 검증 `tests/test_c2_region.py`(같은 날 같은 템플릿인 N6과 판정 동등).
- **C3**: 행복주택 새 계층 4개 — 고령자(N6·N9·N10), 산업단지근로자(N6), 주거급여수급자(N10), 지역전략산업종사자(N5).
  `tools/gen_c3_layers.py`가 원문 결합표를 행 단위로 옮겨 추가한다. 프로필 필드 `industrial_workplace`·`workplace_area`·
  `industrial_affiliation`·`housing_benefit_status`·`regional_industry_type`. 부천시가 신청 후 확인하는 자격(콘텐츠산업·
  부천시 추천자)은 `SELF_REPORT_UNVERIFIED`, 부천 지역전략 계층의 출생자녀 가산은 원문에 없어 두 해석(readings)으로 계산.
  주거급여수급자는 원문에 소득·자산 조항이 없으므로 만들지 않았다. 검증 `tests/test_c3_layers.py`.
- **C3.1 점검·보강(2026-10-20)**: ① `tools/gen_c1_notices.py` 재실행 시 다른 단계가 추가한 계층이 지워지던 문제 수정
  (`preserve_later_additions`, `tests/test_generators.py`가 재실행 = 커밋 파일 동일을 확인) ② `requirements.txt`에 pypdf
  ③ 화면: 입력란 아래 "이 계층 기준"(규칙 note에서 자동 — 주택 소유·소득·자산·나이의 계층별 뜻), 나이는 생년월일 입력 →
  공고일 기준 만 나이 ④ GitHub Actions(`.github/workflows/tests.yml`: 원문 대조 + pytest + 화면 점검) ⑤ 소득 기준표 공고별 대조.
- **C4a(2026-10-20)**: 순위·유형 트랙 + LH 매입임대·든든전세 7건(N11·N12 청년매입임대, N13·N14 신혼·신생아Ⅰ, N15 Ⅱ 전세형,
  N16·N17 든든전세). 조건에 `"tracks"`를 두면 "트랙 중 하나 이상 충족"(`rule_engine.combine_tracks`, 결과는
  `EvaluationResult.tracks`/`eligible_tracks`, 화면 "순위·유형별 결과"). `tools/gen_c4_lh.py`, 검증 `tests/test_c4_lh.py`.
  **소득 기준표는 사업별 파일로 나눈다**(`income_standard`=행복주택, `income_standard_rental`=매입임대) — 한 표에 합쳤다가
  행복주택 한부모 1인 110% 칸이 매입임대 금액으로 채워지는 누수를 골든이 잡았다. 7인 이상 가산은 `adder_ratios`에만 적용.
  화면 질문은 계층 이름이 아니라 그 계층 조건이 읽는 필드(`LayerRuleSet.inputs`)로 정한다.
- **C4b(2026-10-21)**: SH 5건(N18·N19 신혼·신생아 매입임대Ⅰ·Ⅱ, N20·N21 일반주택형 미리내집, N22 장기미임대). SH 기준일은
  원문 리터럴(공고일−N년 **다음 날**). SH 소득표는 2~5인만 있고 6인 이상은 "5인 + 1인당 가산액" → 공유 기준표 대신 결정표에
  상한 금액을 직접 적는다(1인은 원문에 없어 MANUAL_REVIEW). 장기미임대는 소득이 순위 전용이라 소득 조건을 두지 않는다.
  일부 PDF는 공백 자리에 NUL 문자를 넣는다 — `source_verify.normalize`가 제어문자를 지운다. `tools/gen_c4_sh.py`, `tests/test_c4_sh.py`.
- **C5a(2026-10-21)**: 주거약자용 주택형. 변형 계층 "기본계층(주택형)" — N4·N7·N8 `신혼부부(주거약자용)`·`한부모(주거약자용)`
  = 기본 계층 조건 그대로 + 주거약자 조건(65세 이상 또는 장애인·상이 국가유공자 등), N5 `주거약자(26A1/B1형)` = 트랙(지역전략·
  청년·대학생 중 하나) + 주거약자(고령자 제외). N6·N10의 주거약자용 주택은 고령자 배정 주택형이라 고령자 판정과 같다(유의사항).
  `tools/gen_c5_housing_weak.py`는 변형 계층만 소유하고, 기본 계층을 고치면 다시 돌려 복사본을 맞춘다(`tests/test_c5_housing_weak.py`).
  생성 스크립트 담당: gen_c1 = 템플릿 계층·유의사항·미지원 목록, gen_c3 = 새 계층, gen_c5 = 주거약자용 변형 계층.
- **C5b(2026-10-22)**: SH 장기전세2 미리내집 7·8차(N23·N24), 장기전세 49·50차(N25·N26). 신청 주택 면적에 따라 소득 기준이 달라
  변형 계층 `신혼부부(전용 60㎡ 이하/초과)`, `일반(전용 60㎡ 이하/초과)`, 주거약자형 `…(주거약자형·전용 60㎡ 이하)`로 나눈다.
  장기전세의 여러 순위는 자격이 아니라 접수 순서라 **면적별 최대 상한**(60㎡ 이하 105%·맞벌이 140%, 초과 150%·200%, 출생자녀
  +10/+20%p — 맞벌이와 중복 없음)만 판정. 49차는 이전 연도 소득표·자산 6.40억 — 원문 금액을 결정표에 직접 적었다.
  장기전세2는 5년 계속 무소유(`owned_home_in_5y`). `tools/gen_c5_jeonse.py`, `tests/test_c5_jeonse.py`.
- **C5c(2026-10-22)**: 장기전세 우선공급(서울시 매입형 60㎡ 이하) — `일반(우선공급·고령자/장애인/노부모부양/2자녀이상/국가유공자)`
  = `일반(전용 60㎡ 이하)` 조건 + 유형 조건(49차는 고령자 없음). 2자녀는 자녀 생년월일로 계산(허용 함수 `children_on_or_after`,
  원문 미성년 기준일 리터럴), 국가유공자는 보훈부 통보를 확인할 수 없어 항상 MANUAL_REVIEW, 고령자 2인 세대가 배우자가 아니면
  MANUAL_REVIEW. 새 필드 `disabled_spouse_qualifies`·`supports_elderly_parent_1y`·`veteran_priority_notified`. `tests/test_c5c_priority.py`.
  **이로써 화면에 "아직 지원 안 함"으로 남은 계층이 없다.**
- **D1(2026-10-22)**: 한 번 입력해 전 공고·계층을 판정하는 `src/matcher.py` + 화면 `pages/1_내_조건으로_공고_찾기.py`.
  같은 질문의 계층별 뜻(주택 소유·소득·자산이 본인/세대/본인+부모/세대주 여부에 따라)은 `rules/reference/input_scope.json`이
  정하고, 매처가 계층마다 `HouseholdProfile`을 만들어 기존 `evaluate`로 판정한다(엔진·규칙 불변). 생년월일 → 공고별 만 나이.
  트랙이 다른 계층 이름인 계층(부천 주거약자)은 트랙마다 그 계층의 범위로 판정해 합친다. 검증 `tests/test_matcher.py`
  (본인=세대 입력이면 공고별 직접 판정과 같음, 범위가 갈리는 손 사례).
- **D2a(2026-10-22) 접수 상태**: 공고별 청약 접수기간을 `rules/schedules.json`에 원문 인용과 함께 둔다(공고 규칙 파일과 분리 —
  생성 스크립트가 지우지 않게, 골든 불변). `src/schedule.py`가 기준 시각(한국 시간)에 접수 예정·접수 중·마감을 계산하고
  (시작·마감 시각 포함, 장기전세는 순위별 기간), 공고 찾기 화면은 기본으로 "접수 중·예정 공고만" 보여 준다(기준일 선택 가능).
  원문 대조는 인용문 위치 + 데이터의 월·일·시각이 인용문에 있는지까지(`verify_schedules`). `tests/test_d2_schedule.py`.
  **새 공고를 추가하면 schedules.json에도 접수기간을 넣어야 한다(빠지면 원문 대조가 실패).**
- **D2b(2026-10-23) 프로필 저장·판정 API**: 저장 파일 형식 `ccj-profile/1`(`src/profile_io.py` — master: 본인·세대 범위 항목,
  common: 그 밖의 HouseholdProfile 항목, common의 null은 "모름"으로 보존). 판정 요청의 프로필은 저장하지 않는다(로그인해 '내 조건'에
  저장한 조건만 — 아래 '회원·내 조건') — 화면에서
  "내 조건 파일로 저장"으로 내려받고 "불러오기"로 다시 채운다(입력란 대응표 `src/profile_form.py`). 같은 파일이 API `/match`의
  요청 본문이다. API `api/main.py`(FastAPI, `requirements-api.txt` — 화면 배포와 분리): `/health`, `/notices`(접수 상태 포함),
  `/evaluate`, `/match`(only_open·기준 시각). 판정 로직 없음 — src/를 그대로 호출. `tests/test_d2b_profile_api.py`.
  **화면에 질문을 추가하면 `profile_form.WIDGETS`에도 넣어야 한다(빠지면 테스트 실패).**
- **E1(2026-10-24)**: ① 화면·문서 최신화(메인 화면 안내 26건 기준, 지원 범위 안내). 점검 중 **공릉(N1)·봉천(N2) 주거약자용
  주택이 판정도 '아직 지원 안 함' 표시도 없이 빠져 있던 것**을 찾아 `신혼부부·한부모(주거약자용)`(N1), `대학생(주거약자용)`(N2)으로
  추가(`tools/gen_c5_housing_weak.py`, 골든 76개 그룹 — 기존 73개 불변). ② 새 공고 등록용 내부 도구 `tools/notice_intake.py`:
  PDF → 공고일·접수기간(schedules 초안)·소득표 쪽·기준일 리터럴·계층 키워드·유사 공고/생성 스크립트 후보 보고서, `--audit`로
  등록 누락 점검(pytest가 같은 점검). 절차는 `docs/08-adding-a-notice.md`. 판정은 하지 않는다.
- **E2(2026-10-24) 정비**: PDF 추출 텍스트 캐시(`.cache/pdf_text/`, git 제외 — 키 = PDF sha256 + 추출기(2026-11-09부터 pypdfium2) 버전 + 추출·정규화 코드,
  `CCJ_NO_PDF_CACHE=1`이면 끔, CI는 actions/cache), 골든 입력 그룹 단위 생성(`golden_cases.cases(only=…)` — 같은 입력),
  `mvp0/` 삭제, `pytest.ini`(경고 필터 — **ASCII만**: pytest가 OS 인코딩 cp949로 읽는다). 기획 정리 `기획서/PRD_v2.md`(로컬, 저장소 밖).
- **P0(2026-10-25) 공고 업로드 판정 기본형**(주요 기능1, `docs/09`): 메인 화면 사이드바 "공고문 PDF 올리기" → `src/notice_identify.py`가
  식별 — 지문(sha256) 일치 = REGISTERED(바로 판정), 공고일·사업 유형(같은 날 같은 사업이면 1~2쪽에서 **먼저 나오는** 단지명)이 같으면
  SAME_NOTICE_OTHER_FILE(정정 가능성 → 사용자가 체크해야 판정), 그 밖 UNREGISTERED(판정 안 함 + 공고일·접수기간·사업 유형 후보),
  UNREADABLE. 업로드 파일은 디스크에 남기지 않는다(`extract_pages_bytes(cache=False)`). 후보 추출 함수는 `src/notice_candidates.py`로
  옮겼다(`tools/notice_intake.py`는 다시 내보냄). 결과 표시는 3상태 `src/display_status.py`(지원 가능 / 보류—추가 정보·수동 확인 / 지원 불가,
  엔진 5상태 불변). 화면 그리기 `src/upload_view.py`, 화면 점검용 고정 화면 `tools/ui_fixture_upload_view.py`(AppTest는 업로드 불가).
  `tests/test_p0_upload.py`.
- **S2(2026-10-25) What-if**(주요 기능2 보강, `src/whatif.py`, "내 조건으로 공고 찾기" 아래): ① 조건 하나만 부족한 '지원 불가'
  공고·계층 + 그 조건이 소득·총자산·자동차가액이면 **엔진으로 이분 탐색한 원 단위 한도**(원문 해석이 갈리는 조건은 '수동 확인' 구간도 —
  예: N5 지역전략 총자산 345,000,000원 이하 충족, 413,000,000원 이하 수동 확인) ② 시나리오(혼인신고·예비신혼 = 본인+배우자로 새 세대,
  거주지 이전, 세대 분리)로 전 공고 재판정 → 새로 지원 가능·빠지는 공고. 판정 로직 없음(입력만 바꿔 기존 엔진·매처). 공고일 기준이라
  이미 공고된 공고엔 이후 변화가 반영되지 않음 — 화면에 "다음 공고 준비용" 명시. `tests/test_s2_whatif.py`.
- **P1 T3.1·T3.2(2026-10-25) 자동 추출 엔진 — 템플릿·결정론 추출기**(docs/09 §15): 생성 스크립트 PLAN을 `template + params`(파라미터 시트)로,
  문서 조립을 `make_doc()`·`apply_layers()`·`apply_weak()`로 분리(규칙 파일 불변). `tools/templates.py`(템플릿 8종, `gold_sheet`·`build` —
  정답 시트 23장 재생성 23/23 동일), `tools/sheet_extract.py`(날짜 = 발행 기관 관행 + 원문 글자 확인, 문장 = 형제 문장 날짜 맞춤 /
  숫자·Ⅰ/Ⅱ만 다른 문장, 장기전세 소득표 = 기준표×비율 계산이 원문에 전부 있을 때, 검증 관문 = 시트로 규칙 만들어 인용문 대조),
  `tools/eval_extraction.py`(다듬기 14 / 시험 9, `--judge` 판정 일치). 시험용: 빈칸 자동 채움 90%·틀림 0, 판정 같음 76.5%·확정 판정 틀림 0.
  **추출 규칙에 공고 전용 문자열 금지**(테스트가 점검). 시험용 결과로 규칙을 다듬지 말 것. `tests/test_t31_templates.py`·`test_t32_extract.py`.
- **P1 T3.3·T3.4(2026-10-25) 로컬 LLM 슬롯·비교**(docs/09 §16): `tools/llm_slot.py`(Ollama, 답 캐시 `.cache/llm/`), sheet_extract의
  LLM 단계 — **LLM 답은 위치로만, 인용문은 원문에서 잘라 옴**(`snap`, 85% 이상 일치), 주제 겹침 ≥0.35, 지역 목록 정확 일치.
  `eval_extraction --llm ministral-3:3b`. 시험용: 결정론만 90%→LLM 93%(이전 qwen3.5:4b 94%), 틀림 0. **합격 5개 사업
  (청년매입·LH 신혼·든든전세·장기전세·장기전세2)은 결정론만으로 판정 100% 같음 → P2를 AI 없이 열 수 있음.** 모델: D:\ollama\models
  (Ollama 앱 설정 DB `settings.models` + `OLLAMA_MODELS`). **중국 개발 모델은 쓰지 않음** — 기본 `llm_slot.DEFAULT_MODEL` =
  **gemma4:e2b**(2026-11-01 교체, docs/09 §20 — 이전 ministral-3:3b §18), 받아 둔 모델은 이것 하나. `tests/test_t33_llm.py`(가짜 슬롯).
- **P2 준비(2026-10-25, docs/09 §17)**: 검증 관문에 ① **기준표 연도 확인**(`reference_guard` — 기준표를 직접 참조하는 조건은
  등록 형제 공고들이 공통으로 싣는 기준표 대표 금액이 새 공고에 없으면 보류; 인용문에 금액이 없는 조건이 연도가 바뀌어도 통과하던 구멍)
  ② **새 제한 문구**(`new_restrictions` — 규칙이 인용하지 않는 지역·모집 제한 문구면 '지원 가능'→'수동 확인'). 초안 판정 입구
  `src/draft.py`(합격 5개 사업만 — `PASSING`, AI 없음, 업로드 저장 안 함). 화면 연결은 아직(실제 새 공고로 시험 후). `tests/test_p2_prep.py`.
  행복주택 1순위 지역 조건·SH 신혼·미리내집 문장은 **고도화 단계 백로그**(2026-10-25 결정).
- **A단계(2026-10-27)**: A1 `notice_intake.py --draft [--save-draft 초안.json]` — 보고서 8절에 추출 초안(채운 값·보류·근거 쪽,
  규칙을 만들어 본 결과, 생성 스크립트에 붙여 넣을 PLAN 항목·index.json 항목). A2 **운영자 미리보기** — 메인 화면 업로드에서 미등록 공고를
  운영자 모드일 때만 '검증 전 초안'으로 판정(`src/operator_mode.py`: 주소 `?operator` + 비밀번호 secrets `operator_password` 또는
  환경변수 `CCJ_OPERATOR_PASSWORD`, 잠금은 위젯 콜백으로 — 중간 `st.rerun()`은 아래 위젯 값을 되돌림). 추출기는 운영자 경로에서만
  불러온다(공개 화면 영향 없음). `draft.evaluate_draft`(엔진 결과 그대로·판정만 낮춤), `tests/test_a_stage.py`, 화면 점검 17단계
  (`tools/ui_fixture_draft.py` — 업로드·식별만 바꿔 끼우고 app.py를 그대로 실행).
- **B2 비교 도구(2026-10-28, docs/08 2-2)**: `notice_intake.py --save-draft`가 **초안 스냅샷**(규칙 + 판정을 낮추는 보류 조건·제한
  문구, `draft.to_snapshot`/`from_snapshot`)을 `docs/draft-checks/<분석 키>.draft.json`에 저장 — **등록 작업 전에**(등록하면 그 공고가
  형제가 되어 초안이 자기 정답을 봄), 덮어쓰기 거부. 등록 후 `tools/draft_compare.py <스냅샷>`이 그 공고의 골든 입력으로 초안·등록
  판정을 화면 표시 기준으로 비교(같음 / 초안이 더 조심 / **위험: 초안이 확정인데 다름 — 0건이어야, 있으면 종료코드 1** / 초안 판정 없음).
  `tests/test_b2_compare.py`.
- **자동 판정 v3(2026-10-28~, `docs/10-auto-judgment-v3.md`)**: 실서비스 방향 — 미등록 공고도 **룰 엔진 자동 판정이 기본**,
  보류는 그 사용자의 결론이 실제로 갈릴 때만. 구조: 조건 부품 사전(583개 조건 → 유형 16) · 값 검증 + 근거 위치 · 사용자 단위 확정 ·
  조항 장부 · 등급제(검증됨·자동 확정은 배지 없음). 저장 = Neon(PostgreSQL) + git. 구현 순서 ①~⑥(docs/10 §5).
  ①-1 완료: `sheet_extract.relocate`(값·핵심 표현이 같은 원문 구간을 근거로), 평가 `eval_extraction --loo`(실제 새 공고 조건)·
  근거 위치 검사(`same_place`, ALT=다른 곳·같은 값). ①-2: 표현 사전(`phrasebook` — 같은 판정식의 다른 공고 원문 표현), 근거 없는
  조건 보류, 평가 정답 누출(gen_c1 OVERRIDES) 제거 — loo 보류 22→7, 틀림 0, 자동 채움 97%. `tests/test_v3_relocate.py`.
  ②-1 조항 장부 `tools/clause_ledger.py`: 조건처럼 보이는 문장을 근거 / 형제 공고에도(등록 결과가 정답 표시) / 무관 범주 / **미분류**로 —
  등록 26건 미분류 120(합격 사업 공고 0~5), 끼워 넣은 새 조건 4/4 검출. 검토 목록 `docs/clause-ledger-review.md`. `tests/test_v3_ledger.py`.
  **조항 장부 빈틈 대책(2026-11-15, docs/09 §23)**: 부드러운 제한 말투도 조건형 문장으로, 근거는 인용을 지운 나머지에 새 제한이 없을 때만 —
  독립 새 조건 검출 16% → 58%, 틀린 확정(①②③) 0, 늘어난 보류(④ 14.2 → 30.5%)는 R-③(공고 단위 해소)·R-①(질문형 확인)이 받는다.
  **2단계 API 판정자(2026-12-05, docs/14 13절)**: 미분류 문장을 Claude API 모델 둘(`api-opus-5-5-high`·`api-sonnet-5-5-high` — 이름 불변)이
  따로 판정해 R-③ 두 판정자 규칙으로 기록 — `tools/api_judge.py`, 워크플로 `api-judge.yml`(수집 작업이 끝나면 바로, 1회 공고 20건·$2 고정 상한, 변수 `CCJ_API_JUDGE_ENABLED`로 켜고 끔).
  대상은 접수 중·예정 공고, 두 답이 모두 성공할 때만 기록. 판정 완료 뒤 다시 분석해 새로 생긴 미분류 문장(판정 기록 없음)은 그 문장만 보충 판정(빈틈 4, `clause_resolution.unjudged`). 키는 `CCJ_ANTHROPIC_API_KEY`(절대 `ANTHROPIC_API_KEY` 아님).
  **안전 스위치 변경 번호(2026-12-08)**: 되돌리기·사업 멈춤·예비 판정 멈춤은 API 다음 요청부터 — 대상 표 5개의 트리거가 `cache_gen` 번호를
  올리고 API는 번호가 같을 때만 기억을 쓴다(번호를 못 읽으면 보수적으로, 표가 없으면 예전 시간 기준). 트리거 정의를 바꾸면 `store.GEN_TRIGGER` 판을 올릴 것,
  되돌리기는 코드 먼저 → 트리거 → 함수 → 표(docs/14 '안전 스위치 변경 번호'). 점검 `GET /health/gens`(화면은 부르지 않음).
  정의·산정형 새 조건('…도 세대구성원에 포함' 등)은 아직 못 잡음((a) 실제 새 공고에서 비용 측정 중 — 결과 화면 '확인하지 않은 것'에 산정 특례 표시).
  ③-1 등급·사용자 단위 확정 `src/grading.py`: 계층 등급(자동 확정/일부 확인), 결론이 갈리는 사용자만 보류('원문 확인 N건' + 쪽·조건),
  계층 구성 빈칸이 보류면 없는 계층을 '해당 없음'으로 단정하지 않음(`grading.offered`). 초안에 조항 장부 연결(`Draft.unclassified`),
  평가용 `make_draft(exclude=)`. 화면: 자동 판정 **공개 스위치**(secrets `auto_judge_public`/`CCJ_AUTO_JUDGE_PUBLIC`, 코드 기본 꺼짐 — **운영 Render는 2026-11-01 켬**(render.yaml)),
  공통 문구 `display_status.COMMON_NOTE`, 화면 점검 18단계. 평가 `tools/eval_v3.py`(`docs/eval-v3.md`): 위험 0, 같음 65.6%,
  사용자 단위 보류 10.1%, 판정 없음 24.2%. `tests/test_v3_grading.py`.
- **v3 ④(2026-10-31~) 구조**: 공개 화면 Next.js(Vercel) · 판정 API FastAPI(`api/main.py`, Render 싱가포르, Docker) · DB Neon(AWS 싱가포르) ·
  운영자 화면만 Streamlit(운영자 PC). ④-1 공유 저장소 `src/store.py`(테이블 6개, `DATABASE_URL` → 로컬 `.streamlit/secrets.toml` →
  없으면 NullStore — **판정은 DB 없이도 같다**), 분석 입구 `src/analysis.py`(원문 sha256 + 엔진 판(코드·형제 시트 해시)으로 분석 재사용,
  LH·SH 공고만 후속 작업·PDF 임시 보관). 표준 PostgreSQL만(Neon 전용 기능 금지). **테스트·화면 점검은 운영 DB를 쓰지 않는다**
  (conftest·ui_fixture가 NullStore로) — DB 시험은 `TEST_DATABASE_URL`의 임시 스키마(CI postgres 서비스). `tests/test_d4_store.py`.
  ④-2 API `POST /upload`(식별 → registered/confirm/analysis/none, 자동 분석은 `CCJ_AUTO_JUDGE_PUBLIC`일 때만), `/evaluate`에 `sha256`
  (올린 공고 — 메모리 → 저장소), 응답에 `display`·`checks`·`common_note`. 배포 `Dockerfile`(+`tools/warm_cache.py`)·`render.yaml`,
  CI `docker` 작업이 이미지를 띄워 확인. **API에 기능을 더하면 화면(Streamlit)과 같은 판정인지 테스트로 맞출 것.** `tests/test_d4_api_upload.py`.
  ④-3 PC 보강 작업기 `tools/worker.py`(enhance 작업 → `make_draft(slot=)`로 재분석, 나아졌을 때만 저장, 자동 확정이면 PDF 삭제·아니면 review,
  Ollama 꺼짐이면 안 가져감, `--once`/`--status`). 실측: 지금 남는 보류는 LLM 경로 밖이라 나아짐 없음(⑤에서 경로 확대). `tests/test_d4_worker.py`.
  ④-4 공개 화면 `web/`(Next.js 15·Tailwind, **PC 브라우저 먼저, 모바일 웹은 그다음**): 판정 로직 없음 — API `GET /form`(입력 양식 =
  `src/form_spec.py`, Streamlit도 같은 정의 사용)대로 그리고 `/evaluate` 결과를 보여 준다(생년월일 → 만 나이는 API가). 금액 기본값은 '모름'.
  **입력 항목을 추가·변경하면 `src/form_spec.py`만 고칠 것**(`tests/test_d4_form.py`가 모든 계층 입력을 묻는지 확인). 화면 점검
  `cd web && npx playwright test`(API·화면 직접 띄움, `CCJ_STORE=off`), CI `web` 작업. 용어: '지인 베타'가 아니라 '베타'.
  ④-4 2차 `/find`(내 조건으로 공고 찾기): 양식 `form_spec.master_form()`(Streamlit 찾기 화면과 같은 항목 — `master.x`는 저장 파일의 master),
  API `GET /match/form`·`/match`(+3상태·접수 일정·near_misses)·`POST /whatif`(시나리오 — src/whatif.py 그대로). 저장 파일은 브라우저 안에서만.
  `tests/test_d4_match.py`, `web/e2e/find.spec.ts`.
  배포: API Render `ccj-api`(master 자동, 무료 — 15분 쉬면 잠듦) · 화면 Vercel(Root `web`). 화면은 열 때 서버를 깨우고 늦으면 '서버 시동중' 안내.
  등록 공고의 추가 확인 사실(`src/extra_facts`)은 미리 계산한 표 `rules/registered_facts.json`(`src/registered_facts.py`)에서 읽는다 — 첫 `/match`가
  75건 원문을 읽어 CI 41초·운영 9초 걸리던 것(2026-12-06, 화면 점검이 가끔 실패하던 원인). **새 공고를 등록하거나 extra_facts.py를 고치면
  `python tools/build_registered_facts.py`**(pytest `test_registered_facts.py`가 확인, 옛 표·표에 없는 공고는 원문에서 — 답은 같음).
  공고 수집(2026-12-05): 매일 KST 9·12·15·18·21시 — Vercel Cron(`web/vercel.json`) → `web/src/app/api/cron/collect`(`CRON_SECRET`) →
  GitHub `collect-live-notices` 실행(토큰 `GH_COLLECT_DISPATCH_TOKEN`, Vercel 서버 환경변수). GitHub 예약은 같은 시각 예비, 판이 바뀌는
  병합은 push로 곧바로 재분석(docs/12 '수집 간격 다시 정함', `tests/test_collect_schedule.py`).
  A단계(2026-11-01): 사업 이름표 확대·NOT_NOTICE(`notice_candidates`), 업로드 한 번 읽기·식별 캐시(`identifications`),
  사업별 자동 강등(`program_health` — `draft_compare --record`, `tools/program_health.py`). 상세 docs/10 A단계.
  B단계(2026-11-01): 새 행복주택 공고 N27(과천 S12)·N28(구리갈매) 등록 — 얼린 초안과 B2 비교 위험 0. 조항 장부 우선공급 절·시설 안내,
  추출기 '출생일…이후'·가운뎃점 없는 주거약자 문구 보강. 상세 docs/10 B단계.
  C단계(2026-11-01): 운영자 검토 화면 `pages/9_운영자_검토.py`(대기열·사업별 멈춤·집계), 업로드 횟수 제한(`CCJ_UPLOAD_PER_HOUR`, 기본 0 = 꺼짐 —
  사용자 결정, IP 저장 안 함), 이용 안내 `web /about`.
  2026-11-01: 자동 판정 공개 사업 8종(`draft.PASSING` — 행복주택·SH 신혼/미리내집·SH 장기미임대 추가), 서비스 이름 '청약 포청천'
  (메뉴 재판소 `/`·청약 흥신소 `/find`·내 조건(당시 이름 '내 조건 등록하기') 준비 중).
  G1(2026-11-01): 1순위 지역 해석기(결정론, 공고별 지역 목록)·주거약자 계층(대학생·트랙형)·조항 장부 오탐 줄이기 — 상세 docs/10 G1.
  G2(2026-11-01): 새 실공고 20건(등록 전 초안 얼림) — 입주자격 완화 공고 판정 중지·'/' 든 조건 ID 보류 버그 수정, N29(신혼Ⅱ 3차)·국민임대 판정 틀 `lh.national_rental`(tools/gen_c6_public.py, N30~N32, 처음 보는 부천 위험 0 — 당시 '공개는 새 공고 2건 더 필요', 11-02 결정으로 공개), 영구임대 판정 틀 `lh.permanent_rental`(N33 양주회천·N34 부천, 별표3 신분 트랙 + 입력 5개 — 당시 '검증용 LH 공고 3건 필요', 지금은 검증 상태를 올리는 절차), 통합공공임대 일반형 `lh.integrated_rental`(2026 기준중위소득 표 `income_standard_median`, N35 평창·N36 강서염창 처음 보는 공고 위험 0 — 일자리연계형은 차단), 식별: 같은 날 같은 사업 후보가 하나여도 단지 이름 확인 — 상세 docs/10 G2.
  G4(2026-11-01): 공공임대(10년·분양전환·50년) 예비입주자 `lh.public_rental`(N37~N44, 처음 보는 공고 5건 위험 0 → PASSING 공개), 새 입력 rewin_restricted·청약통장 기간·횟수 — 상세 docs/10 G4.
  G3(2026-11-01): 신혼희망타운 공공분양 `lh.newlywed_town_sale`(N45~N48, 단순형·정규형, 처음 보는 공고 2건 위험 0 — 당시 공개 전, 11-02 결정으로 공개), 기준표 income_standard_nhtown, 새 입력 past_special_supply, 계층 '예비신혼부부' — 상세 docs/10 G3.
  G3-2(2026-11-01): LH 공공분양 `lh.public_sale`(N49 양주회천 A-26·N50 안산신길2 B-1 처음 보는 공고 위험 0 — 당시 공개 전, 11-02 결정으로 공개), 특별공급 5종 + 일반공급 60㎡ 이하/초과, 기준표 income_standard_sale, 새 입력 부동산 가액·생애최초 3종·노부모 3년 — 상세 docs/10 G3-2.
  **2026-11-02 사용자 결정: 판정 틀이 있는 사업은 모두 새 업로드 자동 판정 공개**(PASSING 15종 — 처음 보는 공고 3건·독립 검증은 권장 절차로).
  **2026-11-14 공개 원칙(사용자 결정, docs/13 2-4)**: A안(판정 틀이 있으면 공개) + 규칙 기반 파이프라인(공고 관문·사업 등급·공개 후 표본 비교) +
  검증 상태 표시 — 처음 보는 공고 비교·독립 검증은 공개 조건이 아니라 검증 상태를 올리는 절차. **'처음 보는 공고 위험 0'은 초안이 실제로
  판정한 비교만 센다**(차단·미지원으로 판정 없음 100%인 N61~N68·N72·N74 비교는 검증 근거 아님 — 비교 보고서 제목도 '판정하지 않음'으로).
  G3-3(2026-11-01): SH 토지임대부 분양 `sh.land_sale`(N51 마곡17·N52 고덕강일3 처음 보는 공고 위험 0 — 당시 공개 전, 11-02 결정으로 공개), 청년 특공·총자산·투기과열 1순위, 기준표 income_standard_youth_sale, 새 입력 본인 과거 주택 소유·세대 5년 내 당첨 — 상세 docs/10 G3-3.
  처음 보는 실공고 5건(2026-11-08): N58 인제서화 국민임대·N59 부산모라 통합공공임대·N60 SH 2025년 1차 국민임대·N61·N62 고령자복지주택 — 등록 전 초안 얼림, B2 모두 위험 0(단 N61·N62는 초안이 막혀 판정하지 않음 — 검증 근거 아님). 보강: 국민임대 `money`(원 단위 자산 표), SH 국민임대 `edition`(앞선 해 소득표 `income_standard_sh_public_2024`·자산 한도), 고령자복지주택 정규식, 표 영역 쪽 경계 자르기. 전체 평가 같음 73.8%·위험 0 — 상세 docs/10.
  모바일 웹 = 같은 화면 반응형(lg 미만 1단). **화면을 고치면 PC·휴대폰 둘 다 점검**(Playwright pc-chromium·mobile-chromium, `e2e/mobile.spec.ts`).
- **표 칸 위치 읽기(2026-11-01, docs/09 §19 — 평가 단계, 판정 경로 미연결)**: `src/pdf_tables.py`(pdfplumber **0.11.9 고정** — 0.11.10은
  Pillow ≥12.2라 streamlit과 충돌) — 선(lines)·글자 좌표(words) 두 방법, 소득 기준표 해석(1·2인 가산 풀기 등), 검증 4종(교차·일관성·방법 일치·
  기준액 묶음 대조). 평가 `tools/eval_tables.py`(`docs/eval-tables.md`: 틀린 칸 0, 복원율 99.9%), `tests/test_pdf_tables.py`.
  **새 기준표 JSON을 추가하면 `python tools/eval_tables.py`로 묶음·틀린 칸 0을 확인**(기준액이 다른 표는 자동으로 따로 묶음).
  **적용(2026-11-02, docs/09 §21)**: 기준 연도가 바뀐 공고 → `reference` 작업 → 운영자가 `tools/reference_candidate.py`(또는 운영자 검토
  화면)로 새 기준표 후보를 원문과 대조해 `successor_of`를 단 새 표로 등록(docs/08 4절) → 같은 연도 새 공고는 자동 분석이 그 표로 바꿔 판정
  (`sheet_extract.swap_successors`). 결정표 금액이 원문 표의 다른 가구원수 칸에만 있으면 보류(`table_positions`). OCR(Mistral)은 보류.
- **회원·내 조건(2026-11-03 사용자 결정 — 개인정보 서버 저장 허용)**: `src/accounts.py`(이메일+비밀번호, 6자리 인증 코드 메일 —
  `src/mailer.py`, 비밀번호 scrypt·코드·세션 토큰은 해시만), `api/accounts_api.py`(/auth/*, /me, /me/profiles CRUD·/match — Bearer 토큰).
  화면은 `web /api/account/[...path]`가 httpOnly 쿠키로 중계, `/signup`·`/login`·`/reset`·`/me`(내 조건 — 여러 개·대표·작성 중·
  완성도)·`/privacy`·`/terms`. 내 조건은 ccj-profile/1에서 **민감 항목(SENSITIVE — 수급·장애·국가유공자 등)을 빼고** AES-GCM 암호화
  (`CCJ_PROFILE_KEY` — 만드는 명령·운영 설정은 `docs/11-account-setup.md`), DB는 Neon 싱가포르 그대로 + 가입 때 국외 이전 동의(필수 동의 3개). 탈퇴 즉시 파기, 1년 미접속은
  `tools/purge_accounts.py`(GitHub Actions `purge-accounts` 매주 — 비밀값 `PROD_DATABASE_URL`이 있을 때만). 계정 기능은 공유 저장소와 같은
  스위치 — NullStore(시험·`CCJ_STORE=off`)면 503, 화면 점검만 `CCJ_ACCOUNTS_MEMORY=1`(메모리 회원 저장소)·`CCJ_MAIL_BACKEND=file`
  (`CCJ_MAIL_FILE`에 인증 코드)로 켠다(`web/e2e/account.spec.ts`). `tests/test_accounts.py`.
- **서비스 관리(관리자, 2026-12-08 사용자 결정)**: `api/admin_api.py`(`/admin/*`) — 공고 현황·사업별 자동 판정 멈춤·켜기(쓰기는 `store.set_demoted` 하나)·
  이용 집계·회원 목록(이메일·가입일·마지막 로그인·저장한 조건 수만). 관리자 = 회원 중 Render 환경변수 `CCJ_ADMIN_EMAILS`의 이메일(DB 역할 칸 없음, `/me`의 `admin`),
  **비관리자에게는 모든 /admin이 404**(`tests/test_admin_api.py`가 경로 전수 확인 — 관리자 경로를 더하면 그대로 통과해야 함). 로그·오류에 이메일을 남기지 않는다. 지정 방법 docs/11 4절.
- **시·군 거주 요건(A안, 2026-12-06 사용자 결정, `docs/15`)**: 광역 단위 아래 시·군·구 `rules/reference/cities.json`(정규 이름 "경상북도 구미시")·
  도우미 `src/cities.py`(resolve — 모호하면 None·보류), 프로필 `residence_city`(흥신소 추가 질문에서만 — 양식 `ask_only`·`options_by`).
  **regions.json은 '전남광주통합특별시' 하나**(2026-07-01 출범) — 예전 이름은 `aliases`로 저장값·수집 지역 칸을 읽을 때만 바꾼다(`profile_io.upgrade_common`),
  공고문 요건의 맨 이름 '광주광역시'는 풀지 않는다. **regions.json·cities.json은 분석 판(analysis.CODE)** — 고치면 재분석. `tests/test_city_residence.py`.
- pytest: 총 **2153개 전부 통과**(33개는 환경에 따라 건너뜀 — 실제 DB 시험은 `TEST_DATABASE_URL`이 있을 때)(캐시가 있으면 약 2분, 처음엔 PDF 추출로 +2분). 화면 점검: `python tools/ui_smoke.py`(4~6분, 18단계).
  **생성 스크립트(tools/gen_*.py)를 고친 뒤에는 반드시 다시 돌려 `git status rules/`가 의도한 변경만 보이는지 확인할 것.**
- **다음 과제**: 사용자가 넣을 실제 새 공고로 B1 등록·B2 두 번째 시험(**등록 전 먼저** `--draft --save-draft` → 등록 →
  `draft_compare.py`) → C1 초안 판정 공개 여부 결정. (선택) 2단계 T2.2 독립 검증 대조 도구.
  새 공고 추가는 사용자가 별도 진행(백로그, `docs/08-adding-a-notice.md`). 상세는
  docs/04-open-items-and-next-steps.md 맨 위 "다음 과제". 사람이 할 일(독립 검증 워크시트, LH 질의)은 계속 보류 중.

## 반드시 지켜야 할 원칙 (요약 — 근거는 docs/01-decisions-log.md)

1. **LLM은 공고문 파싱에만 쓴다. 자격 판정(verdict)은 100% 결정론적 코드로만 한다.**
2. **verdict는 5상태다**: `ELIGIBLE` / `INELIGIBLE` / `NEEDS_INFO` / `MANUAL_REVIEW` /
   `NOT_OFFERED`. `NOT_OFFERED`(이 공고엔 해당 계층 자체가 없음)를 `INELIGIBLE`과 절대 섞지 말 것.
   **`NEEDS_INFO`(사용자가 정보를 더 넣으면 해결)와 `MANUAL_REVIEW`(정책 해석 미확정·자기신고
   의존 — 정보를 더 넣어도 해결 안 됨)를 섞지 말 것.** 우선순위: 확정 불충족 > MANUAL_REVIEW >
   NEEDS_INFO > ELIGIBLE. 원문 표에 없는 조합이나 해석이 갈리는 조건은 임의로 한쪽을 택해
   통과/탈락시키지 말고 `resolve_interpretations()`로 여러 해석을 계산해 갈릴 때만 MANUAL_REVIEW.
3. **score = 충족 필수조건 수 / 전체 필수조건 수.** "당첨 확률 예측"이 아니다 — ML로
   당첨 가능성을 추정하는 기능은 MVP 범위에서 명시적으로 제외되어 있다.
4. **등본에 이미 적힌 사실(세대주/세대원 여부, 1인가구 여부)은 Rule Engine이 추론하지
   않는다.** 프로필 입력값으로 그대로 받는다. **이 정보가 `None`(미확인)이면 절대 특정
   값(예: 세대주)으로 추정하지 말고 `NEEDS_INFO`로 처리한다** — MVP0.1에서 이 원칙이
   깨져 있던 버그를 수정했다(rule-coverage-matrix.md 버그 5번).
5. **소득과 자산은 "가구원수" 산정 기준이 계층마다, 심지어 같은 계층 안에서도 서로
   다르다.** 예: 청년(세대원)은 소득 판정 시 가구원수를 무조건 1로 고정하지만, 자산
   판정은 실제 가구원수를 그대로 쓴다 — 이 비대칭을 절대 하나로 합치지 말 것.
   (자세한 표는 docs/02-data-schema.md, 코드는 src/notices_data.py)
6. **미입력(모름)과 실제 0/False는 다르다.** `monthly_income`/`total_assets`는
   `Optional[int]`이고 `None`은 미확인, `0`은 실제 무소득/무자산이다. 새 필드를 추가할
   때도 이 구분을 유지할 것 — 엔진에 `None`이 들어와도 예외 없이 `NEEDS_INFO`로
   귀결되어야 한다(`validate_profile()`로 사전 검증).
7. **혼인기간/자녀연령처럼 날짜가 걸린 조건은 "만 나이 floor 공식"으로 계산하지 않는다.**
   `years_elapsed(start,on)<=N` 같은 floor 방식은 "N년 경과+1일"을 "N년 이내"로 잘못
   통과시키는 경계 버그가 있다(MVP0.1에서 실제로 잡음). 반드시 `rule_engine.is_within_years()`
   처럼 "정확한 컷오프 날짜와의 직접 비교"를 쓸 것. 원문에 리터럴 컷오프 날짜가 있으면
   그 값을 그대로 쓰고(N1), 없으면 근사치임을 명시할 것(N3, rule-coverage-matrix.md §3).
   **기준일 관행은 발행기관마다 다르다**: LH는 혼인 7년 = 공고일−7년 당일, SH는 공고일−7년의 **다음 날**
   (SH25 p.13 "2019.4.25. 이후, 당일포함" — 공고 4.24). `marriage_cutoff`는 LH 관행이다. SH 공고에는
   원문 날짜 리터럴을 쓸 것(docs/07 §3).

## 파일 구조

- `docs/00-project-overview.md` — 사업 배경, 시장조사 결론, MVP 타깃/범위
- `docs/01-decisions-log.md` — 설계 중 발견한 이슈와 해결 과정 전체 (가장 중요, 자주 참조)
- `docs/02-data-schema.md` — programs/notices/rules/reference_values/income_basis 스키마
- `docs/03-validation-methodology.md` — 테스트 프로필을 어떻게 설계했고 이 검증의 한계는
  무엇인지 (반드시 읽을 것 — "36/36 통과"가 의미하는 것과 의미하지 않는 것)
- `docs/04-open-items-and-next-steps.md` — 아직 안 끝난 것, 다음에 할 것
- `docs/rule-coverage-matrix.md` — **MVP0.1 원문·구현 대조표** (재현한 버그, 확인이 필요한
  원문 해석 쟁점, 지원 범위 밖 항목 — 규칙을 고치기 전에 반드시 먼저 볼 것)
- `src/rule_engine.py` — 판정 엔진 본체 (HouseholdProfile, RuleCondition, evaluate(),
  validate_profile(), 날짜 컷오프 헬퍼)
- `src/notices_data.py` — `rules/`에서 로드한 N1/N2/N3·`ALL_NOTICES`를 내보내는 호환 계층(규칙 본체 아님)
- `src/rule_data.py` — JSON 규칙 로더·조건식 컴파일러(닫힌 연산자 집합, 로드 시 구조·참조 검증)
- `rules/` — **규칙의 원본**: `notices/N1~N26.json`(조건·결정표·출처·검수 상태·미지원 계층), `reference/income_standard*.json`·`regions.json`
- `sample_lh/`·`sample_sh/` — 공고문 PDF 원본(원문 대조 도구가 `source.document` 파일명으로 찾는다)
- `tests/golden/` + `tools/regen_golden.py` — 골든 스냅샷(고정 입력 152,747건의 결과 기록)과 재생성 도구
- `tools/verify_sources.py`(원문 대조), `tools/ui_smoke.py`(화면 헤드리스 점검), `tools/gen_c1_notices.py`(템플릿 기반 공고 생성), `tools/gen_c3_layers.py`(새 계층 추가), `tools/gen_c4_lh.py`(LH 매입임대·든든전세), `tools/gen_c4_sh.py`(SH 매입임대·장기미임대), `tools/gen_c5_housing_weak.py`(주거약자용), `tools/gen_c5_jeonse.py`(SH 장기전세·장기전세2)
- `src/priority_scoring.py` — 우선공급 배점(verdict와 분리된 별도 점수)
- `src/profiles_data.py` — 테스트용 프로필 12개 + 수기 정답지
- `src/explainability.py` — EvaluationResult → 사용자용 근거 문구(Explanation) 변환
- `app.py` — 운영자(관리자) 화면 시작 파일(Streamlit, 2026-11-12 정리): 메뉴만 — `ops/review.py`(운영자 검토, 첫 화면)·`ops/preview.py`
  (공고문 초안 미리보기 = 예전 app.py 공고 하나 판정). 운영자 확인은 비밀번호(Cloud는 비공개 앱 + 비밀번호 — 로그인 이메일은 Streamlit 1.42+에서 못 받음).
  예전 `pages/1_내_조건으로_공고_찾기.py`는 삭제(공개 화면 /find/all이 맡음). 판정 로직 없음
- (`mvp0/` 초기 스냅샷은 E2에서 삭제 — git 이력에 있음)
- `tests/` — pytest 스위트, **총 616개**(회귀 36 + 경계값 32 + 자녀가산 9 + 우선공급배점 5 +
  explainability 6 + MVP0.1 28 + MVP0.2 34 + MVP0.3 22 + 규칙 데이터화·골든·가구원수 모순 MVP0.6·원문 대조 P4·C1 공고 추가·C2 지역·C3 새 계층)
- `data/*.xlsx` — MVP0 설계 워크북 원본 (programs/notices/rules/reference_values/
  income_basis/profiles/match_matrix 시트 — 코드보다 사람이 보기 편한 원본)

## 실행 방법

설치·앱 실행·테스트 실행 방법은 [README.md](README.md)에 정리했다(중복 방지를 위해
여기서는 요약만): `pip install -r requirements.txt` → `streamlit run app.py` /
`cd tests && python -m pytest -q`.

@docs/01-decisions-log.md
@docs/03-validation-methodology.md
@docs/rule-coverage-matrix.md
@docs/lh-inquiry-questions.md
