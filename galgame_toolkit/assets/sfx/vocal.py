"""程序化角色哼鸣（拟声音节）合成：基频 + 元音共振峰 + 情绪音调曲线。

定位：为台词节点提供短哼鸣 / 音节拟声（类似 2D 像素游戏的角色语言），
**不做真人语音 / TTS**。本模块只产出 PCM 样本与 WAV 落盘，不做实时播放；
真人录音 / 采样音节复用作为后续后端适配，不绑死在当前实现里。

音节表按语种单列两张，互不混用：
- 英文元音表 ``EN_VOWELS``：a/e/i/o/u 的 F1/F2 共振峰近似；
- 中文拼音表 ``ZH_FINALS``：韵母共振峰近似；声母只在 ``ZH_INITIALS`` 登记占位，
  塞音 / 擦音的瞬态发音尚未合成，留作后续后端适配。

合成思路（纯标准库）：
- 嗓源：基频整数倍谐波序列，幅度按 1/h 衰减；
- 音节音色：对谐波频率按 F1 / F2 共振峰做高斯增益加权，按语种查表；
- 情绪：基频随时间走 平 / 上扬 / 下滑 / 颤抖 曲线；
- 气息：可选叠加可复现白噪声比例，模拟沙哑 / 非人类嗓质。
"""

from __future__ import annotations

import math
import random
import struct
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from .synth import DEFAULT_SAMPLE_RATE, SfxResult, _clip01

# 英文元音共振峰 F1 / F2（Hz），近似值，仅用于音色测试样本。
EN_VOWELS: dict[str, tuple[float, float]] = {
    "a": (730.0, 1090.0),
    "e": (530.0, 1840.0),
    "i": (270.0, 2290.0),
    "o": (570.0, 840.0),
    "u": (300.0, 870.0),
}

# 向后兼容别名：旧代码按 VOWELS 取英文元音表。
VOWELS: dict[str, tuple[float, float]] = EN_VOWELS

# 中文拼音声母（仅登记占位：塞音 / 擦音瞬态未合成，后续后端适配）。
ZH_INITIALS: tuple[str, ...] = (
    "zh", "ch", "sh",
    "b", "p", "m", "f", "d", "t", "n", "l", "g", "k", "h",
    "j", "q", "x", "r", "z", "c", "s", "y", "w",
)

# 中文韵母共振峰 F1 / F2（Hz），近似值，取韵母主元音音色；双元音暂不做滑变。
ZH_FINALS: dict[str, tuple[float, float]] = {
    "a": (730.0, 1090.0),
    "o": (570.0, 840.0),
    "e": (500.0, 1700.0),
    "i": (270.0, 2290.0),
    "u": (300.0, 870.0),
    "ü": (320.0, 1900.0),
    "ai": (700.0, 1500.0),
    "ei": (500.0, 1900.0),
    "ao": (700.0, 700.0),
    "ou": (500.0, 700.0),
    "ie": (350.0, 2000.0),
    "üe": (350.0, 1900.0),
    "er": (500.0, 1300.0),
    "an": (650.0, 1200.0),
    "en": (500.0, 1500.0),
    "in": (300.0, 2100.0),
    "un": (350.0, 900.0),
    "ang": (700.0, 1100.0),
    "eng": (500.0, 1700.0),
    "ing": (300.0, 2200.0),
    "ong": (400.0, 800.0),
    "ia": (600.0, 1800.0),
    "ua": (600.0, 1100.0),
    "uo": (500.0, 800.0),
    "iao": (600.0, 1500.0),
    "uai": (600.0, 1400.0),
    "ian": (500.0, 1700.0),
    "uan": (600.0, 1100.0),
    "üan": (500.0, 1600.0),
    "uang": (600.0, 1100.0),
    "iang": (600.0, 1700.0),
    "iong": (400.0, 900.0),
}

# 语种 → 音节表；只收录英文元音与中文拼音，其它语种暂不考虑。
LANG_VOWELS: dict[str, dict[str, tuple[float, float]]] = {
    "en": EN_VOWELS,
    "zh": ZH_FINALS,
}
SUPPORTED_LANGUAGES: tuple[str, ...] = ("en", "zh")

EMOTIONS = {"neutral", "rising", "falling", "tremble"}
FORMANT_BANDWIDTH = 160.0


def split_pinyin(syllable: str) -> tuple[str, str]:
    """把无调拼音音节拆成 (声母, 韵母)；无可识别声母时声母为空串。"""

    raw = syllable.strip().lower()
    for initial in ("zh", "ch", "sh"):
        if raw.startswith(initial):
            return initial, raw[len(initial):]
    for initial in ZH_INITIALS:
        if len(initial) == 1 and raw.startswith(initial):
            return initial, raw[1:]
    return "", raw


