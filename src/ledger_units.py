"""조항 장부 문장 자르기 판 — src/(clause_resolution·store)와 tools/clause_ledger가 같은 값을 본다.

판이 바뀌면 문장 단위가 달라지는 곳이 생기고, 그 단위의 문장 id(clause_resolution.sentence_id —
`sha256[:16]:쪽:sha1(정규화 문장)[:12]`)도 바뀐다. 해소 기록(clause_resolutions)은 이 판 번호와 함께 저장하고
지금 판의 기록만 읽는다. 판을 올릴 때 옛 기록 옮기기 점검은 `python tools/units_diff.py --records …`(읽기만).

v2(2026-11-03) 쪽 번호 줄 건너뜀 · v4(2026-11-09) 추출기 pypdfium2·줄 안 목록 기호 ·
v5(2026-11-30) 원문자 한글(㉮·㉠)·괄호 한글((가)·㈎)·(주) 머리표 + 글머리표(▪·●·◦·‑·∙ 등)·괄호 숫자(⑴)·로마 숫자 머리표도 새 단위
"""

UNITS_VERSION = 5
