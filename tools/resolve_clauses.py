# -*- coding: utf-8 -*-
"""resolve_clauses.py — R-③ 공고 단위 해소 운영 도구(src/clause_resolution.py, 2026-11-15 사용자 승인).

    python tools/resolve_clauses.py queue [--limit 30] [--context]  # 아직 해소 안 된 미분류 문장 — 보류 계층 수 × 최근 공고 × 필수 먼저
                                                                  # --context: 쪽 문맥·판정 틀 산정 기본값(src/judge_context.py, 지침 2판 ⓑ·ⓔ)
    python tools/resolve_clauses.py record <sha256> <쪽> <문장 id 끝 12자 또는 문장> not|new --source operator|session --judge 이름 [--reason 사유]
    python tools/resolve_clauses.py import <후보.json> --judge 이름    # 파싱 세션 판정 후보 — '초안'으로(묶음 C 통과 전 판정에 안 씀)
    python tools/resolve_clauses.py list [--status provisional]
    python tools/resolve_clauses.py revoke --judge 이름             # 판정자 단위 되돌리기(되돌린 문장은 다시 보류 — 동의로 확정된 짝 기록·완료 표시도)
    python tools/resolve_clauses.py packet <sha256> [--out 파일]     # 운영 1단계: 판정자 한 명에게 보낼 요청 묶음(다른 판정자의 답 없음)
    python tools/resolve_clauses.py answer <답.json> --judge 이름   # 그 판정자의 답 기록(문장 판정·추가 발견·완료 표시)
    python tools/resolve_clauses.py rounds                         # 판정 대기 공고(완료한 판정자가 둘 미만)

운영 DB에 쓴다(DATABASE_URL 또는 .streamlit/secrets.toml — 표는 저장소에 처음 붙을 때 만든다(store.get_store → migrate)). 판정은 공고 원문 문장만 다룬다 — 개인정보 없음.
'필수' 문장(자격 영역 안·제한 표현)은 잠정으로 들어가고, 다른 판정자가 같은 문장을 판정하면 교차 확인(같으면 확정, '새 조건'이면 취소).
"""
import argparse
import json
import sys
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

import analysis  # noqa: E402
import clause_resolution as CR  # noqa: E402
import draft  # noqa: E402
import extra_facts as XF  # noqa: E402
import judge_context as JC  # noqa: E402
import source_verify as sv  # noqa: E402
import store as S  # noqa: E402

RECENT_DAYS = 45          # 최근 공고(접수 중·예정일 가능성이 큼)를 먼저 — 공고일 기준 근사


def _drafts(s):
    version = analysis.analysis_version()
    rounds = s.judge_rounds()
    for row in s.analyzed_notices(version=version):
        snap = s.latest_analysis(row["sha256"], version)
        if snap is None:
            continue
        d = draft.from_snapshot(snap)
        yield row, CR.apply(d, row["sha256"], s.resolutions_for(row["sha256"], d.template or ""), done=s.judged_by(row["sha256"]),
                            rounds=rounds)


def _pages(s, sha, cache):
    """그 공고의 쪽별 글(운영 DB 임시 보관 PDF) — 없으면 None. 공고마다 한 번만 읽는다."""
    if sha not in cache:
        data = s.get_pdf(sha)
        try:
            cache[sha] = sv.extract_pages_bytes(data, label=sha[:8], cache=False) if data else None
        except ValueError:
            cache[sha] = None
    return cache[sha]


def cmd_queue(s, a):
    for r in CR.due(s.list_resolutions(status=CR.PROVISIONAL, limit=1000)):   # 교차 확인이 밀린 잠정 기록이 맨 앞(14일 지나면 다시 보류)
        print(f"[교차 확인 필요{' · 만료' if CR.expired(r) else ''}] #{r.id} {r.judge} {(r.created_at or '')[:10]} — {r.sha256} p.{r.page}\n"
              f"    \"{r.sentence}\"")
    recent = date.today() - timedelta(days=RECENT_DAYS)
    entries = [(row["sha256"], row.get("title") or row["sha256"][:12], d,
                bool(row.get("announcement_date") and row["announcement_date"] >= recent)) for row, d in _drafts(s)]
    drafts = {sha: d for sha, _, d, _ in entries}
    items = CR.queue(entries)
    pages, shown = {}, set()
    for q in items[:a.limit]:
        print(f"[{q.tier}] 보류 {len(q.layers)}계층{' · 최근' if q.open_now else ''} — {q.title}\n"
              f"    {q.sha256} p.{q.page} id …{q.sentence_id[-12:]}\n    \"{q.sentence}\"")
        if a.context:                    # 판정 지침 2판 ⓑ·ⓔ — 쪽 문맥과 판정 틀의 산정 기본값(표시만)
            d = drafts[q.sha256]
            if q.sha256 not in shown:
                shown.add(q.sha256)
                print("    ── 판정 틀의 산정 기본값 ──\n" + _indent(JC.render_basis(JC.basis(d.doc, d.notice))))
            print("    ── 쪽 문맥 ──\n" + _indent(JC.render_context(JC.page_context(_pages(s, q.sha256, pages), q.page, q.sentence))))
    print(f"\n미해소 문장 {len(items)}개(공고 {len({q.sha256 for q in items})}건)"
          + ("" if a.context else " — 쪽 문맥·산정 기본값은 --context"))


