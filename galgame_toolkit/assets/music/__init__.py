"""音频 / 音乐外部工具适配包：后端抽象、适配表与占位降级。

自有乐谱编排流水线（调性 / 声部 / 和弦 / 段落 / 动机复用与校验）后置；
本包先落地外部工具适配位，外部工具不可用时守卫降级，不伪装产出。
"""

from __future__ import annotations

from .adapters import (
    MusicAdapterProfile,
    create_music_backend,
    get_music_adapter,
    list_music_adapters,
    music_adapter_summary,
)
from .backends import (
    MidiExportBackend,
    MusicBackend,
    MusicRequest,
    MusicResult,
    MUSIC_BACKEND_KINDS,
    MUSIC_FORMATS,
    MUSIC_KINDS,
    NullMusicBackend,
    RemoteMusicModelBackend,
    SampleExchangeBackend,
)

__all__ = [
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
    "MUSIC_KINDS",
    "MUSIC_BACKEND_KINDS",
    "MUSIC_FORMATS",
]
