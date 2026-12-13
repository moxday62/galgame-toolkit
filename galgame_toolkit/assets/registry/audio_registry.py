"""音频资源注册表。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .base import AssetRegistry


@dataclass
class AudioAsset:
    audio_id: str
    path: str
    kind: str
    loop: bool = False
    volume: float = 1.0
    meta: dict[str, Any] = field(default_factory=dict)


class AudioRegistry(AssetRegistry[AudioAsset]):
    def asset_type_name(self) -> str:
        return "音频"

    def parse(self, asset_id: str, raw: dict[str, Any]) -> AudioAsset:
        kind = raw.get("kind")
        if kind not in {"bgm", "se", "voice"}:
            raise ValueError(f"音频类型必须为 bgm/se/voice: {asset_id}")
        return AudioAsset(
            audio_id=asset_id,
            path=raw["path"],
            kind=kind,
            loop=raw.get("loop", False),
            volume=raw.get("volume", 1.0),
            meta=raw.get("meta", {}),
        )
