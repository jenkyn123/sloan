"""文本分类：把 OCR 出来的句子分成 知识点 / 作业 / 测验 / 考试。

设计取舍：用关键词规则而不是模型。
理由（也是答辩可以讲的点）：
1. 可解释——每条结果都能指回命中的词，评委和用户都信得过；
2. 可人工增补——老师说话习惯不同，加词就行，不用重训；
3. 零成本、零延迟、离线可用，符合「本地优先」定位。
后续要换模型，只需替换 classify() 的实现，接口不变。
"""
from __future__ import annotations

import re

from . import timeparse

# 优先级从高到低：先判考试，再测验、作业，剩下归知识点
RULES: list[tuple[str, list[str]]] = [
    ("exam", ["期中", "期末", "考试", "闭卷", "开卷", "考核方式", "大作业答辩", "统考"]),
    ("quiz", ["测验", "小测", "随堂测", "随堂练习", "quiz", "摸底", "单元测"]),
    ("homework", ["作业", "提交", "上交", "截止", "ddl", "DDL", "报告", "论文",
                  "习题", "实验报告", "课后练习", "预习报告"]),
]

# 知识点信号词，用于兜底时给一点置信度
KNOWLEDGE_HINTS = ["定义", "定理", "公式", "推导", "性质", "条件", "结论",
                   "注意", "重点", "考点", "原理", "步骤", "方法"]


def classify(sentence: str) -> tuple[str, float, list[str]]:
    """返回 (类别, 置信度, 命中词)。"""
    s = sentence.replace(" ", "")
    for cat, words in RULES:
        hits = [w for w in words if w in s]
        if hits:
            # 命中越多、越具体，置信度越高
            conf = min(0.95, 0.6 + 0.12 * len(hits))
            return cat, round(conf, 2), hits
    hits = [w for w in KNOWLEDGE_HINTS if w in s]
    conf = min(0.9, 0.5 + 0.1 * len(hits)) if hits else 0.35
    return "knowledge", round(conf, 2), hits


def _clean_title(sentence: str) -> str:
    """把句子压成待办标题：去掉时间尾巴与多余标点，限制长度。"""
    s = re.sub(r"[，,。；;：:]+$", "", sentence.strip())
    s = re.sub(r"^(作业|任务|注意|提醒)[:：]?", "", s)
    return s[:60]


# 小标题专用词：这类短句是板书里的栏目名，不是待办
SECTION_WORDS = ("作业", "测验", "考试", "知识点", "随堂测验", "随堂小测",
                 "练习", "小结", "复习", "重点", "难点", "要求", "安排")


def is_heading(sentence: str) -> bool:
    """判断是不是板书里的小标题（如「二、作业」「三、随堂测验」）。

    这类句子必须排除在待办之外，否则每张照片都会多出两条无日期的空待办，
    把用户的待办列表淹没——这是规则式抽取最容易踩的坑。
    """
    s = re.sub(r"^([一二三四五六七八九十]+[、.．]|\(?[0-9]{1,2}[)、.．])\s*", "", sentence.strip())
    if len(s) <= 4 and any(w in s for w in SECTION_WORDS):
        return True
    if len(s) <= 3:
        return True
    return False


def extract(text: str, today=None, semester_start=None) -> list[dict]:
    """从整段 OCR 文本里抽取候选待办。

    只有「作业/测验/考试」类句子才会进入待办候选，
    知识点句子留给笔记，不进待办——这是产品设计上的关键取舍，
    避免把整页板书都变成提醒，把用户淹没。
    """
    items: list[dict] = []
    for sent in timeparse.split_sentences(text):
        if is_heading(sent):
            continue
        cat, conf, hits = classify(sent)
        if cat == "knowledge":
            continue
        due, due_raw, due_conf = timeparse.parse_deadline(
            sent, today=today, semester_start=semester_start
        )
        items.append({
            "title": _clean_title(sent),
            "kind": cat,
            "due_date": due.isoformat() if due else None,
            "due_raw": due_raw,
            "confidence": round(min(conf, 0.5 + due_conf_score(due_conf)), 2),
            "need_confirm": due is None or due_conf != "high",
            "hits": hits,
            "source": sent,
        })
    return items


def due_conf_score(level: str) -> float:
    return {"high": 0.45, "medium": 0.3, "low": 0.1}.get(level, 0.1)


def structure_notes(text: str) -> list[dict]:
    """把 OCR 文本整理成结构化笔记条目（分点排版）。

    识别「一、」「1.」「·」等层级标记，保留缩进层级。
    """
    blocks: list[dict] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        level = 0
        if re.match(r"^[一二三四五六七八九十]+[、.．]", line):
            level = 1
        elif re.match(r"^\(?[0-9]{1,2}[)、.．]", line):
            level = 2
        elif re.match(r"^[·•\-—*]", line):
            level = 2
        clean = re.sub(r"^([一二三四五六七八九十]+[、.．]|\(?[0-9]{1,2}[)、.．]|[·•\-—*])\s*", "", line)
        if not clean:
            continue
        cat, conf, _ = classify(clean)
        blocks.append({
            "text": clean,
            "level": level,
            "category": cat,
            "confidence": conf,
        })
    return blocks


def make_cards(text: str, limit: int = 6) -> list[dict]:
    """把知识点句子转成复习卡片：正面问、背面答。

    规则式做法，但补了一个关键细节：板书常写成「定义：……」，
    主语是「定义」这种空壳词，直接拿来做问题会得到「定义是什么？」——
    所以往上找最近的标题行当主语，得到「MOS管导通条件是什么？」。
    这就是「规则 + 版面结构」比纯关键词好用的地方。
    """
    GENERIC = {"定义", "公式", "定理", "性质", "结论", "注意", "重点",
               "条件", "原理", "方法", "步骤", "考点", "说明"}
    pat = re.compile(r"^(.{2,24}?)(?:是|为|指|定义|定理|条件|公式|：|:)(.+)$")
    cards: list[dict] = []
    seen: set[str] = set()
    heading = ""

    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        # 更新「最近的标题」：一级编号行，或没有句读/冒号的短行
        # 注意：必须排除含「：」的行，否则「性质：电场强度…」会被当成标题，
        # 生成「性质：电场强度满足叠加原理是什么？」这种病句。
        stripped = re.sub(
            r"^([一二三四五六七八九十]+[、.．]|\(?[0-9]{1,2}[)、.．])\s*", "", line
        )
        if stripped != line and len(stripped) <= 24:
            heading = stripped
        elif len(line) <= 14 and not re.search(r"[，。；,;：:]", line):
            heading = stripped
        # 去掉「第六章」「第七讲」这类序号，让问题更像人话
        heading = re.sub(r"^第[0-9一二三四五六七八九十百]+[章讲节部分]\s*", "", heading)

        for sent in timeparse.split_sentences(line):
            cat, _, _ = classify(sent)
            if cat != "knowledge":
                continue
            m = pat.match(sent)
            if not m:
                continue
            subject, body = m.group(1).strip(), m.group(2).strip()
            if subject in GENERIC:
                subject = heading or subject
            if len(body) < 4 or subject in GENERIC:
                continue
            front = f"{subject}是什么？"
            if front in seen:
                continue
            seen.add(front)
            cards.append({"front": front, "back": f"{subject}：{body}"})
            if len(cards) >= limit:
                return cards
    return cards
