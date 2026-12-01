"""中文时间表达式解析。

这是「规则可解释、无需云端大模型」的核心模块（对应 PPT 技术选型）。
支持：
    11月28日 / 2026年12月5日 / 12-05 / 12/5
    本周五 / 这周五 / 下周三 / 下下周一 / 周五 / 星期五
    第12周周五
    今天 / 明天 / 后天
    3天后 / 两周后 / 一个月后
    月底 / 下月初

返回 (日期, 原文片段, 置信度)，置信度用于前端提示「请人工确认」。
"""
from __future__ import annotations

import re
from datetime import date, timedelta

CN_WEEKDAY = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7,
}
CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6,
          "七": 7, "八": 8, "九": 9, "十": 10, "两": 2}

# 时间表达通常出现在这些词附近，用于定位句子片段
TIME_HINTS = ("前", "之前", "截止", "提交", "交", "周", "星期", "月", "日", "号", "点")


def _monday_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _cn_int(text: str) -> int | None:
    """把「十二」「二十」这类小写中文数字转成 int。"""
    if text.isdigit():
        return int(text)
    if text in CN_NUM:
        return CN_NUM[text]
    if text == "十":
        return 10
    if "十" in text:
        parts = text.split("十")
        tens = CN_NUM.get(parts[0], 1) if parts[0] else 1
        ones = CN_NUM.get(parts[1], 0) if len(parts) > 1 and parts[1] else 0
        return tens * 10 + ones
    return None


def parse_deadline(
    text: str, today: date | None = None, semester_start: date | None = None
) -> tuple[date | None, str, str]:
    """从一段文本里抽取截止日期。

    返回 (date|None, 命中的原文, 置信度 high/medium/low)
    """
    if not text:
        return None, "", "low"
    today = today or date.today()
    semester_start = semester_start or date(2026, 9, 7)
    t = text.replace(" ", "")

    # 1) 第 N 周（周X）
    m = re.search(r"第([0-9一二三四五六七八九十两]{1,3})周(?:周|星期|礼拜)?([一二三四五六日天])?", t)
    if m:
        week = _cn_int(m.group(1))
        wd = CN_WEEKDAY.get(m.group(2) or "", 1)
        if week:
            d = _monday_of(semester_start) + timedelta(days=(week - 1) * 7 + (wd - 1))
            return d, m.group(0), "medium"

    # 2) 年-月-日（完整）
    m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})[日号]?", t)
    if m:
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            return d, m.group(0), "high"
        except ValueError:
            pass

    # 3) 月日
    m = re.search(r"(\d{1,2})月(\d{1,2})[日号]", t)
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        year = today.year
        try:
            d = date(year, month, day)
            # 已经过去超过半年 → 视为明年
            if (today - d).days > 180:
                d = date(year + 1, month, day)
            return d, m.group(0), "high"
        except ValueError:
            pass

    # 4) 12-05 / 12/5
    m = re.search(r"(?<!\d)(\d{1,2})[/\-](\d{1,2})(?!\d)", t)
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12 and 1 <= day <= 31:
            try:
                d = date(today.year, month, day)
                if (today - d).days > 180:
                    d = date(today.year + 1, month, day)
                return d, m.group(0), "high"
            except ValueError:
                pass

    # 5) 相对日：今天/明天/后天
    for word, delta in (("大后天", 3), ("后天", 2), ("明天", 1), ("今天", 0), ("今日", 0)):
        if word in t:
            return today + timedelta(days=delta), word, "high"

    # 6) N 天后 / N 周后 / 一个月后
    m = re.search(r"([0-9一二三四五六七八九十两]{1,3})(天|周|个?月)后", t)
    if m:
        n = _cn_int(m.group(1))
        unit = m.group(2)
        if n:
            if unit == "天":
                return today + timedelta(days=n), m.group(0), "medium"
            if unit == "周":
                return today + timedelta(weeks=n), m.group(0), "medium"
            return today + timedelta(days=30 * n), m.group(0), "low"

    # 7) 本周/下周/下下周 + 星期X
    m = re.search(r"(本|这|下下|下)?(?:周|星期|礼拜)([一二三四五六日天])", t)
    if m:
        prefix = m.group(1) or ""
        wd = CN_WEEKDAY[m.group(2)]
        base = _monday_of(today)
        if prefix in ("本", "这"):
            base = base
        elif prefix == "下":
            base = base + timedelta(weeks=1)
        elif prefix == "下下":
            base = base + timedelta(weeks=2)
        else:
            # 没说本周下周：取「下一个该星期几」，避免把已过的日子算成截止
            base = base if wd >= today.isoweekday() else base + timedelta(weeks=1)
        return base + timedelta(days=wd - 1), m.group(0), "medium"

    # 8) 月底 / 下月初
    if "月底" in t:
        next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
        return next_month - timedelta(days=1), "月底", "low"
    if "下月初" in t:
        return (today.replace(day=28) + timedelta(days=4)).replace(day=1), "下月初", "low"

    return None, "", "low"


def split_sentences(text: str) -> list[str]:
    """按行 + 中文句读切分，保留较短的条目行。"""
    out: list[str] = []
    for line in re.split(r"[\r\n]+", text):
        line = line.strip(" ·•-—\t")
        if not line:
            continue
        for seg in re.split(r"[。；;！!？?]", line):
            seg = seg.strip(" ，,")
            if len(seg) >= 4:
                out.append(seg)
    return out
