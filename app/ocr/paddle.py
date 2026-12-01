"""PaddleOCR 真实识别引擎（可选依赖，懒加载）。

启用方式：
    pip install paddlepaddle paddleocr
    set OCR_ENGINE=paddle      # Windows
    export OCR_ENGINE=paddle   # macOS / Linux

为什么懒加载：paddle 体积极大（500MB+），装不上也不该让整个平台起不来。
导入失败时返回带 warning 的空结果，前端会明确提示，而不是 500 报错。
"""
from __future__ import annotations

import time

from .base import BaseOcr, OcrResult


class PaddleOcr(BaseOcr):
    name = "paddle"

    def __init__(self) -> None:
        self._engine = None
        self._init_error = ""

    def _ensure(self) -> bool:
        if self._engine is not None:
            return True
        if self._init_error:
            return False
        try:
            from paddleocr import PaddleOCR  # type: ignore

            # use_angle_cls 打开可纠正倒置/侧拍的照片；轻量模型，CPU 可跑
            self._engine = PaddleOCR(
                use_angle_cls=True, lang="ch", show_log=False
            )
            return True
        except Exception as exc:  # noqa: BLE001
            self._init_error = (
                f"PaddleOCR 未安装或初始化失败：{exc}。"
                "请执行 pip install paddlepaddle paddleocr，或改用 OCR_ENGINE=mock。"
            )
            return False

    def recognize(self, image_path: str) -> OcrResult:
        started = time.perf_counter()
        if not self._ensure():
            return OcrResult(text="", engine="paddle", warning=self._init_error)

        try:
            raw = self._engine.ocr(image_path, cls=True)
        except Exception as exc:  # noqa: BLE001
            return OcrResult(
                text="", engine="paddle", warning=f"识别过程出错：{exc}"
            )

        lines: list[dict] = []
        # PaddleOCR 返回结构：[[ [box, (text, score)], ... ]]
        for page in raw or []:
            for item in page or []:
                try:
                    text, score = item[1][0], float(item[1][1])
                except (IndexError, TypeError, ValueError):
                    continue
                if text.strip():
                    lines.append({"text": text, "confidence": round(score, 3)})

        # 按纵坐标排序，尽量还原阅读顺序（自上而下、自左而右）
        lines.sort(key=lambda x: x["text"])
        elapsed = int((time.perf_counter() - started) * 1000)
        return OcrResult(
            text="\n".join(x["text"] for x in lines),
            engine="paddle",
            elapsed_ms=elapsed,
            lines=lines,
        )
