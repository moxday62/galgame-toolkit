"""程序化短音效（SE）合成包：波形 / 包络 / 滑音 / 噪声编排与 WAV 落盘。"""

from __future__ import annotations

from .synth import (
    DEFAULT_SAMPLE_RATE,
    SfxClip,
    SfxNote,
    SfxResult,
    WAVEFORMS,
    build_demo_clip,
)

__all__ = [
    "DEFAULT_SAMPLE_RATE",
    "SfxClip",
    "SfxNote",
    "SfxResult",
    "WAVEFORMS",
    "build_demo_clip",
]
