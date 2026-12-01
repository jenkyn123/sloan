"""OCR 引擎接口定义。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class OcrResult:
    text: str
    engine: str
    elapsed_ms: int = 0
    # 每行的置信度，便于前端把「识别不确定」的行标黄
    lines: list[dict] = field(default_factory=list)
    warning: str = ""

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "engine": self.engine,
            "elapsed_ms": self.elapsed_ms,
            "lines": self.lines,
            "warning": self.warning,
        }


class BaseOcr:
    name = "base"

    def recognize(self, image_path: str) -> OcrResult:  # pragma: no cover
        raise NotImplementedError
