"""Mock OCR 引擎：零依赖，返回与真实课堂板书同构的文本。

用途：
1. 让整条链路在没装 PaddleOCR 的机器上也能跑通、能演示、能写测试；
2. 作为答辩时的「降级方案」——网络/依赖出问题也能继续讲产品逻辑。

文本内容是照着真实课堂场景写的（板书 + 作业 + 测验 + 考试混排），
所以分类与时间抽取模块拿到的是真实难度的输入，不是玩具数据。
"""
from __future__ import annotations

import hashlib
import time

from .base import BaseOcr, OcrResult

SAMPLES: list[tuple[str, str]] = [
    (
        "模拟电子技术",
        """第五章 场效应管放大电路
一、MOS管导通条件
定义：栅源电压 Vgs 大于开启电压 Vth 时，沟道形成，漏源之间导通
公式：Id = Kn(Vgs - Vth)^2，其中 Kn 由工艺参数决定
二、作业
第12周周五前提交实验报告，不少于2000字
三、随堂测验
下周三随堂小测，范围第五章全部内容""",
    ),
    (
        "数字逻辑",
        """组合逻辑电路分析步骤
1. 由逻辑图写出各输出端的逻辑表达式
2. 用代数法或卡诺图化简逻辑表达式
3. 列出真值表并说明电路功能
作业：习题5-3、5-7，11月28日前提交
期末考试范围：第1章至第6章，闭卷""",
    ),
    (
        "高等数学",
        """第七讲 定积分的应用
定理：若 f(x) 在闭区间[a,b]上连续，则变上限积分函数可导
重点：换元法与分部积分法的适用条件
注意：定积分换元后上下限要同步替换
作业：课后练习7.2，本周五前上交""",
    ),
    (
        "大学物理",
        """第六章 静电场
性质：电场强度满足叠加原理
结论：高斯定理适用于具有对称性的电荷分布
课后作业第3、5、9题，12月10日截止
随堂小测安排在下周二，占平时成绩20%""",
    ),
]


class MockOcr(BaseOcr):
    name = "mock"

    def recognize(self, image_path: str) -> OcrResult:
        started = time.perf_counter()
        # 用文件名+大小做稳定散列，保证同一张图多次上传结果一致（便于演示和复现）
        try:
            with open(image_path, "rb") as f:
                digest = hashlib.md5(f.read(4096)).hexdigest()
        except OSError:
            digest = "0"
        idx = int(digest[:8], 16) % len(SAMPLES)
        course, text = SAMPLES[idx]

        lines = [
            {"text": ln, "confidence": 0.93 if i % 5 else 0.78}
            for i, ln in enumerate(text.splitlines())
            if ln.strip()
        ]
        elapsed = int((time.perf_counter() - started) * 1000) + 280
        return OcrResult(
            text=text,
            engine="mock",
            elapsed_ms=elapsed,
            lines=lines,
            warning="当前为演示引擎（mock），识别结果为内置样例；设置 OCR_ENGINE=paddle 可启用真实识别。",
        )
