"""首次启动时灌入演示数据。

目的：让评委/同学打开页面就能看到「有内容」的产品，而不是空列表。
真实使用时删掉 data/app.db 重启即可从零开始。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from . import db


def seed_if_empty() -> None:
    if not db.is_empty():
        return

    now = datetime.now()
    ts = now.isoformat(timespec="seconds")
    today = date.today()

    courses = [
        ("模拟电子技术", "张伟", 2, 3, 4, "嘉定校区 A302", "#3b82f6"),
        ("数字逻辑", "李敏", 3, 1, 2, "嘉定校区 A205", "#8b5cf6"),
        ("高等数学", "王强", 4, 1, 2, "四平路 B101", "#10b981"),
        ("大学物理", "陈静", 5, 5, 6, "四平路 B203", "#f59e0b"),
    ]
    ids = {}
    for name, teacher, wd, sp, ep, loc, color in courses:
        cid = db.execute(
            "INSERT INTO courses(name, teacher, weekday, start_period, end_period, "
            "location, color, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (name, teacher, wd, sp, ep, loc, color, ts),
        )
        ids[name] = cid

    notes = [
        (
            ids["模拟电子技术"],
            "第五章 场效应管放大电路",
            "第五章 场效应管放大电路\n"
            "一、MOS管导通条件\n"
            "定义：栅源电压 Vgs 大于开启电压 Vth 时，沟道形成，漏源之间导通\n"
            "公式：Id = Kn(Vgs - Vth)^2\n"
            "二、作业\n"
            "第12周周五前提交实验报告，不少于2000字\n"
            "三、随堂测验\n"
            "下周三随堂小测，范围第五章全部内容",
            "knowledge",
            "homework",
        ),
        (
            ids["数字逻辑"],
            "组合逻辑电路分析步骤",
            "组合逻辑电路分析步骤\n"
            "1. 由逻辑图写出各输出端的逻辑表达式\n"
            "2. 用代数法或卡诺图化简逻辑表达式\n"
            "3. 列出真值表并说明电路功能\n"
            "作业：习题5-3、5-7，11月28日前提交\n"
            "期末考试范围：第1章至第6章，闭卷",
            "knowledge",
            "homework",
        ),
        (
            ids["高等数学"],
            "第七讲 定积分的应用",
            "第七讲 定积分的应用\n"
            "定理：若 f(x) 在闭区间[a,b]上连续，则变上限积分函数可导\n"
            "重点：换元法与分部积分法的适用条件\n"
            "作业：课后练习7.2，本周五前上交",
            "knowledge",
            "homework",
        ),
    ]
    note_ids = []
    for cid, title, text, cat, _ in notes:
        nid = db.execute(
            "INSERT INTO notes(course_id, title, raw_text, category, image_path, "
            "session_date, period, created_at) VALUES(?,?,?,?,'',?,?,?)",
            (cid, title, text, cat, (today - timedelta(days=1)).isoformat(), 3, ts),
        )
        note_ids.append(nid)

    # 待办：故意包含「已逾期 / 今天到期 / 临期 / 远期」四档，便于展示提醒逻辑
    todos = [
        (note_ids[1], ids["数字逻辑"], "习题5-3、5-7 提交", "homework",
         (today - timedelta(days=3)).isoformat(), "11月28日前"),
        (note_ids[0], ids["模拟电子技术"], "提交实验报告（不少于2000字）", "homework",
         today.isoformat(), "第12周周五前"),
        (note_ids[0], ids["模拟电子技术"], "随堂小测：第五章", "quiz",
         (today + timedelta(days=1)).isoformat(), "下周三"),
        (note_ids[2], ids["高等数学"], "课后练习7.2 上交", "homework",
         (today + timedelta(days=2)).isoformat(), "本周五前"),
        (note_ids[1], ids["数字逻辑"], "期末考试（闭卷，第1-6章）", "exam",
         (today + timedelta(days=42)).isoformat(), "期末考试"),
    ]
    for nid, cid, title, kind, due, raw in todos:
        db.execute(
            "INSERT INTO todos(note_id, course_id, title, kind, due_date, due_raw, "
            "done, remind_days, created_at) VALUES(?,?,?,?,?,?,0,2,?)",
            (nid, cid, title, kind, due, raw, ts),
        )

    cards = [
        (note_ids[0], ids["模拟电子技术"],
         "MOS 管导通的条件是什么？",
         "栅源电压 Vgs 大于开启电压 Vth，沟道形成，漏源之间导通；"
         "具体数值随器件类型而定。"),
        (note_ids[2], ids["高等数学"],
         "变上限积分函数可导的条件？",
         "f(x) 在闭区间 [a,b] 上连续，则变上限积分函数可导。"),
        (note_ids[1], ids["数字逻辑"],
         "组合逻辑电路分析的三个步骤？",
         "1. 写逻辑表达式；2. 化简（代数法/卡诺图）；3. 列真值表并说明功能。"),
    ]
    for nid, cid, front, back in cards:
        db.execute(
            "INSERT INTO cards(note_id, course_id, front, back, box, next_review, "
            "reviews, created_at) VALUES(?,?,?,?,1,?,0,?)",
            (nid, cid, front, back, today.isoformat(), ts),
        )

    db.set_setting("seeded_at", ts)