def resolve_formants(lang: str, syllable: str) -> tuple[float, float]:
    """按语种查表取音节的 F1/F2 共振峰；查不到则明确报错。"""

    if lang not in LANG_VOWELS:
        raise ValueError(
            f"不支持的语种: {lang!r}（可选: {', '.join(SUPPORTED_LANGUAGES)}）"
        )
    table = LANG_VOWELS[lang]
    key = syllable.strip().lower()
    if lang == "zh":
        _, final = split_pinyin(key)
        if final in table:
            return table[final]
        if key in table:
            return table[key]
        raise ValueError(f"未知中文拼音音节: {syllable!r}")
    if key in table:
        return table[key]
    raise ValueError(f"未知英文元音: {syllable!r}")


def _formant_gain(freq: float, f1: float, f2: float) -> float:
    """谐波频率落在共振峰附近时给增益。"""

    g1 = math.exp(-((freq - f1) / FORMANT_BANDWIDTH) ** 2)
    g2 = math.exp(-((freq - f2) / FORMANT_BANDWIDTH) ** 2)
    return 1.0 + 0.9 * (g1 + g2)


@dataclass
class VocalNote:
    """单个角色哼鸣音节。"""

    f0: float = 220.0
    vowel: str = "a"
    lang: str = "en"
    duration: float = 0.25
    emotion: str = "neutral"
    volume: float = 0.7
    attack: float = 0.02
    release: float = 0.05
    harmonics: int = 6
    breath: float = 0.0
    seed: int = 0

    def validate(self) -> None:
        resolve_formants(self.lang, self.vowel)
        if self.emotion not in EMOTIONS:
            raise ValueError(f"未知情绪: {self.emotion!r}")
        if self.f0 <= 0:
            raise ValueError(f"基频必须为正: {self.f0}")
        if self.duration <= 0:
            raise ValueError(f"哼鸣时长必须为正: {self.duration}")
        if not (0.0 <= self.volume <= 1.0):
            raise ValueError(f"音量须在 0~1: {self.volume}")
        if not (0.0 <= self.breath <= 1.0):
            raise ValueError(f"气息比例须在 0~1: {self.breath}")
        if self.harmonics < 1:
            raise ValueError("谐波数至少为 1")
        if self.attack < 0 or self.release < 0:
            raise ValueError("包络 attack / release 不能为负")
        if self.attack + self.release >= self.duration:
            raise ValueError("attack 与 release 之和不能超过时长")

    def pitch_at(self, t: float) -> float:
        """情绪对应的基频曲线。"""

        base = self.f0
        if self.emotion == "rising":
            return base * (1.0 + 0.30 * (t / self.duration))
        if self.emotion == "falling":
            return base * (1.0 - 0.30 * (t / self.duration))
        if self.emotion == "tremble":
            return base * (1.0 + 0.03 * math.sin(2.0 * math.pi * 7.0 * t))
        return base

    def envelope(self, t: float) -> float:
        if self.attack > 0 and t < self.attack:
            return _clip01(t / self.attack)
        if self.release > 0 and t > self.duration - self.release:
            return _clip01((self.duration - t) / self.release)
        return 1.0

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "VocalNote":
        return cls(
            f0=float(raw.get("f0", 220.0)),
            vowel=str(raw.get("vowel", "a")),
            lang=str(raw.get("lang", "en")),
            duration=float(raw.get("duration", 0.25)),
            emotion=str(raw.get("emotion", "neutral")),
            volume=float(raw.get("volume", 0.7)),
            attack=float(raw.get("attack", 0.02)),
            release=float(raw.get("release", 0.05)),
            harmonics=int(raw.get("harmonics", 6)),
            breath=float(raw.get("breath", 0.0)),
            seed=int(raw.get("seed", 0)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "f0": self.f0,
            "vowel": self.vowel,
            "lang": self.lang,
            "duration": self.duration,
            "emotion": self.emotion,
            "volume": self.volume,
            "attack": self.attack,
            "release": self.release,
            "harmonics": self.harmonics,
            "breath": self.breath,
            "seed": self.seed,
        }


def render_vocal(note: VocalNote, sample_rate: int = DEFAULT_SAMPLE_RATE) -> list[float]:
    """把单个哼鸣音节渲染成 [-1, 1] 内 PCM 样本轨。"""

    note.validate()
    f1, f2 = resolve_formants(note.lang, note.vowel)
    count = int(round(note.duration * sample_rate))
    phases = [0.0] * note.harmonics
    rng = random.Random(note.seed)
    buffer = [0.0] * count

    for k in range(count):
        t = k / sample_rate
        f0 = note.pitch_at(t)
        sample = 0.0
        for h in range(1, note.harmonics + 1):
            hf = h * f0
            phases[h - 1] += 2.0 * math.pi * hf / sample_rate
            source = math.sin(phases[h - 1])
            amplitude = (1.0 / h) * _formant_gain(hf, f1, f2)
            sample += source * amplitude
        if note.breath > 0:
            sample += note.breath * rng.uniform(-1.0, 1.0)
        buffer[k] = sample * note.envelope(t) * note.volume

    peak = max((abs(x) for x in buffer), default=0.0)
    scale = 1.0 / peak if peak > 1.0 else 1.0
    return [max(-1.0, min(1.0, x * scale)) for x in buffer]


def _write_wav(samples: list[float], path: Path, sample_rate: int, note_count: int) -> SfxResult:
    warnings: list[str] = []
    if not samples:
        warnings.append("哼鸣样本为空，未产出音频")
        return SfxResult(sample_rate=sample_rate, channel=1, warnings=warnings)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        frames = bytearray()
        for value in samples:
            frames += struct.pack("<h", int(max(-1.0, min(1.0, value)) * 32767))
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(bytes(frames))
    except OSError as exc:
        warnings.append(f"音频落盘失败: {exc}")
        return SfxResult(sample_rate=sample_rate, channel=1, note_count=note_count, warnings=warnings)

    return SfxResult(
        output_path=str(path),
        duration=len(samples) / sample_rate,
        sample_count=len(samples),
        sample_rate=sample_rate,
        channel=1,
        note_count=note_count,
        warnings=warnings,
    )


def write_vocal_wav(
    note: VocalNote,
    output_path: str | Path,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
) -> SfxResult:
    """单个哼鸣音节落盘为 WAV。"""

    samples = render_vocal(note, sample_rate=sample_rate)
    return _write_wav(samples, Path(output_path), sample_rate, 1)


def build_vocal_samples() -> list[tuple[str, VocalNote]]:
    """音色测试样本矩阵：角色 × 语种音节 × 情绪。

    角色档案用基频 / 谐波数 / 气息拉开嗓音差距；先供试听挑方向，
    不代表最终角色配音定型。英文样本走 ``en`` 元音表，中文样本走 ``zh`` 拼音表。
    """

    samples: list[tuple[str, VocalNote]] = [
        ("girl_high_a_neutral", VocalNote(f0=320.0, vowel="a", lang="en", emotion="neutral", harmonics=6, breath=0.05, seed=1)),
        ("girl_high_a_rising", VocalNote(f0=320.0, vowel="a", lang="en", emotion="rising", harmonics=6, breath=0.05, seed=2)),
        ("girl_high_i_neutral", VocalNote(f0=320.0, vowel="i", lang="en", emotion="neutral", harmonics=6, breath=0.05, seed=3)),
        ("boy_mid_e_neutral", VocalNote(f0=220.0, vowel="e", lang="en", emotion="neutral", harmonics=6, seed=4)),
        ("boy_mid_e_rising", VocalNote(f0=220.0, vowel="e", lang="en", emotion="rising", harmonics=6, seed=5)),
        ("man_low_o_neutral", VocalNote(f0=110.0, vowel="o", lang="en", emotion="neutral", harmonics=5, seed=6)),
        ("man_low_o_falling", VocalNote(f0=110.0, vowel="o", lang="en", emotion="falling", harmonics=5, seed=7)),
        ("monster_u_neutral", VocalNote(f0=80.0, vowel="u", lang="en", emotion="neutral", harmonics=4, breath=0.25, seed=8)),
        ("monster_u_tremble", VocalNote(f0=80.0, vowel="u", lang="en", emotion="tremble", harmonics=4, breath=0.25, seed=9)),
        ("girl_ni_neutral", VocalNote(f0=320.0, vowel="ni", lang="zh", emotion="neutral", harmonics=6, breath=0.05, seed=10)),
        ("boy_hao_neutral", VocalNote(f0=220.0, vowel="hao", lang="zh", emotion="neutral", harmonics=6, seed=11)),
        ("man_wo_neutral", VocalNote(f0=110.0, vowel="wo", lang="zh", emotion="neutral", harmonics=5, seed=12)),
    ]
    return samples


def write_vocal_demo(
    output_dir: str | Path,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    gap: float = 0.15,
) -> SfxResult:
    """把样本矩阵拼成一条串烧（样本间留静音间隔），并逐个落盘单音节 WAV。"""

    directory = Path(output_dir)
    samples = build_vocal_samples()
    gap_count = int(round(gap * sample_rate))
    mix: list[float] = []
    written = 0
    for name, note in samples:
        rendered = render_vocal(note, sample_rate=sample_rate)
        mix.extend(rendered)
        mix.extend([0.0] * gap_count)
        result = write_vocal_wav(note, directory / f"{name}.wav", sample_rate=sample_rate)
        if result.success:
            written += 1

    return _write_wav(mix, directory / "voice_demo.wav", sample_rate, written)