def _indent(text, pad="    "):
    return "\n".join(pad + line for line in text.splitlines())


def cmd_record(s, a):
    hit = None
    for row, d in _drafts(s):
        if row["sha256"] != a.sha256:
            continue
        for page, text in d.unclassified:
            if page == a.page and (CR.sentence_id(a.sha256, page, text).endswith(a.sentence) or text == a.sentence):
                hit = (d, page, text)
    if hit is None:
        sys.exit("그 공고의 미해소 문장에서 찾지 못했습니다(이미 해소됐거나 쪽·문장이 다름) — queue로 확인하세요")
    d, page, text = hit
    verdict = CR.NOT_CONDITION if a.verdict == "not" else CR.NEW_CONDITION
    r = CR.record(s, d, a.sha256, page, text, verdict, a.source, a.judge, a.reason)
    print(f"기록 #{r.id}: {r.verdict} · {r.tier} · {r.status} — p.{page} \"{text[:60]}\"")


def cmd_import(s, a):
    items = json.loads(Path(a.file).read_text(encoding="utf-8"))
    rows = CR.import_proposals(items if isinstance(items, list) else items["items"], judge=a.judge, source=a.source)
    n = sum(1 for r in rows if s.save_resolution(r))
    items = items if isinstance(items, list) else items["items"]
    print(f"초안 {n}/{len(rows)}건 저장(상태: {sorted({r.status for r in rows})}) — 판정 없는 후보 {len(items) - len(rows)}건은 건너뜀")


# ------------------------------------------------------------------ 문장 판정 운영 1단계(2026-11-30 사용자 결정 (4))
GUIDELINE = ROOT / "docs" / "r3-judge-guideline.md"
ANSWER_HELP = """답 형식(JSON): {"sha256": "...", "verdicts": [{"sentence_id": "...", "verdict": "새 조건" | "조건 아님", "reason": "지침 번호 + 이유 한 줄",
   "direction": "좁힘" | "넓힘" | "계산 바꿈", "fact": "확인 사실 id 또는 null"}],
 "findings": [{"page": 쪽, "text": "장부가 고르지 않은 줄 원문(옮겨 적기)", "rule": "지침 번호", "reason": "이유",
   "direction": "좁힘" | "넓힘" | "계산 바꿈", "fact": "확인 사실 id 또는 null"}], "done": true}
- verdicts: sentences의 문장마다 하나. 빠지거나 형식이 틀린 문장은 판정 안 한 것(보류 유지).
- findings: 공고 전체(full_text)를 훑어 sentences에 없는 줄 가운데 지침상 '새 조건'인 줄. 없으면 [].
- direction('새 조건'만): 좁힘 = 판정 틀이 통과시킬 사람을 막음 / 넓힘 = 판정 틀이 떨어뜨릴 사람을 들임 / 계산 바꿈 = 값을 세는 방법이
  바뀜(어느 쪽이든). 모르거나 빠지면 좁힘으로 본다. 두 판정자가 모두 '넓힘'이면 그 문장은 '지원 가능'을 막지 않는다.
- fact('새 조건'만): 이 문장이 판정 전 추가 확인 질문(facts 목록) 하나로 대신되면 그 id. 두 판정자가 같은 id를 적으면 그 질문이 문장을
  대신한다(보류하지 않음). 질문과 딱 맞지 않으면 null.
- done: 대기열 문장 판정과 전체 훑기를 모두 끝냈으면 true."""


def _one(s, sha):
    version = analysis.analysis_version()
    snap = s.latest_analysis(sha, version)
    if snap is None:
        sys.exit(f"현재 엔진 판({version})의 분석이 없습니다: {sha}")
    d = draft.from_snapshot(snap)
    title = next((r.get("title") for r in s.analyzed_notices(version=version) if r["sha256"] == sha), "") or sha[:12]
    return d, title


