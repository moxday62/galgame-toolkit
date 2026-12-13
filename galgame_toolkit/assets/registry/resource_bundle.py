"""聚合角色、背景、音频注册表。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .audio_registry import AudioRegistry
from .background_registry import BackgroundRegistry
from .character_registry import CharacterRegistry
from .cg_registry import CGRegistry
from .ui_registry import UIRegistry


class ResourceBundle:
    def __init__(self, asset_root: str | Path | None = None):
        self.characters = CharacterRegistry(asset_root)
        self.backgrounds = BackgroundRegistry(asset_root)
        self.cg = CGRegistry(asset_root)
        self.audio = AudioRegistry(asset_root)
        self.ui = UIRegistry(asset_root)

    def load_manifest(self, manifest: dict[str, dict[str, Any]]) -> None:
        self.characters.load_many(manifest.get("characters", {}))
        self.backgrounds.load_many(manifest.get("backgrounds", {}))
        self.cg.load_many(manifest.get("cg", {}))
        self.audio.load_many(manifest.get("audio", {}))
        self.ui.load_many(manifest.get("ui", {}))

    def describe(self) -> dict[str, Any]:
        """汇总资源包中的角色、背景、UI、音频登记项。"""

        return {
            "asset_root": str(self.characters.asset_root) if self.characters.asset_root else None,
            "characters": sorted(self.characters.all().keys()),
            "backgrounds": sorted(self.backgrounds.all().keys()),
            "cg": sorted(self.cg.all().keys()),
            "ui": sorted(self.ui.all().keys()),
            "audio": sorted(self.audio.all().keys()),
        }

    def art_specs(self) -> dict[str, Any]:
        """导出角色与背景规格描述。"""

        return {
            "characters": {
                character_id: self._character_spec(character)
                for character_id, character in self.characters.all().items()
            },
            "backgrounds": {
                background_id: self._background_spec(background)
                for background_id, background in self.backgrounds.all().items()
            },
            "cg": {
                cg_id: self._cg_spec(cg)
                for cg_id, cg in self.cg.all().items()
            },
            "audio": {
                audio_id: self._audio_spec(audio)
                for audio_id, audio in self.audio.all().items()
            },
        }

    @staticmethod
    def _character_spec(character: Any) -> dict[str, Any]:
        return {
            "name": getattr(character, "name", character.character_id),
            "default_expression": getattr(character, "default_expression", "default"),
            "default_outfit": getattr(character, "default_outfit", None),
            "portraits": getattr(character, "portraits", {}),
            "outfits": getattr(character, "outfits", {}),
            "rig_path": getattr(character, "rig_path", None),
            "model_format": getattr(character, "model_format", "static"),
            "meta": getattr(character, "meta", {}),
        }

    @staticmethod
    def _background_spec(background: Any) -> dict[str, Any]:
        return {
            "path": getattr(background, "path", None),
            "overlay_color": getattr(background, "overlay_color", None),
            "meta": getattr(background, "meta", {}),
        }

    @staticmethod
    def _cg_spec(cg: Any) -> dict[str, Any]:
        return {
            "name": getattr(cg, "name", cg.cg_id),
            "path": getattr(cg, "path", None),
            "layer": getattr(cg, "layer", "cg"),
            "scale": getattr(cg, "scale", 1.0),
            "visible": getattr(cg, "visible", True),
            "meta": getattr(cg, "meta", {}),
        }

    @staticmethod
    def _audio_spec(audio: Any) -> dict[str, Any]:
        return {
            "path": getattr(audio, "path", None),
            "kind": getattr(audio, "kind", "se"),
            "loop": getattr(audio, "loop", False),
            "volume": getattr(audio, "volume", 1.0),
            "meta": getattr(audio, "meta", {}),
        }
