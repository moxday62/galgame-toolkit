"""CG 资源注册表。

CG 是剧情节点中的整幅插画，图层位置通常位于背景之上、角色立绘或对话框之下；
具体叠放顺序由渲染后端按 `layer` 字段决定。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .base import AssetRegistry


@dataclass
class CGAsset:
    """单个 CG 素材登记项。"""

    cg_id: str
    name: str
    path: str
    layer: str = "cg"
    scale: float = 1.0
    visible: bool = True
    position: str = "center"
    offset_x: int = 0
    offset_y: int = 0
    fade_in: float = 0.0
    order: int = 0
    meta: dict[str, Any] = field(default_factory=dict)


class CGRegistry(AssetRegistry[CGAsset]):
    """按 ID 注册和查询 CG 素材。"""

    def asset_type_name(self) -> str:
        return "CG"

    def parse(self, asset_id: str, raw: dict[str, Any]) -> CGAsset:
        return CGAsset(
            cg_id=asset_id,
            name=raw.get("name", asset_id),
            path=raw.get("path", ""),
            layer=raw.get("layer", "cg"),
            scale=raw.get("scale", 1.0),
            visible=raw.get("visible", True),
            position=raw.get("position", "center"),
            offset_x=raw.get("offset_x", 0),
            offset_y=raw.get("offset_y", 0),
            fade_in=raw.get("fade_in", 0.0),
            order=raw.get("order", 0),
            meta=raw.get("meta", {}),
        )
