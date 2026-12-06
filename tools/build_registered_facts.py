# -*- coding: utf-8 -*-
"""build_registered_facts.py — 등록 공고의 추가 확인 사실 표(rules/registered_facts.json)를 원문 PDF에서 다시 만든다(2026-12-06).

    python tools/build_registered_facts.py           # 다시 만들어 저장
    python tools/build_registered_facts.py --check   # 저장된 표가 지금 원문 계산과 같은지만(다르면 종료코드 1)

새 공고를 등록했거나 src/extra_facts.py(사실 목록·찾는 문장)를 고쳤으면 다시 만든다 — pytest(test_registered_facts.py)가 확인한다.
설명은 src/registered_facts.py.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

import registered_facts as RF  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="저장하지 않고 같은지만 확인")
    args = ap.parse_args(argv)
    data = RF.build()
    text = RF.dumps(data)
    old = RF.TABLE.read_text(encoding="utf-8") if RF.TABLE.exists() else ""
    if args.check:
        same = old.replace("\r\n", "\n") == text
        print("같음" if same else f"다름 — python tools/build_registered_facts.py 로 다시 만드세요 ({RF.TABLE.relative_to(ROOT)})")
        return 0 if same else 1
    RF.TABLE.write_text(text, encoding="utf-8", newline="\n")
    print(f"저장: {RF.TABLE.relative_to(ROOT)} (공고 {len(data['facts'])}건)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
