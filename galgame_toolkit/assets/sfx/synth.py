"""程序化短音效（SE）合成：纯标准库波形 / 包络 / 滑音 / 噪声编排。

本模块只负责"合成规格 -> PCM 样本 -> 单声道 16-bit PCM WAV 落盘"这一段
纯数据产物，**不做实时播放**；播放后端仍留给 pygame / Web Audio 等可选层，
与现有图片素材链路一致：产物路径可被音频注册表与剧本指令引用。

依赖纪律：
- 仅用标准库 ``math`` / ``random`` / ``struct`` / ``wave``，不把 numpy 作为硬依赖；
- 合成质感为芯片音 / 方波类短音效，不替代成品配乐（BGM）与真人语音（TTS）；
- 规格非法或输出目录不可写时返回带警告的失败结果，不伪装成已出声。
"""

from __future__ import annotations

import math
import random
import struct
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

DEFAULT_SAMPLE_RATE = 44100
WAVEFORMS = {"sine", "square", "sawtooth", "triangle", "noise"}


def _clip01(value: float) -> float:
    return 0.0 if value < 0.0 else 1.0 if value > 1.0 else value


def _waveform_sample(waveform: str, phase: float, rng: random.Random) -> float:
    """取单个基础波形在相位 phase（弧度）上的采样，范围约 [-1, 1]。"""

    if waveform == "sine":
        return math.sin(phase)
    if waveform == "square":
        return 1.0 if math.sin(phase) >= 0.0 else -1.0
    if waveform == "sawtooth":
        frac = phase / (2.0 * math.pi) - math.floor(phase / (2.0 * math.pi))
        return 2.0 * frac - 1.0
    if waveform == "triangle":
        frac = phase / (2.0 * math.pi) - math.floor(phase / (2.0 * math.pi))
        return 2.0 * abs(2.0 * frac - 1.0) - 1.0
    # noise：可复现的白噪声
    return rng.uniform(-1.0, 1.0)


@dataclass
class SfxNote:
    """单个声音事件：一段起止明确的短音 / 滑音 / 噪声。"""

    start: float = 0.0
    duration: float = 0.2
    waveform: str = "square"
    freq: float = 440.0
    freq_end: float | None = None
    volume: float = 0.7
    attack: float = 0.01
    release: float = 0.03
    harmonics: list[float] = field(default_factory=list)
    seed: int = 0

    def validate(self) -> None:
        """校验规格；非法值抛 ValueError，由门面转成失败结果。"""

        if self.waveform not in WAVEFORMS:
            raise ValueError(f"未知波形: {self.waveform!r}")
        if self.duration <= 0:
            raise ValueError(f"音符时长必须为正: {self.duration}")
        if self.start < 0:
            raise ValueError(f"音符起始不能为负: {self.start}")
        if not (0.0 <= self.volume <= 1.0):
            raise ValueError(f"音量须在 0~1: {self.volume}")
        if self.freq <= 0:
            raise ValueError(f"频率必须为正: {self.freq}")
        if self.freq_end is not None and self.freq_end <= 0:
            raise ValueError(f"滑音结束频率必须为正: {self.freq_end}")
        if self.attack < 0 or self.release < 0:
            raise ValueError("包络 attack / release 不能为负")
        if self.attack + self.release >= self.duration:
            raise ValueError("attack 与 release 之和不能超过时长")
        if any(h < 0 for h in self.harmonics):
            raise ValueError("谐波幅度不能为负")

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "SfxNote":
        return cls(
            start=float(raw.get("start", 0.0)),
            duration=float(raw.get("duration", 0.2)),
            waveform=str(raw.get("waveform", "square")),
            freq=float(raw.get("freq", 440.0)),
            freq_end=(None if raw.get("freq_end") is None else float(raw["freq_end"])),
            volume=float(raw.get("volume", 0.7)),
            attack=float(raw.get("attack", 0.01)),
            release=float(raw.get("release", 0.03)),
            harmonics=[float(h) for h in raw.get("harmonics", [])],
            seed=int(raw.get("seed", 0)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "start": self.start,
            "duration": self.duration,
            "waveform": self.waveform,
            "freq": self.freq,
            "freq_end": self.freq_end,
            "volume": self.volume,
            "attack": self.attack,
            "release": self.release,
            "harmonics": list(self.harmonics),
            "seed": self.seed,
        }


@dataclass
class SfxResult:
    """合成音效产物结果。"""

    output_path: str | None = None
    duration: float = 0.0
    sample_count: int = 0
    sample_rate: int = DEFAULT_SAMPLE_RATE
    channel: int = 1
    note_count: int = 0
    warnings: list[str] = field(default_factory=list)

    @property
    def success(self) -> bool:
        return self.output_path is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "output_path": str(self.output_path) if self.output_path else None,
            "duration": round(self.duration, 4),
            "sample_count": self.sample_count,
            "sample_rate": self.sample_rate,
            "channel": self.channel,
            "note_count": self.note_count,
            "warnings": self.warnings,
        }


