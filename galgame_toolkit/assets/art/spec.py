"""美术资产规格模型。

这一层不负责真正绘图，只定义角色差分、服装、背景、音频等资产元数据，
方便后续接 AI 生图、人工美术素材或外部素材包。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


VALID_AUDIO_KIND = {"bgm", "voice", "se", "ambient"}


@dataclass
class PortraitVariant:
    """角色表情差分。"""

    expression: str
    path: str | None = None
    hidden: bool = False
    layer: str = "body"
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class OutfitVariant:
    """角色服装差分。"""

    outfit_id: str
    name: str
    base_path: str | None = None
    portraits: dict[str, str] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class CropFrame:
    """安全裁切框。

    坐标使用 0~1 比例，避免绑定具体像素尺寸。
    抠图后应保留该范围内的主体，只裁掉框外杂边。
    """

    left: float = 0.0
    top: float = 0.0
    right: float = 1.0
    bottom: float = 1.0
    preserve_body: bool = True
    padding: int = 16

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not 0 <= self.left < self.right <= 1:
            errors.append("裁切框左右范围非法")
        if not 0 <= self.top < self.bottom <= 1:
            errors.append("裁切框上下范围非法")
        return errors


@dataclass
class BorderCleaningRule:
    """边框 / 杂边清理策略。

    strategy:
        - keep: 先完整保留主体，仅报告可疑边框
        - trim: 识别到纯色边框后裁掉
        - mask: 依赖蒙版把边框纳入背景
    """

    strategy: str = "keep"
    detect_color_border: bool = True
    detect_line_border: bool = True
    detect_shadow_halo: bool = True
    max_border_ratio: float = 0.08
    feather_edges: bool = True
    keep_body_margin: int = 12
    preserve_regions: list[str] = field(default_factory=lambda: ["legs", "arms", "hair", "skirt"])


@dataclass
class CharacterArtSpec:
    """角色美术规格。

    pose: 立绘姿态，例如 standing、upper_body、sitting。
    canvas: 建议画布尺寸，仅作为素材规范，不强制渲染。
    """

    character_id: str
    name: str
    pose: str = "standing"
    default_expression: str = "default"
    default_outfit: str | None = None
    portraits: list[PortraitVariant] = field(default_factory=list)
    outfits: list[OutfitVariant] = field(default_factory=list)
    palette: list[str] = field(default_factory=list)
    canvas: tuple[int, int] = (1024, 1536)
    crop_frame: CropFrame = field(default_factory=CropFrame)
    border_rule: BorderCleaningRule = field(default_factory=BorderCleaningRule)
    body_range: str = "full_body"
    critical_regions: list[str] = field(default_factory=lambda: ["legs", "arms", "hair"])
    meta: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        errors: list[str] = []
        w, h = self.canvas
        if w < 1 or h < 1:
            errors.append("角色画布宽高必须为正整数")
        ratio = self.border_rule.max_border_ratio
        if not 0.0 <= ratio <= 1.0:
            errors.append("边框最大占比必须在 0~1 之间")
        if self.border_rule.keep_body_margin < 0:
            errors.append("身体保留边距不能为负")
        errors.extend(self.crop_frame.validate())
        return errors

    def get_portrait(self, expression: str, outfit: str | None = None) -> str | None:
        if outfit:
            for outfit_item in self.outfits:
                if outfit_item.outfit_id == outfit:
                    path = outfit_item.portraits.get(expression)
                    if path:
                        return path
        for portrait in self.portraits:
            if portrait.expression == expression:
                return portrait.path
        return None


@dataclass
class BackgroundArtSpec:
    """背景美术规格。"""

    background_id: str
    name: str
    path: str | None = None
    layer: str = "background"
    lighting: str = "day"
    overlay_color: str | None = None
    canvas: tuple[int, int] = (1280, 720)
    meta: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        errors: list[str] = []
        w, h = self.canvas
        if w < 1 or h < 1:
            errors.append("背景画布宽高必须为正整数")
        return errors


@dataclass
class AudioArtSpec:
    """音频资产规格。"""

    audio_id: str
    name: str
    kind: str
    path: str | None = None
    loop: bool = False
    volume: float = 1.0
    duration: float | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        errors: list[str] = []
        if self.kind not in VALID_AUDIO_KIND:
            errors.append(f"未知音频类型: {self.kind}")
        if not 0.0 <= self.volume <= 1.0:
            errors.append("音量必须在 0~1 之间")
        if self.duration is not None and self.duration < 0:
            errors.append("音频时长不能为负")
        return errors
