"""运行时姿态与面部状态量。

把参考查看器里分散的头部、视线、眉眼、嘴型、腮红、耳尾和呼吸参数集中到一个可序列化状态，
后端在每帧把动作帧与表情预设合并进来，再求值到部件姿态。
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any, Callable

from .face import FaceMotionState

# (字段, 最小值, 最大值)
_BOUNDS: dict[str, tuple[float, float]] = {
    "head_x": (-1.0, 1.0),
    "head_y": (-1.0, 1.0),
    "head_z": (-1.0, 1.0),
    "eye_l": (0.0, 1.0),
    "eye_r": (0.0, 1.0),
    "gaze_x": (-1.0, 1.0),
    "gaze_y": (-1.0, 1.0),
    "brow": (-1.0, 1.0),
    "mouth": (0.0, 1.0),
    "blush": (0.0, 1.0),
    "ear_drop": (0.0, 1.0),
    "mouth_pout": (0.0, 1.0),
    "mouth_surp": (0.0, 1.0),
    "pupil_scale": (0.5, 1.5),
    "body_x": (-1.0, 1.0),
    "body_z": (-1.0, 1.0),
    "breath": (0.0, 1.0),
    "wind": (-1.2, 1.2),
    "tail_boost": (0.0, 1.0),
    "hop_y": (-1.0, 1.0),
    "chest_y": (-1.0, 1.0),
}

# 参考 ``rig.js`` 每字段的逼近速率（每秒指数 k）。头部/身体/眉/腮红/耳/瞳用基准速率，
# 视线、睁眼、张嘴、噘嘴/惊讶按参考分别加快；眨眼过程中睁眼追踪再提速以消除重影。
RATE_BASE = 9.0
RATE_GAZE = 14.0
RATE_EYE = 18.0
RATE_EYE_BLINK = 44.0
RATE_MOUTH = 18.0
RATE_POUT_SURP = RATE_BASE * 1.4

_DEFAULT_RATES: dict[str, float] = {
    "head_x": RATE_BASE,
    "head_y": RATE_BASE,
    "head_z": RATE_BASE,
    "body_x": RATE_BASE,
    "body_z": RATE_BASE,
    "brow": RATE_BASE,
    "blush": RATE_BASE,
    "ear_drop": RATE_BASE,
    "pupil_scale": RATE_BASE,
    "gaze_x": RATE_GAZE,
    "gaze_y": RATE_GAZE,
    "eye_l": RATE_EYE,
    "eye_r": RATE_EYE,
    "mouth": RATE_MOUTH,
    "mouth_pout": RATE_POUT_SURP,
    "mouth_surp": RATE_POUT_SURP,
    "breath": RATE_BASE,
    "wind": RATE_BASE,
    "tail_boost": RATE_BASE,
    "hop_y": RATE_BASE,
    "chest_y": RATE_BASE,
}

_FLOAT_FIELDS = tuple(_BOUNDS.keys())


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@dataclass
class RigRuntimeState:
    """一帧可动状态量。"""

    head_x: float = 0.0
    head_y: float = 0.0
    head_z: float = 0.0
    eye_l: float = 1.0
    eye_r: float = 1.0
    gaze_x: float = 0.0
    gaze_y: float = 0.0
    brow: float = 0.0
    mouth: float = 0.0
    blush: float = 0.0
    ear_drop: float = 0.0
    mouth_pout: float = 0.0
    mouth_surp: float = 0.0
    pupil_scale: float = 1.0
    body_x: float = 0.0
    body_z: float = 0.0
    breath: float = 0.0
    wind: float = 0.0
    tail_boost: float = 0.0
    hop_y: float = 0.0
    chest_y: float = 0.0
    mouth_shape: str = "neutral"
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.clamp_all()

    def clamp_all(self) -> None:
        for name, (low, high) in _BOUNDS.items():
            setattr(self, name, _clamp(float(getattr(self, name)), low, high))

    @classmethod
    def zero(cls) -> "RigRuntimeState":
        return cls()

    def lerp(self, other: "RigRuntimeState", t: float) -> "RigRuntimeState":
        """逐字段线性插值到另一个状态，``t`` 在 0~1。"""

        t = _clamp(t, 0.0, 1.0)
        merged = {}
        for name in _FLOAT_FIELDS:
            merged[name] = float(getattr(self, name)) + t * (float(getattr(other, name)) - float(getattr(self, name)))
        merged["mouth_shape"] = other.mouth_shape if t >= 0.5 else self.mouth_shape
        merged["meta"] = {**self.meta, **other.meta}
        return RigRuntimeState(**merged)

    def approach(self, target: "RigRuntimeState", dt: float, rates: dict[str, float] | None = None) -> None:
        """按指数速率向目标状态逼近，``rate = 1 - exp(-dt·k)``。

        对照参考查看器每帧的目标逼近：默认按 :data:`_DEFAULT_RATES` 分字段速率，
        ``rates`` 可覆盖；只平滑数值量，嘴型与 meta 取目标值。
        """

        dt = max(0.0, dt)
        merged = dict(_DEFAULT_RATES)
        if rates:
            merged.update(rates)
        for name in _FLOAT_FIELDS:
            k = float(merged.get(name, RATE_BASE))
            blend = 1.0 - math.exp(-dt * k)
            cur = float(getattr(self, name))
            setattr(self, name, cur + blend * (float(getattr(target, name)) - cur))
        self.mouth_shape = target.mouth_shape
        self.meta = {**self.meta, **target.meta}
        self.clamp_all()

    def apply_face(self, face: FaceMotionState, override: bool = True) -> None:
        """把一帧面部参数并入运行时状态。

        ``override=True`` 时动作帧非空值直接覆盖；映射规则与 `FaceMotionState` 字段一一对应。
        """

        if override:
            self.eye_l = face.eye_open_left
            self.eye_r = face.eye_open_right
            self.gaze_x = face.look_x
            self.gaze_y = face.look_y
            self.blush = face.blush
            self.mouth = face.mouth_open
            self.mouth_shape = face.mouth_shape
        else:
            self.eye_l = face.eye_open_left if face.eye_open_left < 1.0 else self.eye_l
            self.eye_r = face.eye_open_right if face.eye_open_right < 1.0 else self.eye_r
            self.gaze_x = face.look_x if face.look_x else self.gaze_x
            self.gaze_y = face.look_y if face.look_y else self.gaze_y
            self.blush = max(self.blush, face.blush)
            self.mouth = max(self.mouth, face.mouth_open)
            if face.mouth_shape != "neutral":
                self.mouth_shape = face.mouth_shape
        self.clamp_all()

    def to_face(self) -> FaceMotionState:
        """把运行时状态回写为面部动作参数。"""

        return FaceMotionState(
            eye_open_left=self.eye_l,
            eye_open_right=self.eye_r,
            mouth_shape=self.mouth_shape,
            mouth_open=self.mouth,
            look_x=self.gaze_x,
            look_y=self.gaze_y,
            blush=self.blush,
            brows="neutral",
            meta=self.meta,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            name: getattr(self, name) for name in _FLOAT_FIELDS
        } | {"mouth_shape": self.mouth_shape, "meta": self.meta}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RigRuntimeState":
        return cls(**{key: value for key, value in data.items() if key in cls.__dataclass_fields__})


@dataclass
class BlinkController:
    """眨眼状态机：闭快开慢，间隔可配。

    离线下可注入随机源以便复现测试；默认间隔偏长，避免静态立绘频繁眨眼。
    """

    close_duration: float = 0.08
    open_duration: float = 0.14
    min_interval: float = 2.6
    max_interval: float = 5.0
    next_delay: float = 2.0
    phase: str = "idle"  # idle / closing / opening
    phase_time: float = 0.0
    eye_open: float = 1.0
    _rng: Callable[[], float] = field(default_factory=lambda: random.random)

    def blink(self) -> None:
        if self.phase == "idle":
            self.phase = "closing"
            self.phase_time = 0.0

    def update(self, dt: float) -> float:
        dt = max(0.0, dt)
        if self.phase == "idle":
            self.next_delay -= dt
            if self.next_delay <= 0.0:
                self.blink()
            self.eye_open = 1.0
            return self.eye_open

        self.phase_time += dt
        if self.phase == "closing":
            progress = min(1.0, self.phase_time / self.close_duration)
            self.eye_open = 1.0 - progress
            if progress >= 1.0:
                self.phase = "opening"
                self.phase_time = 0.0
        else:
            progress = min(1.0, self.phase_time / self.open_duration)
            self.eye_open = progress
            if progress >= 1.0:
                self.phase = "idle"
                self.phase_time = 0.0
                span = self.max_interval - self.min_interval
                self.next_delay = self.min_interval + self._rng() * span
        return self.eye_open

    def to_dict(self) -> dict[str, Any]:
        return {
            "close_duration": self.close_duration,
            "open_duration": self.open_duration,
            "min_interval": self.min_interval,
            "max_interval": self.max_interval,
            "next_delay": self.next_delay,
            "phase": self.phase,
            "phase_time": self.phase_time,
            "eye_open": self.eye_open,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BlinkController":
        return cls(
            close_duration=float(data.get("close_duration", 0.08)),
            open_duration=float(data.get("open_duration", 0.14)),
            min_interval=float(data.get("min_interval", 2.6)),
            max_interval=float(data.get("max_interval", 5.0)),
            next_delay=float(data.get("next_delay", 2.0)),
            phase=data.get("phase", "idle"),
            phase_time=float(data.get("phase_time", 0.0)),
            eye_open=float(data.get("eye_open", 1.0)),
        )
