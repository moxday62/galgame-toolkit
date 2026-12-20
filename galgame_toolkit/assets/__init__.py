"""立绘、背景、特效、音频与美术素材管线。

惰性装配说明（PEP 562）：
- 探测/登记/清单等轻量模块（``probe`` / ``registry`` / ``manifest``）直接导入；
  它们自身只依赖标准库，是脚本一致性检查等分析链路的刚需。
- 美术规格与后端家族（``art``，含 numpy / Pillow / ComfyUI 探测客户端、
  抠图后端、在线生成器等重依赖）改为首次访问时才加载，避免只跑脚本校验、
  资源探测等轻量路径时被迫拉起整条美术重依赖链。既有
  ``from galgame_toolkit.assets import ...`` 导入路径保持不变。
"""

from __future__ import annotations

import importlib
from typing import Any

from .importer import build_bundle, scan_assets
from .manifest import load_manifest, write_manifest_template
from .probe import AssetProbe, AssetProbeReport, create_minimal_png
from .registry import ResourceBundle

# 惰性符号：名字 -> (模块路径, 属性名)。首次访问时才 import 对应模块，
# 加载后缓存进模块 globals，避免重复解析。
_LAZY: dict[str, tuple[str, str]] = {
    # 纯数据规格（art.spec，无第三方依赖）
    "CharacterArtSpec": ("galgame_toolkit.assets.art.spec", "CharacterArtSpec"),
    "OutfitVariant": ("galgame_toolkit.assets.art.spec", "OutfitVariant"),
    "PortraitVariant": ("galgame_toolkit.assets.art.spec", "PortraitVariant"),
    "BackgroundArtSpec": ("galgame_toolkit.assets.art.spec", "BackgroundArtSpec"),
    "AudioArtSpec": ("galgame_toolkit.assets.art.spec", "AudioArtSpec"),
    "CropFrame": ("galgame_toolkit.assets.art.spec", "CropFrame"),
    "BorderCleaningRule": ("galgame_toolkit.assets.art.spec", "BorderCleaningRule"),
    # 边框策略
    "BorderPolicy": ("galgame_toolkit.assets.art.border_policy", "BorderPolicy"),
    "BorderReport": ("galgame_toolkit.assets.art.border_policy", "BorderReport"),
    # 生成后端抽象
    "GenerateRequest": ("galgame_toolkit.assets.art.generator", "GenerateRequest"),
    "GenerateResult": ("galgame_toolkit.assets.art.generator", "GenerateResult"),
    "ImageGeneratorBackend": ("galgame_toolkit.assets.art.generator", "ImageGeneratorBackend"),
    "NullImageGeneratorBackend": ("galgame_toolkit.assets.art.generator", "NullImageGeneratorBackend"),
    "ComfyUIGeneratorBackend": ("galgame_toolkit.assets.art.comfy_generator", "ComfyUIGeneratorBackend"),
    "NanoBananaGeneratorBackend": (
        "galgame_toolkit.assets.art.nano_banana_generator",
        "NanoBananaGeneratorBackend",
    ),
    "NanoBananaProfile": ("galgame_toolkit.assets.art.nano_banana_generator", "NanoBananaProfile"),
    "get_nano_banana_profile": (
        "galgame_toolkit.assets.art.nano_banana_generator",
        "get_nano_banana_profile",
    ),
    "ProceduralGeneratorBackend": (
        "galgame_toolkit.assets.art.procedural_generator",
        "ProceduralGeneratorBackend",
    ),
    "ProceduralEngineAdapter": (
        "galgame_toolkit.assets.art.procedural_generator",
        "ProceduralEngineAdapter",
    ),
    # 抠图后端
    "MattingBackend": ("galgame_toolkit.assets.art.matting", "MattingBackend"),
    "MattingResult": ("galgame_toolkit.assets.art.matting", "MattingResult"),
    "NullMattingBackend": ("galgame_toolkit.assets.art.matting", "NullMattingBackend"),
    "ComfyUIBackend": ("galgame_toolkit.assets.art.matting", "ComfyUIBackend"),
    "RembgBackend": ("galgame_toolkit.assets.art.matting", "RembgBackend"),
    "LargeModelMattingBackend": (
        "galgame_toolkit.assets.art.matting",
        "LargeModelMattingBackend",
    ),
    "MattingBackendProfile": (
        "galgame_toolkit.assets.art.matting_registry",
        "MattingBackendProfile",
    ),
    "MattingBackendRegistry": (
        "galgame_toolkit.assets.art.matting_registry",
        "MattingBackendRegistry",
    ),
    "OnlineApiBackend": ("galgame_toolkit.assets.art.matting_registry", "OnlineApiBackend"),
    "ManualMaskBackend": ("galgame_toolkit.assets.art.matting_registry", "ManualMaskBackend"),
    # ComfyUI 探测
    "ComfyUICapability": ("galgame_toolkit.assets.art.comfy_probe", "ComfyUICapability"),
    "ComfyUIProbe": ("galgame_toolkit.assets.art.comfy_probe", "ComfyUIProbe"),
    # 视觉适配器
    "VisionAdapterProfile": ("galgame_toolkit.assets.art.vision_adapters", "VisionAdapterProfile"),
    "get_vision_adapter": ("galgame_toolkit.assets.art.vision_adapters", "get_vision_adapter"),
    "list_vision_adapters": ("galgame_toolkit.assets.art.vision_adapters", "list_vision_adapters"),
    "vision_adapter_summary": (
        "galgame_toolkit.assets.art.vision_adapters",
        "vision_adapter_summary",
    ),
    # 素材管线
    "ArtPipeline": ("galgame_toolkit.assets.art.pipeline", "ArtPipeline"),
    "ArtPipelineReport": ("galgame_toolkit.assets.art.pipeline", "ArtPipelineReport"),
    # 占位图
    "placeholder_character_svg": (
        "galgame_toolkit.assets.art.placeholders",
        "placeholder_character_svg",
    ),
    "placeholder_background_svg": (
        "galgame_toolkit.assets.art.placeholders",
        "placeholder_background_svg",
    ),
    "write_placeholder": ("galgame_toolkit.assets.art.placeholders", "write_placeholder"),
    # 像素化（依赖可选的 image extra：numpy / Pillow）
    "PixelizeResult": ("galgame_toolkit.assets.art.pixelize", "PixelizeResult"),
    "pixelize_image": ("galgame_toolkit.assets.art.pixelize", "pixelize_image"),
    "pixelize_array": ("galgame_toolkit.assets.art.pixelize", "pixelize_array"),
    "hex_to_rgb": ("galgame_toolkit.assets.art.pixelize", "hex_to_rgb"),
    # 轻量领域模型
    "CharacterLayer": ("galgame_toolkit.assets.character", "CharacterLayer"),
    "BackgroundLayer": ("galgame_toolkit.assets.background", "BackgroundLayer"),
    "CGState": ("galgame_toolkit.assets.cg", "CGState"),
    "CGLayer": ("galgame_toolkit.assets.cg", "CGLayer"),
    "EffectManager": ("galgame_toolkit.assets.effects", "EffectManager"),
    "CameraState": ("galgame_toolkit.assets.effects", "CameraState"),
    "AudioManager": ("galgame_toolkit.assets.audio", "AudioManager"),
    # 程序化合成音效（SE，纯标准库）
    "SfxNote": ("galgame_toolkit.assets.sfx", "SfxNote"),
    "SfxClip": ("galgame_toolkit.assets.sfx", "SfxClip"),
    "SfxResult": ("galgame_toolkit.assets.sfx", "SfxResult"),
    "build_demo_clip": ("galgame_toolkit.assets.sfx", "build_demo_clip"),
    # 音频 / 音乐外部工具适配（后端抽象 + 适配表 + 占位降级）
    "MusicRequest": ("galgame_toolkit.assets.music", "MusicRequest"),
    "MusicResult": ("galgame_toolkit.assets.music", "MusicResult"),
    "MusicBackend": ("galgame_toolkit.assets.music", "MusicBackend"),
    "NullMusicBackend": ("galgame_toolkit.assets.music", "NullMusicBackend"),
    "MidiExportBackend": ("galgame_toolkit.assets.music", "MidiExportBackend"),
    "RemoteMusicModelBackend": ("galgame_toolkit.assets.music", "RemoteMusicModelBackend"),
    "SampleExchangeBackend": ("galgame_toolkit.assets.music", "SampleExchangeBackend"),
    "MusicAdapterProfile": ("galgame_toolkit.assets.music", "MusicAdapterProfile"),
    "list_music_adapters": ("galgame_toolkit.assets.music", "list_music_adapters"),
    "get_music_adapter": ("galgame_toolkit.assets.music", "get_music_adapter"),
    "music_adapter_summary": ("galgame_toolkit.assets.music", "music_adapter_summary"),
    "create_music_backend": ("galgame_toolkit.assets.music", "create_music_backend"),
    # 语音 / 配音外部工具适配（后端抽象 + 适配表 + 占位降级）
    "SpeechRequest": ("galgame_toolkit.assets.voice", "SpeechRequest"),
    "SpeechResult": ("galgame_toolkit.assets.voice", "SpeechResult"),
    "SpeechBackend": ("galgame_toolkit.assets.voice", "SpeechBackend"),
    "NullSpeechBackend": ("galgame_toolkit.assets.voice", "NullSpeechBackend"),
    "LocalOfflineTtsBackend": ("galgame_toolkit.assets.voice", "LocalOfflineTtsBackend"),
    "RemoteVoiceCloneBackend": ("galgame_toolkit.assets.voice", "RemoteVoiceCloneBackend"),
    "SpeechAdapterProfile": ("galgame_toolkit.assets.voice", "SpeechAdapterProfile"),
    "list_voice_adapters": ("galgame_toolkit.assets.voice", "list_voice_adapters"),
    "get_voice_adapter": ("galgame_toolkit.assets.voice", "get_voice_adapter"),
    "voice_adapter_summary": ("galgame_toolkit.assets.voice", "voice_adapter_summary"),
    "create_speech_backend": ("galgame_toolkit.assets.voice", "create_speech_backend"),
}

