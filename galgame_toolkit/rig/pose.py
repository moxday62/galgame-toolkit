"""2D 部件骨骼姿态求值。

把静态绑定工程（`CharacterRig`）在某一动作、某一时刻的姿态求值为
可分层绘制的 `PartPose`：沿父子层级累积局部位移/旋转/缩放/透明度，
并对动作关键帧做线性插值。网格形变控制点不在本层处理。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .face import FaceMotionState
from .motion import MotionClip, MotionKeyframe
from .parts import CharacterRig, RigPart


@dataclass
class LocalPose:
    """部件相对父部件的局部姿态。"""

    offset: tuple[float, float] = (0.0, 0.0)
    rotation: float = 0.0
    scale: tuple[float, float] = (1.0, 1.0)
    opacity: int = 100
    face: FaceMotionState = field(default_factory=FaceMotionState)


@dataclass
class PartPose:
    """求值后的部件世界姿态，供渲染器分层绘制。"""

    part_id: str
    image_path: str | None
    position: tuple[float, float]
    rotation: float
    scale: tuple[float, float]
    opacity: int
    visible: bool
    face: FaceMotionState | None = None
    depth: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "part_id": self.part_id,
            "image_path": self.image_path,
            "position": list(self.position),
            "rotation": self.rotation,
            "scale": list(self.scale),
            "opacity": self.opacity,
            "visible": self.visible,
            "face": self.face.to_dict() if self.face else None,
            "depth": self.depth,
        }


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _lerp_face(a: FaceMotionState, b: FaceMotionState, t: float) -> FaceMotionState:
    mouth_shape = a.mouth_shape if t < 0.5 else b.mouth_shape
    brows = a.brows if t < 0.5 else b.brows
    return FaceMotionState(
        eye_open_left=_lerp(a.eye_open_left, b.eye_open_left, t),
        eye_open_right=_lerp(a.eye_open_right, b.eye_open_right, t),
        mouth_shape=mouth_shape,
        mouth_open=_lerp(a.mouth_open, b.mouth_open, t),
        look_x=_lerp(a.look_x, b.look_x, t),
        look_y=_lerp(a.look_y, b.look_y, t),
        blush=_lerp(a.blush, b.blush, t),
        brows=brows,
        meta={**a.meta, **b.meta},
    )


def _rotate_scale(
    offset: tuple[float, float],
    rotation_deg: float,
    scale: tuple[float, float],
) -> tuple[float, float]:
    ox, oy = offset
    sx, sy = scale
    theta = math.radians(rotation_deg)
    cos, sin = math.cos(theta), math.sin(theta)
    return (ox * sx * cos - oy * sy * sin, ox * sx * sin + oy * sy * cos)


def _clamp_opacity(value: float) -> int:
    return max(0, min(100, round(value)))


class SkeletonEvaluator:
    """按父子层级求值整具骨骼的当前姿态。"""

    def __init__(self, rig: CharacterRig):
        self.rig = rig
        self._by_id: dict[str, RigPart] = {part.part_id: part for part in rig.parts}

    def evaluate(self, clip: MotionClip | None, time: float) -> list[PartPose]:
        frames = clip.frames if clip is not None else []
        local_poses: dict[str, LocalPose] = {
            part.part_id: self._local_pose(part, frames, time) for part in self.rig.parts
        }
        world_cache: dict[str, _WorldPose] = {}
        poses: list[PartPose] = []
        for depth, part in enumerate(self.rig.parts):
            world = self._world_pose(part, local_poses, world_cache)
            poses.append(
                PartPose(
                    part_id=part.part_id,
                    image_path=part.image_path,
                    position=world.position,
                    rotation=world.rotation,
                    scale=world.scale,
                    opacity=world.opacity,
                    visible=part.visible and world.opacity > 0,
                    face=world.face,
                    depth=depth,
                )
            )
        return poses

    def _local_pose(
        self,
        part: RigPart,
        frames: list[MotionKeyframe],
        time: float,
    ) -> LocalPose:
        track = [frame for frame in frames if frame.part_id == part.part_id]
        if not track:
            track = [frame for frame in frames if frame.part_id is None]
        if not track:
            return LocalPose(
                offset=part.position,
                rotation=part.rotation,
                scale=(1.0, 1.0),
                opacity=part.opacity,
                face=FaceMotionState(),
            )

        if time <= track[0].time:
            return self._local_from_frame(part, track[0])
        if time >= track[-1].time:
            return self._local_from_frame(part, track[-1])

        index = 0
        for i in range(len(track) - 1):
            if track[i].time <= time < track[i + 1].time:
                index = i
                break
        first, second = track[index], track[index + 1]
        span = second.time - first.time
        t = 0.0 if span <= 0 else (time - first.time) / span
        return self._interpolate_frames(part, first, second, t)

    @staticmethod
    def _local_from_frame(part: RigPart, frame: MotionKeyframe) -> LocalPose:
        return LocalPose(
            offset=frame.offset,
            rotation=frame.rotation,
            scale=frame.scale,
            opacity=frame.opacity,
            face=frame.face,
        )

    @staticmethod
    def _interpolate_frames(
        part: RigPart,
        first: MotionKeyframe,
        second: MotionKeyframe,
        t: float,
    ) -> LocalPose:
        return LocalPose(
            offset=(_lerp(first.offset[0], second.offset[0], t), _lerp(first.offset[1], second.offset[1], t)),
            rotation=_lerp(first.rotation, second.rotation, t),
            scale=(_lerp(first.scale[0], second.scale[0], t), _lerp(first.scale[1], second.scale[1], t)),
            opacity=_clamp_opacity(_lerp(first.opacity, second.opacity, t)),
            face=_lerp_face(first.face, second.face, t),
        )

    def _world_pose(
        self,
        part: RigPart,
        local_poses: dict[str, LocalPose],
        cache: dict[str, _WorldPose],
    ) -> "_WorldPose":
        if part.part_id in cache:
            return cache[part.part_id]

        local = local_poses[part.part_id]
        parent = self._by_id.get(part.parent_id) if part.parent_id else None
        if parent is None:
            world = _WorldPose(
                position=local.offset,
                rotation=local.rotation,
                scale=local.scale,
                opacity=local.opacity,
                face=local.face,
            )
        else:
            parent_world = self._world_pose(parent, local_poses, cache)
            rotated = _rotate_scale(local.offset, parent_world.rotation, parent_world.scale)
            world = _WorldPose(
                position=(parent_world.position[0] + rotated[0], parent_world.position[1] + rotated[1]),
                rotation=parent_world.rotation + local.rotation,
                scale=(parent_world.scale[0] * local.scale[0], parent_world.scale[1] * local.scale[1]),
                opacity=_clamp_opacity(parent_world.opacity * local.opacity / 100),
                face=local.face,
            )
        cache[part.part_id] = world
        return world


@dataclass
class _WorldPose:
    position: tuple[float, float]
    rotation: float
    scale: tuple[float, float]
    opacity: int
    face: FaceMotionState