class SfxClip:
    """一条可渲染的合成片段：若干音符事件混合到一条 PCM 轨。"""

    def __init__(
        self,
        notes: Sequence[SfxNote],
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        master_volume: float = 0.8,
    ) -> None:
        if sample_rate <= 0:
            raise ValueError(f"采样率必须为正: {sample_rate}")
        if not (0.0 <= master_volume <= 1.0):
            raise ValueError(f"主音量须在 0~1: {master_volume}")
        self.notes = list(notes)
        self.sample_rate = sample_rate
        self.master_volume = master_volume

    @property
    def duration(self) -> float:
        if not self.notes:
            return 0.0
        return max(n.start + n.duration for n in self.notes)

    def _envelope(self, t: float, note: SfxNote) -> float:
        if note.attack > 0 and t < note.attack:
            return _clip01(t / note.attack)
        if note.release > 0 and t > note.duration - note.release:
            return _clip01((note.duration - t) / note.release)
        return 1.0

    def render(self) -> list[float]:
        """混合所有音符为一条 [-1, 1] 内的 PCM 样本轨。"""

        total = max(1, int(math.ceil(self.duration * self.sample_rate)))
        buffer = [0.0] * total

        for note in self.notes:
            note.validate()
            rng = random.Random(note.seed)
            start_i = int(round(note.start * self.sample_rate))
            count = int(round(note.duration * self.sample_rate))
            phase = 0.0
            for k in range(count):
                t = k / self.sample_rate
                if note.freq_end is not None:
                    freq = note.freq + (note.freq_end - note.freq) * (k / count)
                else:
                    freq = note.freq
                phase += 2.0 * math.pi * freq / self.sample_rate
                sample = _waveform_sample(note.waveform, phase, rng)
                for idx, harm in enumerate(note.harmonics, start=2):
                    sample += harm * _waveform_sample(note.waveform, phase * idx, rng)
                sample *= self._envelope(t, note) * note.volume
                slot = start_i + k
                if 0 <= slot < total:
                    buffer[slot] += sample

        peak = max((abs(x) for x in buffer), default=0.0)
        if peak > 1.0:
            buffer = [x / peak for x in buffer]
        scale = self.master_volume
        return [max(-1.0, min(1.0, x * scale)) for x in buffer]

    def write_wav(self, output_path: str | Path) -> SfxResult:
        """把片段写成单声道 16-bit PCM WAV；不可写时返回失败结果。"""

        destination = Path(output_path)
        warnings: list[str] = []
        if not self.notes:
            warnings.append("合成规格为空，未产出音频")
            return SfxResult(
                sample_rate=self.sample_rate,
                channel=1,
                warnings=warnings,
            )

        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            samples = self.render()
            frames = bytearray()
            for value in samples:
                frames += struct.pack("<h", int(max(-1.0, min(1.0, value)) * 32767))
            with wave.open(str(destination), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(self.sample_rate)
                wav.writeframes(bytes(frames))
        except OSError as exc:
            warnings.append(f"音频落盘失败: {exc}")
            return SfxResult(
                sample_rate=self.sample_rate,
                channel=1,
                note_count=len(self.notes),
                warnings=warnings,
            )

        return SfxResult(
            output_path=str(destination),
            duration=self.duration,
            sample_count=len(samples),
            sample_rate=self.sample_rate,
            channel=1,
            note_count=len(self.notes),
            warnings=warnings,
        )

    @classmethod
    def from_dict(cls, spec: dict[str, Any]) -> "SfxClip":
        notes = [SfxNote.from_dict(raw) for raw in spec.get("notes", [])]
        return cls(
            notes=notes,
            sample_rate=int(spec.get("sample_rate", DEFAULT_SAMPLE_RATE)),
            master_volume=float(spec.get("master_volume", 0.8)),
        )


def build_demo_clip(sample_rate: int = DEFAULT_SAMPLE_RATE) -> SfxClip:
    """内置演示编排：约 12 秒，覆盖点击 / 旋律 / 噪声 / 滑音 / 提示 / 节奏 / 收束。

    用于在正式拍板合成器参数体系前，给调用方一份可听、可复核的成品样本。
    """

    notes: list[SfxNote] = []

    def add(
        start: float,
        duration: float,
        waveform: str,
        freq: float,
        volume: float,
        freq_end: float | None = None,
        release: float = 0.03,
        harmonics: list[float] | None = None,
        seed: int = 0,
    ) -> None:
        notes.append(
            SfxNote(
                start=start,
                duration=duration,
                waveform=waveform,
                freq=freq,
                freq_end=freq_end,
                volume=volume,
                release=release,
                harmonics=harmonics or [],
                seed=seed,
            )
        )

    # 1) 开场三次 UI 点击（方波短音）
    for i, f0 in enumerate((880.0, 990.0, 1100.0)):
        add(0.0 + i * 0.15, 0.09, "square", f0, 0.5, release=0.02)

    # 2) 上行五声旋律（三角波）
    melody = (261.63, 293.66, 329.63, 392.0, 440.0, 523.25)
    for i, f0 in enumerate(melody):
        add(0.70 + i * 0.28, 0.22, "triangle", f0, 0.45)

    # 3) 噪声过渡打击（渐弱白噪声）
    for i in range(5):
        add(3.40 + i * 0.25, 0.12, "noise", 1000.0, 0.35 - i * 0.05, seed=i)

    # 4) 滑音示意：上滑 + 下滑
    add(4.80, 0.8, "sine", 330.0, 0.4, freq_end=660.0, release=0.08)
    add(5.75, 0.8, "sine", 660.0, 0.35, freq_end=220.0, release=0.08)

    # 5) 确认双音提示（重复两次）
    for base in (6.60, 7.60):
        add(base, 0.12, "sine", 660.0, 0.45)
        add(base + 0.14, 0.18, "sine", 880.0, 0.45)

    # 6) 方波芯片低音节奏
    for i, start in enumerate((8.60, 8.95, 9.30, 9.65, 10.00)):
        add(start, 0.12, "square", 196.0, 0.35, release=0.02)

    # 7) 收束和弦（三角波 + 谐波叠加，长音渐弱）
    add(10.60, 1.3, "triangle", 523.25, 0.4, release=0.25, harmonics=[0.3, 0.15])
    add(10.60, 1.3, "triangle", 659.25, 0.3, release=0.25)
    add(10.60, 1.3, "triangle", 783.99, 0.25, release=0.25)

    return SfxClip(notes=notes, sample_rate=sample_rate, master_volume=0.8)