__all__ = [
    # 轻量刚需（直接导入）
    "AssetProbe",
    "AssetProbeReport",
    "create_minimal_png",
    "ResourceBundle",
    "load_manifest",
    "write_manifest_template",
    "scan_assets",
    "build_bundle",
    # 惰性符号
    "CharacterLayer",
    "BackgroundLayer",
    "CGState",
    "CGLayer",
    "EffectManager",
    "CameraState",
    "AudioManager",
    "SfxNote",
    "SfxClip",
    "SfxResult",
    "build_demo_clip",
    "MusicRequest",
    "MusicResult",
    "MusicBackend",
    "NullMusicBackend",
    "MidiExportBackend",
    "RemoteMusicModelBackend",
    "SampleExchangeBackend",
    "MusicAdapterProfile",
    "list_music_adapters",
    "get_music_adapter",
    "music_adapter_summary",
    "create_music_backend",
    "SpeechRequest",
    "SpeechResult",
    "SpeechBackend",
    "NullSpeechBackend",
    "LocalOfflineTtsBackend",
    "RemoteVoiceCloneBackend",
    "SpeechAdapterProfile",
    "list_voice_adapters",
    "get_voice_adapter",
    "voice_adapter_summary",
    "create_speech_backend",
    "CharacterArtSpec",
    "OutfitVariant",
    "PortraitVariant",
    "BackgroundArtSpec",
    "AudioArtSpec",
    "ArtPipeline",
    "ArtPipelineReport",
    "BorderPolicy",
    "BorderReport",
    "BorderCleaningRule",
    "CropFrame",
    "GenerateRequest",
    "GenerateResult",
    "ImageGeneratorBackend",
    "NullImageGeneratorBackend",
    "ComfyUIGeneratorBackend",
    "NanoBananaGeneratorBackend",
    "NanoBananaProfile",
    "get_nano_banana_profile",
    "MattingBackend",
    "MattingBackendRegistry",
    "MattingBackendProfile",
    "MattingResult",
    "NullMattingBackend",
    "ComfyUIBackend",
    "RembgBackend",
    "LargeModelMattingBackend",
    "VisionAdapterProfile",
    "get_vision_adapter",
    "list_vision_adapters",
    "vision_adapter_summary",
    "ComfyUICapability",
    "ComfyUIProbe",
    "placeholder_character_svg",
    "placeholder_background_svg",
    "write_placeholder",
    "PixelizeResult",
    "pixelize_image",
    "pixelize_array",
    "hex_to_rgb",
]


def __getattr__(name: str) -> Any:
    """PEP 562 惰性加载美术/后端家族符号。"""

    lazy = _LAZY.get(name)
    if lazy is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_path, attr = lazy
    value = getattr(importlib.import_module(module_path), attr)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return list(__all__)
