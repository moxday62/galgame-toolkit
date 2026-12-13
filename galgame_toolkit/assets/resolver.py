"""统一资源路径解析。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .registry import ResourceBundle


class ResourceResolver:
    """把 Manifest 中的资源 ID / 相对路径解析为本地路径。"""

    def __init__(self, bundle: ResourceBundle):
        self.bundle = bundle

    def resolve_path(self, relative_path: str | None) -> Path | None:
        if not relative_path:
            return None
        return self.bundle.characters.resolve_path(relative_path)

    def character_portrait(self, character_id: str, expression: str, outfit: str | None = None) -> Path | None:
        if not self.bundle.characters.has(character_id):
            return None
        resource = self.bundle.characters.get(character_id)
        portraits = getattr(resource, "portraits", {})
        outfits = getattr(resource, "outfits", {})
        # 1) 服装 × 表情组合键（最具体差分，如 "winter:smile"）
        if outfit:
            combined = f"{outfit}:{expression}"
            if combined in portraits:
                return self.resolve_path(portraits[combined])
        # 2) 表情键
        if expression in portraits:
            return self.resolve_path(portraits[expression])
        # 3) 服装整套立绘兜底
        if outfit and outfit in outfits:
            return self.resolve_path(outfits[outfit])
        # 4) 默认立绘
        return self.resolve_path(portraits.get("default"))

    def background_path(self, background_id: str) -> Path | None:
        if not self.bundle.backgrounds.has(background_id):
            return None
        resource = self.bundle.backgrounds.get(background_id)
        return self.resolve_path(getattr(resource, "path", ""))

    def cg_path(self, cg_id: str) -> Path | None:
        if not self.bundle.cg.has(cg_id):
            return None
        resource = self.bundle.cg.get(cg_id)
        return self.resolve_path(getattr(resource, "path", ""))

    def rig_path(self, character_id: str) -> Path | None:
        if not self.bundle.characters.has(character_id):
            return None
        resource = self.bundle.characters.get(character_id)
        return self.resolve_path(getattr(resource, "rig_path", None))

    def part_image(self, character_id: str, relative: str | None) -> Path | None:
        if not relative:
            return None
        return self.resolve_path(relative)

    def expression_preset(self, character_id: str, expression: str) -> dict[str, Any] | None:
        if not self.bundle.characters.has(character_id):
            return None
        resource = self.bundle.characters.get(character_id)
        expressions = getattr(resource, "expressions", {})
        return expressions.get(expression)

    def ui_path(self, ui_id: str) -> Path | None:
        if not self.bundle.ui.has(ui_id):
            return None
        resource = self.bundle.ui.get(ui_id)
        return self.resolve_path(getattr(resource, "path", ""))

    def audio_path(self, audio_id: str) -> Path | None:
        if not self.bundle.audio.has(audio_id):
            return None
        resource = self.bundle.audio.get(audio_id)
        return self.resolve_path(getattr(resource, "path", ""))

    def existing(self, relative_path: str | None) -> bool:
        resolved = self.resolve_path(relative_path)
        return resolved is not None and resolved.exists()

    def describe(self, bundle: ResourceBundle) -> dict[str, Any]:
        return {
            "characters": sorted(bundle.characters.all().keys()),
            "backgrounds": sorted(bundle.backgrounds.all().keys()),
            "cg": sorted(bundle.cg.all().keys()),
            "ui": sorted(bundle.ui.all().keys()),
            "audio": sorted(bundle.audio.all().keys()),
        }
