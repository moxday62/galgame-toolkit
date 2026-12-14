from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SettingsState:
    text_speed: float = 0.03
    auto_play: bool = False
    auto_play_interval: float = 1.5
    bgm_volume: float = 1.0
    se_volume: float = 1.0
    voice_volume: float = 1.0
    fullscreen: bool = False
    backlog_enabled: bool = True
    dialogue_box_path: str | None = None
    dialogue_border_path: str | None = None
    name_box_path: str | None = None
    choice_button_path: str | None = None
    dialogue_overlay_color: str | None = None
    dialogue_position: str = "bottom"
    dialogue_font_size: int = 24
    dialogue_line_height: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text_speed": self.text_speed,
            "auto_play": self.auto_play,
            "auto_play_interval": self.auto_play_interval,
            "bgm_volume": self.bgm_volume,
            "se_volume": self.se_volume,
            "voice_volume": self.voice_volume,
            "fullscreen": self.fullscreen,
            "backlog_enabled": self.backlog_enabled,
            "dialogue_box_path": self.dialogue_box_path,
            "dialogue_border_path": self.dialogue_border_path,
            "name_box_path": self.name_box_path,
            "choice_button_path": self.choice_button_path,
            "dialogue_overlay_color": self.dialogue_overlay_color,
            "dialogue_position": self.dialogue_position,
            "dialogue_font_size": self.dialogue_font_size,
            "dialogue_line_height": self.dialogue_line_height,
            "extra": dict(self.extra),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SettingsState":
        base = cls()
        merged = {**base.to_dict(), **data}
        return cls(**merged)

    @classmethod
    def default(cls) -> "SettingsState":
        return cls()

    def validate(self) -> list[str]:
        """校验音量、速度与字号范围；返回错误列表，空列表表示合法。"""

        errors: list[str] = []
        for name in ("bgm_volume", "se_volume", "voice_volume"):
            value = getattr(self, name)
            if not 0.0 <= float(value) <= 1.0:
                errors.append(f"音量 {name} 必须在 0~1 之间")
        if self.text_speed < 0:
            errors.append("文本速度不能为负")
        if self.auto_play_interval < 0:
            errors.append("自动播放间隔不能为负")
        if self.dialogue_font_size < 1:
            errors.append("对话框字号不能小于 1")
        if self.dialogue_line_height is not None and self.dialogue_line_height < 1:
            errors.append("对话框行高不能小于 1")
        return errors
