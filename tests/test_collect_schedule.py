# -*- coding: utf-8 -*-
"""test_collect_schedule.py — 공고 수집 예약(2026-12-05 사용자 결정): Vercel Cron 주 실행 + GitHub 예비 예약 + 판이 바뀌는 병합 때 즉시 실행.

- 판(analysis.analysis_version)을 정하는 파일이 늘었는데 워크플로 push paths에 빠지면, 그 병합 뒤 재분석이 예약을 기다리게 된다 → 여기서 잡는다.
- Vercel Cron 시각과 GitHub 예비 시각이 승인한 KST 9·12·15·18·21시를 가리키는지, 예약 경로가 암호를 확인하고 수집 워크플로만 부르는지.
"""
import json
import re
from pathlib import Path

import analysis

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "collect-live-notices.yml"
VERCEL = ROOT / "web" / "vercel.json"
ROUTE = ROOT / "web" / "src" / "app" / "api" / "cron" / "collect" / "route.ts"
KST_HOURS = {9, 12, 15, 18, 21}


def _on():
    """워크플로 on: 부분을 글자로 읽는다(CI 시험 환경에 PyYAML이 없어 — 이 파일의 형식만 다룸)."""
    text = WORKFLOW.read_text(encoding="utf-8")
    block = text[text.index("\non:\n") + 1:text.index("\npermissions:")]
    out, key, sub = {}, None, None
    for line in block.splitlines()[1:]:
        body = line.split("#", 1)[0].rstrip()
        if not body.strip():
            continue
        indent = len(body) - len(body.lstrip())
        item = body.strip()
        if indent == 2:
            key, _, rest = item.partition(":")
            out[key] = {} if rest.strip() in ("", "{}") else rest.strip()
            sub = None
        elif indent == 4 and item.startswith("- cron:"):
            out[key] = out[key] or []
            out[key].append({"cron": item.split(":", 1)[1].strip().strip('"')})
        elif indent == 4:
            sub, _, rest = item.partition(":")
            rest = rest.strip()
            out[key][sub] = [x.strip() for x in rest.strip("[]").split(",")] if rest.startswith("[") else []
        elif indent == 6 and item.startswith("- "):
            out[key][sub].append(item[2:].strip())
    return out


def test_push_paths_cover_every_file_that_changes_the_analysis_version():
    push = _on()["push"]
    assert push["branches"] == ["master"]
    paths = set(push["paths"])
    missing = [f for f in analysis.CODE if f not in paths]
    assert not missing, f"판을 바꾸는 파일이 push paths에 없음: {missing}"
    assert "rules/notices/**" in paths                # 등록 공고(정답 시트 목록)도 판에 들어간다
    assert all(p in analysis.CODE or p == "rules/notices/**" for p in paths), "판과 무관한 파일로 수집이 돌지 않게"


def _hours_utc(expr: str):
    minute, hour, *rest = expr.split()
    assert rest == ["*", "*", "*"], expr
    return minute, {int(h) for h in hour.split(",")}


def test_github_backup_schedule_is_the_approved_kst_hours():
    (entry,) = _on()["schedule"]
    minute, hours = _hours_utc(entry["cron"])
    assert minute == "30"
    assert {(h + 9) % 24 for h in hours} == KST_HOURS
    assert "workflow_dispatch" in _on()                 # Vercel Cron이 이것으로 시작한다


def test_vercel_cron_calls_the_collect_route_at_the_approved_kst_hours():
    crons = json.loads(VERCEL.read_text(encoding="utf-8"))["crons"]
    assert {c["path"] for c in crons} == {"/api/cron/collect"}
    hours = set()
    for c in crons:
        minute, h = _hours_utc(c["schedule"])
        assert minute == "0" and len(h) == 1           # 무료 요금제: 작업마다 하루 한 번
        hours |= h
    assert len(crons) == 5 and {(h + 9) % 24 for h in hours} == KST_HOURS


def test_cron_route_checks_the_secret_and_only_dispatches_the_collect_workflow():
    src = ROUTE.read_text(encoding="utf-8")
    assert "process.env.CRON_SECRET" in src and "timingSafeEqual" in src
    assert re.search(r'const WORKFLOW = "collect-live-notices\.yml";', src)
    assert src.count("/dispatches") == 1 and "api-judge" not in src
    assert 'body: JSON.stringify({ ref: REF })' in src                # 입력 없이 — 다른 값을 넘길 수 없다
    assert "NEXT_PUBLIC_" not in src                                  # 토큰·암호는 서버 환경변수만
