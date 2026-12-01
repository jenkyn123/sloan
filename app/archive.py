"""自动归档：把一条笔记挂到「课程 → 课时」上。

匹配策略（按优先级，逐级降级）：
1. 用户手动指定课程 —— 最准，前端默认让它可选；
2. 按拍摄时间落在哪节课的时段内 —— 课中拍的照片，命中率最高；
3. 按星期几匹配 —— 同一天只有一门课，直接归入；
4. 都匹配不上 —— course_id 置空，前端显示「待归档」，由用户补。

这个「降级链」是产品细节，也是答辩可以讲的：不做 100% 自动，
而是让用户在 0 次点击到 1 次点击之间完成，避免自动归档错了还不敢改。
"""
from __future__ import annotations

from datetime import datetime, time as dtime

from . import config, db


def _in_slot(hhmm: str, start: str, end: str) -> bool:
    return start <= hhmm <= end


def current_period(dt: datetime | None = None) -> int:
    """根据时刻推断当前是第几节（返回起始节次，未命中返回 0）。"""
    dt = dt or datetime.now()
    hhmm = dt.strftime("%H:%M")
    for start_p, _, s, e in config.PERIOD_SLOTS:
        if _in_slot(hhmm, s, e):
            return start_p
    return 0


def guess_course(dt: datetime | None = None, course_id: int | None = None) -> tuple[int | None, str]:
    """返回 (course_id, 匹配依据说明)。"""
    if course_id:
        return course_id, "manual"

    dt = dt or datetime.now()
    weekday = dt.isoweekday()
    hhmm = dt.strftime("%H:%M")
    courses = db.query(
        "SELECT * FROM courses WHERE weekday = ? ORDER BY start_period", (weekday,)
    )
    if not courses:
        return None, "no_course_today"

    # 2) 时段匹配
    for c in courses:
        slot = next(
            (s for s in config.PERIOD_SLOTS if s[0] == c["start_period"]), None
        )
        if slot and _in_slot(hhmm, slot[2], slot[3]):
            return c["id"], "time_slot"

    # 3) 当天只有一门课
    if len(courses) == 1:
        return courses[0]["id"], "weekday_only"

    return None, "ambiguous"


def session_date(dt: datetime | None = None) -> str:
    return (dt or datetime.now()).date().isoformat()


def suggest_title(text: str, fallback: str = "课堂笔记") -> str:
    """取第一行有内容的文字当标题。"""
    for line in (text or "").splitlines():
        line = line.strip()
        if len(line) >= 3:
            return line[:30]
    return fallback
