"""UI 素材注册表。

UI 素材包含对话框底图、边框、名字框和选项按钮；它们独立于背景与角色图层。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .base import AssetRegistry


@dataclass
class UIAsset:
    asset_id: str
    name: str
    path: str
    kind: str
    position: str | None = None
    scale: float = 1.0
    width: int | None = None
    height: int | None = None
    anchor: str = "center"
    states: dict[str, str] = field(default_factory=dict)
    slice: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)


class UIRegistry(AssetRegistry[UIAsset]):
    def asset_type_name(self) -> str:
        return "UI"

    def parse(self, asset_id: str, raw: dict[str, Any]) -> UIAsset:
        return UIAsset(
            asset_id=asset_id,
            name=raw.get("name", asset_id),
            path=raw.get("path", ""),
            kind=raw.get("kind", "unknown"),
            position=raw.get("position"),
            scale=raw.get("scale", 1.0),
            width=raw.get("width"),
            height=raw.get("height"),
            anchor=raw.get("anchor", "center"),
            states=raw.get("states", {}),
            slice=raw.get("slice", {}),
            meta=raw.get("meta", {}),
        )
