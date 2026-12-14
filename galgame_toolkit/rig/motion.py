"""动作参数与时间轴描述。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .face import FaceMotionState


@dataclass
class MotionKeyframe:
    """动作关键帧。

    ``part_id`` 指定该帧驱动的部件；为 ``None`` 时视为通用轨道，作用于所有未设专属轨道的部件。
    """

    time: float
    face: FaceMotionState = field(default_factory=FaceMotionState)
    rotation: float = 0.0
    offset: tuple[float, float] = (0.0, 0.0)
    scale: tuple[float, float] = (1.0, 1.0)
    opacity: int = 100
    part_id: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "time": self.time,
            "face": self.face.to_dict(),
            "rotation": self.rotation,
            "offset": list(self.offset),
            "scale": list(self.scale),
            "opacity": self.opacity,
            "part_id": self.part_id,
            "meta": self.meta,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MotionKeyframe":
        face = FaceMotionState(**data.get("face", {}))
        raw_scale = data.get("scale", 1.0)
        if isinstance(raw_scale, (list, tuple)):
            scale = tuple(raw_scale)
        else:
            scale = (raw_scale, raw_scale)
        raw_offset = data.get("offset", (0.0, 0.0))
        return cls(
            time=data.get("time", 0.0),
            face=face,
            rotation=data.get("rotation", 0.0),
            offset=tuple(raw_offset),
            scale=scale,
            opacity=data.get("opacity", 100),
            part_id=data.get("part_id"),
            meta=data.get("meta", {}),
        )


@dataclass
class MotionClip:
    """一段可循环动作。"""

    motion_id: str
    label: str
    loop: bool = False
    duration: float = 0.0
    frames: list[MotionKeyframe] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # 直接构造时 duration 缺省为 0：若已带帧，自动以末帧时间补齐，
        # 避免把"未填时长"误当成循环时长 0。
        if self.duration <= 0 and self.frames:
            self.duration = max(f.time for f in self.frames)

    def add_frame(self, frame: MotionKeyframe) -> None:
        self.frames.append(frame)
        self.frames.sort(key=lambda item: item.time)
        self.duration = max(item.time for item in self.frames) if self.frames else self.duration

    def validate(self) -> list[str]:
        errors: list[str] = []
        if self.duration < 0:
            errors.append("动作时长不能为负")
        prev_time: float | None = None
        for index, frame in enumerate(self.frames):
            if frame.time < 0:
                errors.append(f"关键帧 {index} 时间不能为负")
            if prev_time is not None:
                if frame.time < prev_time:
                    errors.append(f"关键帧 {index} 时间逆序（{prev_time}s → {frame.time}s）")
                elif frame.time == prev_time:
                    errors.append(f"关键帧 {index - 1} 与 {index} 时间相同（{frame.time}s）")
            if not 0 <= frame.opacity <= 100:
                errors.append(f"关键帧 {index} 透明度必须在 0~100")
            if len(frame.scale) != 2 or any(not value > 0 for value in frame.scale):
                errors.append(f"关键帧 {index} 缩放分量必须为正数")
            prev_time = frame.time
            errors.extend([f"动作 {self.motion_id}: {item}" for item in frame.face.validate()])
        return errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "motion_id": self.motion_id,
            "label": self.label,
            "loop": self.loop,
            "duration": self.duration,
            "frames": [frame.to_dict() for frame in self.frames],
            "meta": self.meta,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MotionClip":
        frames = [MotionKeyframe.from_dict(frame) for frame in data.get("frames", [])]
        return cls(
            motion_id=data.get("motion_id", ""),
            label=data.get("label", ""),
            loop=bool(data.get("loop", False)),
            duration=float(data.get("duration", 0.0)),
            frames=frames,
            meta=data.get("meta", {}),
        )
