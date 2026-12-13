"""图片资源缓存抽象。

真实后端可以把图片解码为 Surface、Texture 或 Bitmap；
当前原型只记录路径、存在性和占位状态，避免把 pygame/Pillow 绑死在核心层。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ImageEntry:
    path: Path
    exists: bool
    missing: bool = False
    backend_image: Any | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "exists": self.exists,
            "missing": self.missing,
            "meta": self.meta,
        }


class ImageCache:
    """按路径缓存图片条目。"""

    def __init__(self):
        self._entries: dict[str, ImageEntry] = {}

    def get(self, path: Path) -> ImageEntry:
        key = str(path)
        if key not in self._entries:
            self._entries[key] = ImageEntry(path=path, exists=path.exists())
        return self._entries[key]

    def register(self, path: Path, backend_image: Any | None = None, meta: dict[str, Any] | None = None) -> ImageEntry:
        entry = self.get(path)
        entry.backend_image = backend_image
        if meta:
            entry.meta.update(meta)
        return entry

    def missing_paths(self) -> list[str]:
        return [entry.path.name for entry in self._entries.values() if entry.missing]

    def clear(self) -> None:
        self._entries.clear()

    def to_dict(self) -> dict[str, Any]:
        return {key: entry.to_dict() for key, entry in self._entries.items()}
