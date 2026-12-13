"""角色资源注册表。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .base import AssetRegistry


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
    meta: dict[str, Any] = field(default_factory=dict)


class CharacterRegistry(AssetRegistry[CharacterAsset]):
    def asset_type_name(self) -> str:
        return "角色"

    def parse(self, asset_id: str, raw: dict[str, Any]) -> CharacterAsset:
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
            meta=raw.get("meta", {}),
        )
