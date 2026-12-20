"""角色语音 / 配音外部工具适配包：后端抽象、适配表与占位降级。

自有语音编排流水线（断句、停顿、角色音色档表、多句拼接与对齐）后置；
本包先落地外部工具适配位，外部工具不可用时守卫降级，不伪装产出。
"""

from __future__ import annotations

from .adapters import (
    SpeechAdapterProfile,
    create_speech_backend,
    get_voice_adapter,
    list_voice_adapters,
    voice_adapter_summary,
)
from .backends import (
    LocalOfflineTtsBackend,
    NullSpeechBackend,
    RemoteVoiceCloneBackend,
    SpeechBackend,
    SpeechRequest,
    SpeechResult,
    VOICE_BACKEND_KINDS,
    VOICE_EMOTIONS,
    VOICE_FORMATS,
    VOICE_LANGS,
)

__all__ = [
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
    "VOICE_LANGS",
    "VOICE_BACKEND_KINDS",
    "VOICE_FORMATS",
    "VOICE_EMOTIONS",
]
