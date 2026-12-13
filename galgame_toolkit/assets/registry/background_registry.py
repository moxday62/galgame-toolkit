"""背景资源注册表。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .base import AssetRegistry


@dataclass
class BackgroundAsset:
    background_id: str
    path: str
    overlay_color: str | None = None
    meta: dict[str, Any] = None


class BackgroundRegistry(AssetRegistry[BackgroundAsset]):
    def asset_type_name(self) -> str:
        return "背景"

    def parse(self, asset_id: str, raw: dict[str, Any]) -> BackgroundAsset:
        return BackgroundAsset(
            background_id=asset_id,
            path=raw["path"],
            overlay_color=raw.get("overlay_color"),
            meta=raw.get("meta", {}),
        )