def packet(s, sha):
    """판정자 한 명에게 보낼 판정 요청 묶음 — 다른 판정자의 판정·이유는 넣지 않는다(독립). 사람·정식 등록·문장 사전으로 이미 해소된 문장만 뺀다.
    판정 완료한 판정자가 둘 이상인 공고는 그들 중 하나라도 판정 기록이 없는 문장만(빈틈 4 보충 판정 — CR.unjudged, 대기 계산과 같은 함수)."""
    d, title = _one(s, sha)
    every = s.resolutions_for(sha, d.template or "")
    rows = [r for r in every if r.source != "session"]
    d2 = CR.apply(d, sha, rows)
    done = s.judged_by(sha)
    if len(done) >= CR.DUAL_JUDGES:
        d2 = replace(d2, unclassified=CR.unjudged(d, sha, every, done))
    data = s.get_pdf(sha)
    pages = sv.extract_pages_bytes(data, label=sha[:8], cache=False) if data else None
    raw = sv.raw_pages_bytes(data) if data else None
    items = CR.queue([(sha, title, d2, False)])
    return {
        "format": "r3-judge-packet/1", "sha256": sha, "title": title, "template": d.template,
        "guideline": GUIDELINE.read_text(encoding="utf-8"), "answer_format": ANSWER_HELP,
        "facts": [{"id": f.id, "question": f.question, "help": f.help} for f in XF.FACTS],
        "basis": JC.basis(d.doc, d.notice),
        "sentences": [{"sentence_id": q.sentence_id, "page": q.page, "sentence": q.sentence, "tier": q.tier, "layers": list(q.layers),
                       "context": JC.page_context(pages, q.page, q.sentence).__dict__} for q in items],
        # 공고 전체 훑기는 원문 추출 글(띄어쓰기·줄바꿈 유지 — 피드백 세션 12-01, 묶음 I와 같은 조건). 줄 맞추기는 기록할 때 정규화 글로.
        "full_text": [{"page": i + 1, "text": t} for i, t in enumerate(raw or [])],
        "note": "" if data else "보관된 PDF가 없습니다 — 공고 원문으로 판정하세요(전체 훑기 불가)",
    }


