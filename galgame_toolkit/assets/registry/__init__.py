"""资源注册系统。"""

from .audio_registry import AudioAsset, AudioRegistry
from .background_registry import BackgroundAsset, BackgroundRegistry
from .base import AssetRegistry
from .cg_registry import CGAsset, CGRegistry
from .resource_bundle import ResourceBundle
from .character_registry import CharacterAsset, CharacterRegistry
from .ui_registry import UIAsset, UIRegistry

__all__ = [
    "AssetRegistry",
    "CharacterAsset",
    "CharacterRegistry",
    "BackgroundAsset",
    "BackgroundRegistry",
    "AudioAsset",
    "AudioRegistry",
    "UIAsset",
    "UIRegistry",
    "CGAsset",
    "CGRegistry",
    "ResourceBundle",
]
