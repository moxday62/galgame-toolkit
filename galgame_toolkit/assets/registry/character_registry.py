"""角色资源注册表。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .base import AssetRegistry


CHARACTER_POSITIONS = {"left", "center", "right"}


@dataclass
class CharacterAsset:
    character_id: str
    name: str
    default_expression: str = "default"
    default_outfit: str | None = None
    portraits: dict[str, str] = field(default_factory=dict)
    outfits: dict[str, str] = field(default_factory=dict)
    expressions: dict[str, dict[str, Any]] = field(default_factory=dict)
    rig_path: str | None = None
    model_format: str = "static"
    position: str = "center"
    scale: float = 1.0
    offset_x: int = 0
    offset_y: int = 0
    layer: str = "character"
    visible: bool = True
    opacity: float = 1.0
    meta: dict[str, Any] = field(default_factory=dict)


class CharacterRegistry(AssetRegistry[CharacterAsset]):
    def asset_type_name(self) -> str:
        return "角色"

    def parse(self, asset_id: str, raw: dict[str, Any]) -> CharacterAsset:
        position = raw.get("position", "center")
        if position not in CHARACTER_POSITIONS:
            raise ValueError(f"角色站位必须为 {sorted(CHARACTER_POSITIONS)}: {asset_id}")
        return CharacterAsset(
            character_id=asset_id,
            name=raw.get("name", asset_id),
            default_expression=raw.get("default_expression", "default"),
            default_outfit=raw.get("default_outfit"),
            portraits=raw.get("portraits", {}),
            outfits=raw.get("outfits", {}),
            expressions=raw.get("expressions", {}),
            rig_path=raw.get("rig_path"),
            model_format=raw.get("model_format", "static"),
            position=position,
            scale=raw.get("scale", 1.0),
            offset_x=raw.get("offset_x", 0),
            offset_y=raw.get("offset_y", 0),
            layer=raw.get("layer", "character"),
            visible=raw.get("visible", True),
            opacity=raw.get("opacity", 1.0),
            meta=raw.get("meta", {}),
        )
