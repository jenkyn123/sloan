"""全局配置。

所有可调项集中在这里，方便后续接模型 / 改学期时只动一个文件。
环境变量优先于默认值。
"""
from __future__ import annotations

import os
from datetime import date

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
DB_PATH = os.path.join(DATA_DIR, "app.db")
WEB_DIR = os.path.join(BASE_DIR, "web")

# OCR 引擎：mock（默认，零依赖）/ paddle（真实识别）
OCR_ENGINE = os.environ.get("OCR_ENGINE", "mock").lower()

# 学期第一周的周一，用于换算「第 N 周周五」这类表达。
# 同济 2026-2027 学年秋季学期按 2026-09-07 起算，可用环境变量 SEMESTER_START 覆盖。
SEMESTER_START = date.fromisoformat(os.environ.get("SEMESTER_START", "2026-09-07"))

# 单张图片大小上限（MB）
MAX_UPLOAD_MB = 20

# 节次与时间段的对应关系，用于「按拍摄时间自动归档到课时」
PERIOD_SLOTS = [
    (1, 2, "08:00", "09:40"),
    (3, 4, "10:00", "11:40"),
    (5, 6, "13:30", "15:10"),
    (7, 8, "15:30", "17:10"),
    (9, 10, "18:30", "20:05"),
]

# 四类课堂信息的展示配置
CATEGORIES = {
    "knowledge": {"label": "知识点", "color": "#3b82f6"},
    "homework": {"label": "作业", "color": "#f59e0b"},
    "quiz": {"label": "测验", "color": "#8b5cf6"},
    "exam": {"label": "考试", "color": "#ef4444"},
}
