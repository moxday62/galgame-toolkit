"""渲染层通用数据模型。

这一层不绑定 pygame、Web 或 Godot；只把引擎当前状态整理成渲染器可消费的场景数据。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RenderCharacter:
    """屏幕上的角色立绘状态。"""

    character_id: str
    position: str = "center"
    expression: str = "neutral"
    outfit: str = "default"
    transparency: int = 100
    visible: bool = True
    portrait_path: str | None = None
    rig_path: str | None = None
    rig_format: str = "static"
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "character_id": self.character_id,
            "position": self.position,
            "expression": self.expression,
            "outfit": self.outfit,
            "transparency": self.transparency,
            "visible": self.visible,
            "portrait_path": self.portrait_path,
            "rig_path": self.rig_path,
            "rig_format": self.rig_format,
            "extra": self.extra,
        }


@dataclass
class RenderBackground:
    """背景图与遮罩状态。"""

    path: str | None = None
    overlay_color: str | None = None
    transparency: int = 100
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "overlay_color": self.overlay_color,
            "transparency": self.transparency,
            "extra": self.extra,
        }


@dataclass
class RenderDialogueBox:
    """对话框素材与显示状态。"""

    background_path: str | None = None
    border_path: str | None = None
    name_box_path: str | None = None
    choice_button_path: str | None = None
    overlay_color: str | None = None
    position: str = "bottom"
    transparency: int = 100
    visible: bool = True
    speaker: str = ""
    text: str = ""
    font_size: int = 24
    line_height: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "background_path": self.background_path,
            "border_path": self.border_path,
            "name_box_path": self.name_box_path,
            "choice_button_path": self.choice_button_path,
            "overlay_color": self.overlay_color,
            "position": self.position,
            "transparency": self.transparency,
            "visible": self.visible,
            "speaker": self.speaker,
            "text": self.text,
            "font_size": self.font_size,
            "line_height": self.line_height,
            "extra": self.extra,
        }


@dataclass
class RenderCG:
    """剧情 CG 图层状态。"""

    cg_id: str
    path: str | None = None
    layer: str = "cg"
    scale: float = 1.0
    visible: bool = True
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cg_id": self.cg_id,
            "path": self.path,
            "layer": self.layer,
            "scale": self.scale,
            "visible": self.visible,
            "extra": self.extra,
        }


@dataclass
class RenderCamera:
    position: tuple[int, int] = (0, 0)
    zoom: float = 1.0
    rotation: float = 0.0
    shake_strength: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "position": list(self.position),
            "zoom": self.zoom,
            "rotation": self.rotation,
            "shake_strength": self.shake_strength,
        }


@dataclass
class RenderScene:
    """一帧画面的完整场景描述。"""

    background: RenderBackground = field(default_factory=RenderBackground)
    cg: RenderCG | None = None
    characters: list[RenderCharacter] = field(default_factory=list)
    dialogue_box: RenderDialogueBox = field(default_factory=RenderDialogueBox)
    camera: RenderCamera = field(default_factory=RenderCamera)
    effects: list[dict[str, Any]] = field(default_factory=list)
    audio: dict[str, str | None] = field(default_factory=dict)
    choices: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "background": self.background.to_dict(),
            "cg": self.cg.to_dict() if self.cg else None,
            "characters": [character.to_dict() for character in self.characters],
            "dialogue_box": self.dialogue_box.to_dict(),
            "camera": self.camera.to_dict(),
            "effects": self.effects,
            "audio": self.audio,
            "choices": self.choices,
        }
