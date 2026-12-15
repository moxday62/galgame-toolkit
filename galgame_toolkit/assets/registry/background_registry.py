"""背景资源注册表。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .base import AssetRegistry

FIT_MODES = {"cover", "contain", "stretch", "tile"}
BACKGROUND_POSITIONS = {"left", "center", "right", "top", "bottom"}


@dataclass
class BackgroundAsset:
    background_id: str
    path: str
    overlay_color: str | None = None
    fit_mode: str = "stretch"
    position: str = "center"
    scale: float = 1.0
    parallax: float = 0.0
    fade_in: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)


class BackgroundRegistry(AssetRegistry[BackgroundAsset]):
    def asset_type_name(self) -> str:
        return "背景"

    def parse(self, asset_id: str, raw: dict[str, Any]) -> BackgroundAsset:
        fit_mode = raw.get("fit_mode", "stretch")
        if fit_mode not in FIT_MODES:
            raise ValueError(f"背景填充模式必须为 {sorted(FIT_MODES)}: {asset_id}")
        position = raw.get("position", "center")
        if position not in BACKGROUND_POSITIONS:
            raise ValueError(f"背景位置必须为 {sorted(BACKGROUND_POSITIONS)}: {asset_id}")
        return BackgroundAsset(
            background_id=asset_id,
            path=raw["path"],
            overlay_color=raw.get("overlay_color"),
            fit_mode=fit_mode,
            position=position,
            scale=raw.get("scale", 1.0),
            parallax=raw.get("parallax", 0.0),
            fade_in=raw.get("fade_in", 0.0),
            meta=raw.get("meta", {}),
        )
