"""课拍智记 —— 后端主程序（FastAPI + SQLite，全本地）。

启动：
    python run.py
或：
    uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import os
import shutil
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta

from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import archive, config, db
from .nlp import classifier, timeparse
from .ocr import get_engine
from .seed import seed_if_empty

@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    seed_if_empty()
    yield


app = FastAPI(title="课拍智记 API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------- 基础

@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "ocr_engine": config.OCR_ENGINE,
        "db": config.DB_PATH,
        "today": date.today().isoformat(),
    }


@app.get("/api/overview")
def overview() -> dict:
    """首页概览：今天的课、临期待办、总体统计。"""
    today = date.today()
    weekday = today.isoweekday()
    courses_today = db.query(
        "SELECT * FROM courses WHERE weekday = ? ORDER BY start_period", (weekday,)
    )
    todos = db.query(
        "SELECT t.*, c.name AS course_name FROM todos t "
        "LEFT JOIN courses c ON c.id = t.course_id "
        "WHERE t.done = 0 ORDER BY (t.due_date IS NULL), t.due_date"
    )
    overdue = [t for t in todos if t["due_date"] and t["due_date"] < today.isoformat()]
    due_today = [t for t in todos if t["due_date"] == today.isoformat()]
    soon = [
        t for t in todos
        if t["due_date"] and today.isoformat() < t["due_date"]
        <= (today + timedelta(days=3)).isoformat()
    ]
    stats = {
        "notes": (db.query_one("SELECT COUNT(*) c FROM notes") or {"c": 0})["c"],
        "todos_open": len(todos),
        "cards_due": (
            db.query_one(
                "SELECT COUNT(*) c FROM cards WHERE next_review IS NULL OR next_review <= ?",
                (today.isoformat(),),
            ) or {"c": 0}
        )["c"],
    }
    return {
        "today": today.isoformat(),
        "weekday": weekday,
        "courses_today": courses_today,
        "overdue": overdue,
        "due_today": due_today,
        "due_soon": soon,
        "stats": stats,
    }


# ---------------------------------------------------------------- 课程 / 课表

class CourseIn(BaseModel):
    name: str
    teacher: str = ""
    weekday: int = 1
    start_period: int = 1
    end_period: int = 2
    location: str = ""
    color: str = "#3b82f6"


@app.get("/api/courses")
def list_courses() -> list[dict]:
    return db.query("SELECT * FROM courses ORDER BY weekday, start_period")


@app.post("/api/courses")
def create_course(payload: CourseIn) -> dict:
    cid = db.execute(
        "INSERT INTO courses(name, teacher, weekday, start_period, end_period, "
        "location, color, created_at) VALUES(?,?,?,?,?,?,?,?)",
        (payload.name, payload.teacher, payload.weekday, payload.start_period,
         payload.end_period, payload.location, payload.color,
         datetime.now().isoformat(timespec="seconds")),
    )
    return db.query_one("SELECT * FROM courses WHERE id = ?", (cid,)) or {}


@app.delete("/api/courses/{course_id}")
def delete_course(course_id: int) -> dict:
    db.execute("DELETE FROM courses WHERE id = ?", (course_id,))
    return {"ok": True}


@app.post("/api/courses/import")
async def import_timetable(file: UploadFile = File(...)) -> dict:
    """导入课表：CSV（课程名,教师,星期,起始节,结束节,地点）。"""
    raw = await file.read()
    text = raw.decode("utf-8-sig", errors="ignore")
    created, skipped = 0, 0
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.replace("，", ",").split(",")]
        if len(parts) < 4:
            skipped += 1
            continue
        if not parts[0] or parts[0] in ("课程", "课程名"):
            continue  # 表头
        try:
            name = parts[0]
            teacher = parts[1] if len(parts) > 1 else ""
            weekday = int(parts[2])
            sp = int(parts[3])
            ep = int(parts[4]) if len(parts) > 4 and parts[4] else sp
            loc = parts[5] if len(parts) > 5 else ""
        except ValueError:
            skipped += 1
            continue
        if not (1 <= weekday <= 7):
            skipped += 1
            continue
        db.execute(
            "INSERT INTO courses(name, teacher, weekday, start_period, end_period, "
            "location, color, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (name, teacher, weekday, sp, ep, loc, "#3b82f6",
             datetime.now().isoformat(timespec="seconds")),
        )
        created += 1
    return {"created": created, "skipped": skipped}


@app.get("/api/schedule")
def schedule(week_offset: int = 0) -> dict:
    """周视图：返回 7 天的课程与当天到期的待办。"""
    today = date.today()
    monday = today - timedelta(days=today.weekday()) + timedelta(weeks=week_offset)
    days = []
    for i in range(7):
        d = monday + timedelta(days=i)
        wd = i + 1
        days.append({
            "date": d.isoformat(),
            "weekday": wd,
            "is_today": d == today,
            "courses": db.query(
                "SELECT * FROM courses WHERE weekday = ? ORDER BY start_period", (wd,)
            ),
            "todos": db.query(
                "SELECT t.*, c.name AS course_name FROM todos t "
                "LEFT JOIN courses c ON c.id = t.course_id "
                "WHERE t.done = 0 AND t.due_date = ? ORDER BY t.kind", (d.isoformat(),)
            ),
        })
    week_no = ((monday - (config.SEMESTER_START - timedelta(
        days=config.SEMESTER_START.weekday()))).days // 7) + 1
    return {"monday": monday.isoformat(), "week_no": week_no, "days": days}


# ---------------------------------------------------------------- 笔记 / 拍照识别

@app.post("/api/notes/upload")
async def upload_note(
    file: UploadFile = File(...),
    course_id: int | None = None,
) -> dict:
    """核心链路：照片 → OCR → 分类 → 归档 → 抽取候选待办 → 生成卡片建议。"""
    ext = os.path.splitext(file.filename or "")[1].lower() or ".jpg"
    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic"):
        raise HTTPException(400, "只支持图片文件（jpg/png/webp/bmp）")

    db.ensure_dirs()
    fname = f"{uuid.uuid4().hex}{ext}"
    fpath = os.path.join(config.UPLOAD_DIR, fname)
    size = 0
    with open(fpath, "wb") as out:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > config.MAX_UPLOAD_MB * 1024 * 1024:
                out.close()
                os.remove(fpath)
                raise HTTPException(413, f"图片超过 {config.MAX_UPLOAD_MB}MB")
            out.write(chunk)

    # 1) 识别
    ocr = get_engine()
    result = ocr.recognize(fpath)
    text = result.text.strip()

    # 2) 归档
    now = datetime.now()
    matched_id, reason = archive.guess_course(now, course_id)
    course = (
        db.query_one("SELECT * FROM courses WHERE id = ?", (matched_id,))
        if matched_id else None
    )

    # 3) 分类（整篇按四类统计）
    blocks = classifier.structure_notes(text)
    counts: dict[str, int] = {"knowledge": 0, "homework": 0, "quiz": 0, "exam": 0}
    for b in blocks:
        counts[b["category"]] = counts.get(b["category"], 0) + 1
    main_cat = max(counts, key=counts.get) if any(counts.values()) else "knowledge"

    # 4) 入库笔记
    note_id = db.execute(
        "INSERT INTO notes(course_id, title, raw_text, category, image_path, "
        "session_date, period, created_at) VALUES(?,?,?,?,?,?,?,?)",
        (matched_id, archive.suggest_title(text), text, main_cat, fname,
         archive.session_date(now), archive.current_period(now),
         now.isoformat(timespec="seconds")),
    )

    # 5) 候选待办（不入库，等用户确认）
    candidates = classifier.extract(
        text, today=now.date(), semester_start=config.SEMESTER_START
    )
    for c in candidates:
        c["course_id"] = matched_id
        c["course_name"] = course["name"] if course else ""

    # 6) 卡片建议
    card_suggestions = classifier.make_cards(text)

    return {
        "note": db.query_one("SELECT * FROM notes WHERE id = ?", (note_id,)),
        "course": course,
        "match_reason": reason,
        "ocr": result.to_dict(),
        "blocks": blocks,
        "category_counts": counts,
        "candidates": candidates,
        "card_suggestions": card_suggestions,
        "image_url": f"/api/uploads/{fname}",
    }


@app.get("/api/uploads/{fname}")
def get_upload(fname: str) -> FileResponse:
    path = os.path.join(config.UPLOAD_DIR, os.path.basename(fname))
    if not os.path.exists(path):
        raise HTTPException(404, "图片不存在")
    return FileResponse(path)


@app.get("/api/notes")
def list_notes(course_id: int | None = None, limit: int = 100) -> list[dict]:
    sql = (
        "SELECT n.*, c.name AS course_name, c.color AS course_color "
        "FROM notes n LEFT JOIN courses c ON c.id = n.course_id "
    )
    args: list = []
    if course_id:
        sql += "WHERE n.course_id = ? "
        args.append(course_id)
    sql += "ORDER BY n.created_at DESC LIMIT ?"
    args.append(limit)
    return db.query(sql, args)


@app.delete("/api/notes/{note_id}")
def delete_note(note_id: int) -> dict:
    note = db.query_one("SELECT * FROM notes WHERE id = ?", (note_id,))
    if note and note["image_path"]:
        p = os.path.join(config.UPLOAD_DIR, note["image_path"])
        if os.path.exists(p):
            os.remove(p)
    db.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    return {"ok": True}


# ---------------------------------------------------------------- 待办

class TodoIn(BaseModel):
    title: str
    kind: str = "homework"
    due_date: str | None = None
    due_raw: str = ""
    course_id: int | None = None
    note_id: int | None = None
    remind_days: int = 2


@app.get("/api/todos")
def list_todos(include_done: bool = False) -> list[dict]:
    sql = (
        "SELECT t.*, c.name AS course_name, c.color AS course_color "
        "FROM todos t LEFT JOIN courses c ON c.id = t.course_id "
    )
    if not include_done:
        sql += "WHERE t.done = 0 "
    sql += "ORDER BY t.done, (t.due_date IS NULL), t.due_date, t.id"
    return db.query(sql)


@app.post("/api/todos")
def create_todo(payload: TodoIn) -> dict:
    tid = db.execute(
        "INSERT INTO todos(note_id, course_id, title, kind, due_date, due_raw, "
        "done, remind_days, created_at) VALUES(?,?,?,?,?,?,0,?,?)",
        (payload.note_id, payload.course_id, payload.title, payload.kind,
         payload.due_date, payload.due_raw, payload.remind_days,
         datetime.now().isoformat(timespec="seconds")),
    )
    return db.query_one("SELECT * FROM todos WHERE id = ?", (tid,)) or {}


@app.post("/api/todos/bulk")
def create_todos(items: list[TodoIn] = Body(...)) -> dict:
    created = 0
    for it in items:
        create_todo(it)
        created += 1
    return {"created": created}


@app.patch("/api/todos/{todo_id}")
def update_todo(todo_id: int, patch: dict = Body(...)) -> dict:
    allowed = {"title", "kind", "due_date", "done", "remind_days", "course_id"}
    fields = {k: v for k, v in patch.items() if k in allowed}
    if not fields:
        raise HTTPException(400, "没有可更新的字段")
    sets = ", ".join(f"{k} = ?" for k in fields)
    db.execute(f"UPDATE todos SET {sets} WHERE id = ?", (*fields.values(), todo_id))
    return db.query_one("SELECT * FROM todos WHERE id = ?", (todo_id,)) or {}


@app.delete("/api/todos/{todo_id}")
def delete_todo(todo_id: int) -> dict:
    db.execute("DELETE FROM todos WHERE id = ?", (todo_id,))
    return {"ok": True}


# ---------------------------------------------------------------- 复习卡片

class CardIn(BaseModel):
    front: str
    back: str = ""
    note_id: int | None = None
    course_id: int | None = None


@app.get("/api/cards")
def list_cards(due_only: bool = False) -> list[dict]:
    sql = (
        "SELECT k.*, c.name AS course_name, c.color AS course_color "
        "FROM cards k LEFT JOIN courses c ON c.id = k.course_id "
    )
    if due_only:
        sql += "WHERE k.next_review IS NULL OR k.next_review <= ? "
        return db.query(sql + "ORDER BY k.next_review", (date.today().isoformat(),))
    return db.query(sql + "ORDER BY k.id DESC")


@app.post("/api/cards")
def create_card(payload: CardIn) -> dict:
    cid = db.execute(
        "INSERT INTO cards(note_id, course_id, front, back, box, next_review, "
        "reviews, created_at) VALUES(?,?,?,?,1,?,0,?)",
        (payload.note_id, payload.course_id, payload.front, payload.back,
         date.today().isoformat(), datetime.now().isoformat(timespec="seconds")),
    )
    return db.query_one("SELECT * FROM cards WHERE id = ?", (cid,)) or {}


@app.post("/api/cards/bulk")
def create_cards(items: list[CardIn] = Body(...)) -> dict:
    for it in items:
        create_card(it)
    return {"created": len(items)}


@app.post("/api/cards/{card_id}/review")
def review_card(card_id: int, quality: str = "good") -> dict:
    """记忆盒算法：会 → 盒+1，间隔拉长；不会 → 回到盒 1。"""
    card = db.query_one("SELECT * FROM cards WHERE id = ?", (card_id,))
    if not card:
        raise HTTPException(404, "卡片不存在")
    intervals = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}
    box = card["box"]
    if quality == "again":
        box = 1
    else:
        box = min(5, box + 1)
    next_review = (date.today() + timedelta(days=intervals[box])).isoformat()
    db.execute(
        "UPDATE cards SET box = ?, next_review = ?, reviews = reviews + 1 WHERE id = ?",
        (box, next_review, card_id),
    )
    return db.query_one("SELECT * FROM cards WHERE id = ?", (card_id,)) or {}


@app.delete("/api/cards/{card_id}")
def delete_card(card_id: int) -> dict:
    db.execute("DELETE FROM cards WHERE id = ?", (card_id,))
    return {"ok": True}


# ---------------------------------------------------------------- 演示数据 / 统计

@app.get("/api/stats")
def stats() -> dict:
    """给比赛材料用的真实使用数据。"""
    total_notes = (db.query_one("SELECT COUNT(*) c FROM notes") or {"c": 0})["c"]
    total_todos = (db.query_one("SELECT COUNT(*) c FROM todos") or {"c": 0})["c"]
    done_todos = (db.query_one("SELECT COUNT(*) c FROM todos WHERE done=1") or {"c": 0})["c"]
    with_due = (db.query_one(
        "SELECT COUNT(*) c FROM todos WHERE due_date IS NOT NULL") or {"c": 0})["c"]
    return {
        "notes": total_notes,
        "todos": total_todos,
        "todos_done": done_todos,
        "todo_completion_rate": round(done_todos / total_todos, 3) if total_todos else 0,
        "todos_with_parsed_due": with_due,
        "due_parse_rate": round(with_due / total_todos, 3) if total_todos else 0,
        "cards": (db.query_one("SELECT COUNT(*) c FROM cards") or {"c": 0})["c"],
        "courses": (db.query_one("SELECT COUNT(*) c FROM courses") or {"c": 0})["c"],
    }


# ---------------------------------------------------------------- 前端静态资源

app.mount("/static", StaticFiles(directory=config.WEB_DIR), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(os.path.join(config.WEB_DIR, "index.html"))
