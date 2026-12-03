# -*- coding: utf-8 -*-
"""build_program_phrases.py — 사업별 표준 문구 사전(2026-12-03 사용자 결정 '방향 반영 + 사업별 사전' ②).

같은 사업(판정 틀) 등록 공고 2건 이상에 거의 같은 조건형 문장(장부 단위)을 모으고, 사람이 단 처리 표시로 사전을 만든다.

    python tools/build_program_phrases.py --candidates lh.happy_housing lh.public_sale   # 후보 목록(분류할 것) → docs/program-phrases-review.md
    python tools/build_program_phrases.py --build                                         # 분류표 + 후보 → rules/reference/program_phrases.json

처리 표시(rules/reference/program_phrase_labels.json — 문장 지문 → 처리):
  rule  = 판정 틀이 이미 판정함(장부가 규칙 근거로 고른 문장은 자동)
  help  = 입력 도움말이 다룸(form_spec *_DETAIL·전국 공통 문구 사전과 같은 산정 규정)
  widen = 넓힘 전용(판정 틀이 떨어뜨릴 사람을 들임 — '지원 가능'을 막지 않는다)
  none  = 조건 아님(안내·절차) — 판정자가 잡지 않는 줄이지만 사전에 넣어 둔다
  narrow = 진짜 좁힘 — 사전에 넣지 않고 판정 틀 보강 후보로(사람 검토, docs/program-phrases-review.md)
제외(EXCLUDE): 묶음 K 시험 공고(N10 등록 공고, 6ec8095d63bb 측정 공고)는 재료에서 뺀다(피드백 세션 12-03). 항목은 제외 뒤에도 등록
공고 2건 이상에서 나와야 한다. 항목마다 재료 공고 번호를 남긴다.
"""
import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

EXCLUDE = ("N10",)                     # 묶음 K 시험 공고(등록). 측정 공고 6ec8095d63bb는 재료로 쓰지 않는다(등록 공고만 재료)
MIN_NOTICES = 2
LABELS = ROOT / "rules" / "reference" / "program_phrase_labels.json"
OUT = ROOT / "rules" / "reference" / "program_phrases.json"
REVIEW = ROOT / "docs" / "program-phrases-review.md"
HANDLINGS = ("rule", "help", "widen", "none", "narrow")


def fp(key: str) -> str:
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def candidates(template: str, exclude=EXCLUDE):
    """→ [{key, fp, notices, source, auto}] — 같은 사업 등록 공고(제외 뒤) 2건 이상에 거의 같은 조건형 장부 단위. 전국 공통 문구
    사전에 이미 맞는 문장은 뺀다. auto = 장부가 규칙 근거로 고른 문장이면 'rule'."""
    import clause_ledger as CL
    import common_phrases as CP
    nids = [n for n in CL.template_siblings(template) if n not in set(exclude)]
    groups = []                                   # [{key, notices:set, source, evidence}]
    for nid in nids:
        lab = {u: lb for _, u, lb in CL.ledger_for_registered(nid)}
        for page, u in CL.registered_units(nid):
            k = CP.key(u)
            if len(k) < CP.MIN_LEN or not CL.CONDLIKE.search(k) or CP.match(k):
                continue
            g = next((g for g in groups if g["key"] == k or CP.same(g["key"], k)), None)
            if g is None:
                g = {"key": k, "notices": set(), "source": f"{nid} p.{page}", "evidence": False}
                groups.append(g)
            g["notices"].add(nid)
            g["evidence"] |= lab.get(u, "").startswith("근거")
    out = [{"key": g["key"], "fp": fp(g["key"]), "notices": sorted(g["notices"], key=lambda n: int(n[1:])),
            "source": g["source"], "auto": "rule" if g["evidence"] else ""}
           for g in groups if len(g["notices"]) >= MIN_NOTICES]
    return sorted(out, key=lambda c: (c["auto"], -len(c["notices"]), c["key"]))


def load_labels():
    return json.loads(LABELS.read_text(encoding="utf-8")) if LABELS.exists() else {"format": "ccj-program-phrase-labels/1", "labels": {}}


def build(templates, exclude=EXCLUDE):
    labels = load_labels()["labels"]
    progs, todo, narrow = {}, [], []
    for t in templates:
        entries = []
        for c in candidates(t, exclude):
            h = c["auto"] or labels.get(c["fp"], {}).get("handling", "")
            if h not in HANDLINGS:
                todo.append((t, c))
                continue
            if h == "narrow":
                narrow.append((t, c, labels.get(c["fp"], {}).get("note", "")))
                continue
            entries.append({"fp": c["fp"], "handling": h, "text": c["key"], "notices": c["notices"], "source": c["source"],
                            "note": labels.get(c["fp"], {}).get("note", "")})
        progs[t] = entries
    return progs, todo, narrow


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--candidates", nargs="*")
    ap.add_argument("--build", nargs="*")
    ap.add_argument("--exclude", nargs="*", default=list(EXCLUDE))
    a = ap.parse_args(argv)
    if a.candidates is not None:
        for t in a.candidates:
            cs = candidates(t, a.exclude)
            print(json.dumps({"template": t, "candidates": cs}, ensure_ascii=False))
        return 0
    templates = a.build or sorted({t for t in load_labels().get("templates", [])})
    progs, todo, narrow = build(templates, a.exclude)
    doc = {"format": "ccj-program-phrases/1", "exclude": a.exclude,
           "note": "사업별 표준 문구 사전(12-03 사용자 결정 ②). 판정자 목록 처리는 handling대로(rule·help·none = 세지 않음, widen = 넓힘). "
                   "src/program_phrases.ENABLED가 켜졌을 때만 쓴다. 만든 도구: tools/build_program_phrases.py",
           "programs": progs}
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    lines = ["# 사업별 표준 문구 — 판정 틀 보강 후보(진짜 좁힘)와 분류 안 된 후보", "",
             f"`python tools/build_program_phrases.py --build` 결과(제외: {', '.join(a.exclude)}). 좁힘 줄은 사전에 넣지 않았다 — "
             "판정 틀에 넣을지 사람이 정한다.", "", "## 판정 틀 보강 후보(좁힘)", ""]
    lines += [f"- [{t}] ({len(c['notices'])}건, {c['source']}) {c['key'][:160]}" + (f" — {note}" if note else "") for t, c, note in narrow]
    lines += ["", f"## 분류 안 된 후보 {len(todo)}건", ""] + [f"- [{t}] {c['fp']} {c['key'][:120]}" for t, c in todo]
    REVIEW.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print({t: len(e) for t, e in progs.items()}, "좁힘", len(narrow), "미분류", len(todo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
