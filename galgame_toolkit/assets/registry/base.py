"""资源注册表基础抽象。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Generic, TypeVar

from ...common.errors import AssetNotFoundError

T = TypeVar("T")


class AssetRegistry(ABC, Generic[T]):
    """按 ID 注册和查询资源。

    具体资源类型只需声明模型类型，并在 load 阶段把外部数据转成 T。
    """

    def __init__(self, asset_root: Path | str | None = None):
        self.asset_root = Path(asset_root) if asset_root else None
        self._items: dict[str, T] = {}

    def register(self, asset_id: str, asset: T) -> None:
        self._items[asset_id] = asset

    def unregister(self, asset_id: str) -> None:
        self._items.pop(asset_id, None)

    def get(self, asset_id: str) -> T:
        if asset_id not in self._items:
            raise AssetNotFoundError(asset_id, self.asset_type_name())
        return self._items[asset_id]

    def has(self, asset_id: str) -> bool:
        return asset_id in self._items

    def all(self) -> dict[str, T]:
        return dict(self._items)

    def resolve_path(self, relative_path: str | Path) -> Path:
        path = Path(relative_path)
        if path.is_absolute():
            return path
        if self.asset_root is None:
            return path
        return self.asset_root / path

    @abstractmethod
    def asset_type_name(self) -> str:
        """返回资源类型中文名，用于错误提示。"""

    def load_many(self, items: dict[str, dict[str, Any]]) -> None:
        for asset_id, raw in items.items():
            self.register(asset_id, self.parse(asset_id, raw))

    @abstractmethod
    def parse(self, asset_id: str, raw: dict[str, Any]) -> T:
        """把外部字典转换为内部资源对象。"""