def cmd_packet(s, a):
    out = Path(a.out or f"r3_packet_{a.sha256[:12]}.json")
    p = packet(s, a.sha256)
    out.write_text(json.dumps(p, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"{out} — 문장 {len(p['sentences'])}개, 전체 {len(p['full_text'])}쪽")


def _direction_fact(item):
    """답의 direction·fact → (방향 코드, 확인 사실 id). 방향이 없으면 빈칸(좁힘으로 침), 형식이 틀리면 ValueError(그 항목 거부)."""
    raw = (item.get("direction") or "").strip()
    direction = CR.DIRECTION_WORDS.get(raw) if raw else ""
    if direction is None:
        raise ValueError(f"방향 값 형식: {raw!r}(좁힘·넓힘·계산 바꿈)")
    fact = item.get("fact") or ""
    if fact and fact not in XF.BY_ID:
        raise ValueError(f"모르는 확인 사실: {fact!r}")
    return direction, fact


def answer(s, ans, judge):
    """판정자 한 명의 답을 기록 — 문장 판정(세션), 추가 발견(원문에 붙여 줄 맞춤), 완료 표시. → 요약(이 판정자 것만)."""
    sha = ans["sha256"]
    d, _ = _one(s, sha)
    pending = {CR.sentence_id(sha, p, t): (p, t) for p, t in d.unclassified}
    words = {"새 조건": CR.NEW_CONDITION, "조건 아님": CR.NOT_CONDITION, CR.NEW_CONDITION: CR.NEW_CONDITION, CR.NOT_CONDITION: CR.NOT_CONDITION}
    got = {"verdicts": 0, "findings": 0, "rejected": [], "missing": 0, "done": False}
    seen = set()
    for v in ans.get("verdicts") or []:
        sid, verdict = (v or {}).get("sentence_id"), words.get((v or {}).get("verdict"))
        if sid not in pending or verdict is None:
            got["rejected"].append({"item": v, "why": "모르는 문장 id" if sid not in pending else "판정 값 형식"})
            continue
        try:
            direction, fact = _direction_fact(v)
        except ValueError as e:
            got["rejected"].append({"item": v, "why": str(e)})
            continue
        page, text = pending[sid]
        CR.record(s, d, sha, page, text, verdict, "session", judge, (v.get("reason") or "")[:500], direction, fact)
        seen.add(sid)
        got["verdicts"] += 1
    got["missing"] = len(set(pending) - seen)
    findings = ans.get("findings") or []
    if findings:
        data = s.get_pdf(sha)
        pages = sv.extract_pages_bytes(data, label=sha[:8], cache=False) if data else None
        for f in findings:
            try:
                reason = " ".join(x for x in ((f.get("rule") or ""), (f.get("reason") or "")) if x)[:500]
                direction, fact = _direction_fact(f)
                CR.record_finding(s, d, sha, pages or [], int(f["page"]), f["text"], judge, reason, direction, fact)
                got["findings"] += 1
            except (ValueError, KeyError, TypeError) as e:
                got["rejected"].append({"item": f, "why": str(e)})
    if ans.get("done") is True:
        got["done"] = s.mark_judged(sha, judge)
    return got


def cmd_answer(s, a):
    got = answer(s, json.loads(Path(a.file).read_text(encoding="utf-8")), a.judge)
    print(f"판정 {got['verdicts']}개 기록 · 빠진 문장 {got['missing']}개(보류 유지) · 추가 발견 {got['findings']}개 · "
          f"완료 표시 {'남김' if got['done'] else '없음'}")
    for r in got["rejected"]:
        print(f"  거부: {r['why']} — {json.dumps(r['item'], ensure_ascii=False)[:160]}")


def cmd_rounds(s, a):
    """판정 대기 공고 — 미분류 문장이 있는데 판정 완료한 판정자가 둘 미만이거나, 둘 다 완료했지만 판정 기록이 빠진 문장이 있음(빈틈 4 보충)."""
    rows = CR.pending_rounds(s)
    for row, n, done in rows:
        print(f"{row['sha256'][:12]} 미분류 {n}개 · 완료 {', '.join(sorted(done)) or '없음'} — {row.get('title') or ''}")
    print(f"판정 대기 공고 {len(rows)}건")


def cmd_list(s, a):
    for r in s.list_resolutions(status=a.status, limit=a.limit):
        print(f"#{r.id} {r.status:11} {r.verdict:13} {r.tier:9} {r.source}/{r.judge} {r.sha256[:12]} p.{r.page} \"{r.sentence[:50]}\"")


def cmd_revoke(s, a):
    n = CR.revoke_judge(s, a.judge)
    print(f"{n['revoked']}건 취소 · 짝 기록 {n['demoted']}건 처음 상태로 · 완료 표시 {n['rounds']}건 지움 — {a.judge}")


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("queue")
    q.add_argument("--limit", type=int, default=30)
    q.add_argument("--context", action="store_true", help="문장마다 쪽 문맥(절 제목·쪽 전체·앞 쪽 끝)과 판정 틀의 산정 기본값(지침 2판 ⓑ·ⓔ)")
    r = sub.add_parser("record")
    r.add_argument("sha256")
    r.add_argument("page", type=int)
    r.add_argument("sentence")
    r.add_argument("verdict", choices=("not", "new"))
    r.add_argument("--judge", required=True)
    r.add_argument("--reason", default="")
    r.add_argument("--source", required=True, choices=CR.SOURCES,
                   help="operator = 사람(사용자), session = Claude 세션(묶음 E 통과 전에는 필수 문장에 다른 판정자의 같은 판단이 있어야 반영)")
    i = sub.add_parser("import")
    i.add_argument("file")
    i.add_argument("--judge", required=True)
    i.add_argument("--source", default="sentence_check", choices=CR.SOURCES)
    ls = sub.add_parser("list")
    ls.add_argument("--status")
    ls.add_argument("--limit", type=int, default=100)
    pk = sub.add_parser("packet")
    pk.add_argument("sha256")
    pk.add_argument("--out")
    an = sub.add_parser("answer")
    an.add_argument("file")
    an.add_argument("--judge", required=True)
    sub.add_parser("rounds")
    rv = sub.add_parser("revoke")
    rv.add_argument("--judge", required=True)
    a = p.parse_args(argv)
    s = S.get_store()
    if type(s) is S.NullStore or not s.available:
        sys.exit("공유 저장소에 연결되지 않았습니다(DATABASE_URL)")
    {"queue": cmd_queue, "record": cmd_record, "import": cmd_import, "list": cmd_list, "revoke": cmd_revoke,
     "packet": cmd_packet, "answer": cmd_answer, "rounds": cmd_rounds}[a.cmd](s, a)


if __name__ == "__main__":
    main()
