"""OCR 引擎层。

当前阶段「模型接入先放着」，因此做成可插拔的适配器：

    mock   —— 默认。不依赖任何重型库，返回与真实课堂板书同构的示例文本，
              让整条链路（识别→分类→抽取→归档→提醒）今天就能跑通、能演示。
    paddle —— 真实识别。PaddleOCR PP-OCR 系列，本地 CPU 可跑。
              需要时 pip install paddlepaddle paddleocr，并把 OCR_ENGINE=paddle。

换成任何其他引擎（微信 OCR、百度 OCR、云端大模型）只需再写一个实现
recognize(image_path) -> (text, meta) 的类，在 get_engine() 里加一个分支。
"""
from __future__ import annotations

from .base import OcrResult, BaseOcr
from .mock import MockOcr

_ENGINE: BaseOcr | None = None


def get_engine(name: str | None = None) -> BaseOcr:
    """按配置返回引擎单例。"""
    global _ENGINE
    from .. import config

    name = (name or config.OCR_ENGINE or "mock").lower()
    if _ENGINE is not None and _ENGINE.name == name:
        return _ENGINE

    if name == "paddle":
        from .paddle import PaddleOcr
        _ENGINE = PaddleOcr()
    else:
        _ENGINE = MockOcr()
    return _ENGINE


__all__ = ["get_engine", "OcrResult", "BaseOcr"]
