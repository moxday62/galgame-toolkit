"""面部动作参数：眨眼、嘴型、视线和表情。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

VALID_MOUTHS = {"A", "I", "O", "U", "E", "neutral", "half_A", "closed"}
VALID_BROWS = {
    "neutral",
    "happy",
    "angry",
    "sad",
    "surprised",
    "worried",
    "raised",
    "knit",
}


@dataclass
class FaceMotionState:
    """一帧面部状态。"""

    eye_open_left: float = 1.0
    eye_open_right: float = 1.0
    mouth_shape: str = "neutral"
    mouth_open: float = 0.0
    look_x: float = 0.0
    look_y: float = 0.0
    blush: float = 0.0
    brows: str = "neutral"
    meta: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        errors: list[str] = []
        if self.mouth_shape not in VALID_MOUTHS:
            errors.append(f"未知嘴型: {self.mouth_shape}")
        if self.brows not in VALID_BROWS:
            errors.append(f"未知眉毛: {self.brows}")
        for label, value in [
            ("eye_open_left", self.eye_open_left),
            ("eye_open_right", self.eye_open_right),
            ("mouth_open", self.mouth_open),
            ("blush", self.blush),
        ]:
            if not 0.0 <= value <= 1.0:
                errors.append(f"{label} 必须在 0~1 之间")
        return errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "eye_open_left": self.eye_open_left,
            "eye_open_right": self.eye_open_right,
            "mouth_shape": self.mouth_shape,
            "mouth_open": self.mouth_open,
            "look_x": self.look_x,
            "look_y": self.look_y,
            "blush": self.blush,
            "brows": self.brows,
            "meta": self.meta,
        }


@dataclass
class ExpressionPreset:
    """表情预设，例如自然、笑、害羞、生气、难过。"""

    expression_id: str
    label: str
    face: FaceMotionState = field(default_factory=FaceMotionState)
    outfit: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "expression_id": self.expression_id,
            "label": self.label,
            "face": self.face.to_dict(),
            "outfit": self.outfit,
            "meta": self.meta,
        }
