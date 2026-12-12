# -*- coding: utf-8 -*-
"""live_summary.py — 첫 화면 '지금 모집 중' 요약(GET /live/summary, 베타 UX v5 B3, 2026-12-12).

    summarize(live_rows, at, live_ok, sha_of) → {at, count, live_ok, cards:[{org, region, type, title, badge, urgent, deadline,
                                                                             url, sha, notice_id}]}

- 받는 조건이 없다(개인정보 없음). 판정하지 않는다 — 공고 수와 카드 4장만.
- count는 흥신소(/find, find.find_open)가 보는 목록과 같은 기준: 수집 공고 중 접수 중·예정(마감 전)인 것을 같은 공고끼리 묶고,
  수집 목록에 없는 접수 중·예정 등록 공고를 더한 수.
- cards: 마감이 가까운 순서, 같은 사업이 몰리지 않게 먼저 사업마다 하나씩, 모자라면 남은 것을 마감 순서로. 접수 일정을 못 읽은
  공고는 맨 뒤.
- sha: 올려서(또는 수집 작업이) 분석한 공고로 이어지고 지금 판정할 수 있으면 그 지문, 아니면 None. notice_id: 등록 공고면 그 ID.
  화면은 둘 중 하나가 있으면 재판소에서 판정하고, 둘 다 없으면 공식 공고(url)로 보낸다.
"""
from datetime import date, datetime
from typing import Callable, Dict, List, Optional

import find as F
import live_notices as LN
from notices_data import ALL_NOTICES

CARDS = 4
URGENT_DAYS = 3                      # 마감 3일 이내만 'D-n'으로 강조
NO_JUDGE_ROUTES = (LN.FIRST_COME_ROUTE, LN.RELAXED_ROUTE)   # 흥신소도 판정하지 않는 공고(선착순·입주자격 완화) — sha를 주지 않는다


def open_rows(live_rows: List[Dict], at: datetime, live_ok: bool = True) -> List[Dict]:
    """흥신소 목록과 같은 행(find.find_open의 앞부분과 같은 계산)."""
    today = at.date()
    rows = LN.merge_duplicates([r for r in live_rows if F._is_open(r, today)]) if live_ok else []
    linked = {r.get("registered_id") for r in rows if r.get("registered_id")}
    return rows + F.registered_open_rows(at, linked)


def _md(d: str) -> str:
    x = date.fromisoformat(d)
    return f"{x.month}.{x.day}"


def badge(schedule: Dict) -> Dict:
    """{badge, urgent} — 접수 중이고 마감 3일 이내면 '마감 D-2'(당일은 '오늘 마감') 강조, 그 밖은 날짜만."""
    code, days = schedule["code"], schedule.get("days")
    if code == "open" and days is not None and days <= URGENT_DAYS:
        return {"badge": "오늘 마감" if days == 0 else f"마감 D-{days}", "urgent": True}
    if code == "open" and schedule.get("end"):
        return {"badge": f"{_md(schedule['end'])} 마감", "urgent": False}
    if code == "upcoming" and schedule.get("start"):
        return {"badge": f"{_md(schedule['start'])} 접수", "urgent": False}
    return {"badge": "일정은 공고문 확인", "urgent": False}


def _order(row: Dict, today: date):
    s = F.schedule_of(row, today)
    return (s["code"] == "unknown", s.get("end") or "9999-12-31", s.get("start") or "", row.get("title") or "")


def _program(row: Dict) -> str:
    """사업 묶음 — 사업 이름 키('행복주택'·'행복주택(신혼희망타운)'은 같은 '행복'), 모르면 판정 틀·유형·제목."""
    return (LN._program_key(row.get("program")) or LN._program_key(row.get("kind")) or row.get("template")
            or row.get("kind") or row.get("title") or "")


def pick(rows: List[Dict], today: date, n: int = CARDS) -> List[Dict]:
    """마감 순서로, 사업마다 하나씩 먼저 — 모자라면 남은 것을 마감 순서로 채운다."""
    ordered = sorted(rows, key=lambda r: _order(r, today))
    first, rest, seen = [], [], set()
    for r in ordered:
        key = _program(r)
        (rest if key in seen else first).append(r)
        seen.add(key)
    chosen = (first + rest)[:n]
    return sorted(chosen, key=lambda r: _order(r, today))


def summarize(live_rows: List[Dict], at: datetime, live_ok: bool = True,
              sha_of: Optional[Callable[[Dict], Optional[str]]] = None) -> Dict:
    today = at.date()
    rows = open_rows(live_rows, at, live_ok)
    cards = []
    for r in pick(rows, today):
        s = F.schedule_of(r, today)
        rid = r.get("registered_id") if r.get("registered_id") in ALL_NOTICES else None
        cards.append({"org": r.get("issuer"), "region": r.get("region") or None,
                      "type": r.get("program") or r.get("kind") or None, "title": LN.clean_title(r.get("title") or ""),
                      **badge(s), "deadline": s.get("end"), "url": r.get("url") or None,
                      "notice_id": rid if rid else None,
                      "sha": None if rid or not r.get("template") or sha_of is None or r.get("route") in NO_JUDGE_ROUTES
                      else sha_of(r)})
    return {"at": at.isoformat(), "count": len(rows), "live_ok": live_ok, "cards": cards}
