"""2D 骨骼动作播放器：维护动作时钟、循环/回绕与动作切换，输出当前姿态。"""

from __future__ import annotations

from dataclasses import dataclass

from .motion import MotionClip
from .motion_presets import MOTION_IDS
from .parts import CharacterRig
from .pose import PartPose, SkeletonEvaluator


@dataclass
class PlayerState:
    motion_id: str | None
    time: float
    playing: bool
    loop: bool


class MotionPlayer:
    """绑定一具骨骼，在时间轴上推进动作并求值部件姿态。"""

    def __init__(self, rig: CharacterRig):
        self.rig = rig
        self.evaluator = SkeletonEvaluator(rig)
        self.current_clip: MotionClip | None = None
        self.current_motion_id: str | None = None
        self.time: float = 0.0
        self.playing: bool = False

    def available_motions(self) -> list[str]:
        """工程内 MotionClip 动作与内置参数曲线动作的并集。"""

        return list(dict.fromkeys([*self.rig.animations.keys(), *MOTION_IDS]))

    def play(self, motion_id: str) -> None:
        # 内置参数曲线动作（nod/tilt/talk/breeze/bounce/tailwag）只依赖当前动作 id
        # 与时钟，不需要工程里预置同名 MotionClip；其余动作仍走旧 MotionClip 校验。
        if motion_id in MOTION_IDS:
            self.current_clip = None
            self.current_motion_id = motion_id
            self.time = 0.0
            self.playing = True
            return
        if motion_id not in self.rig.animations:
            raise KeyError(f"动作不存在: {motion_id}")
        self.current_clip = MotionClip.from_dict(self.rig.animations[motion_id])
        self.current_motion_id = motion_id
        self.time = 0.0
        self.playing = True

    def stop(self) -> None:
        self.playing = False
        self.current_clip = None
        self.current_motion_id = None
        self.time = 0.0

    def update(self, delta: float) -> None:
        if not self.playing:
            return
        self.time += delta
        if self.current_clip is None:
            # 纯参数曲线动作：时钟由后端按动作时长/循环策略收尾，这里不做回绕。
            return
        duration = self.current_clip.duration
        if self.current_clip.loop:
            if duration > 0:
                self.time %= duration
        elif duration > 0 and self.time >= duration:
            self.time = duration

    def pose(self) -> list[PartPose]:
        # 无 MotionClip 时求值器仍按部件默认姿态产出全部部件；参数曲线动作的
        # 增量由后端 _motion_targets 并入运行时，不依赖关键帧。
        return self.evaluator.evaluate(self.current_clip, self.time)

    def state(self) -> PlayerState:
        return PlayerState(
            motion_id=self.current_motion_id,
            time=self.time,
            playing=self.playing,
            loop=self.current_clip.loop if self.current_clip else False,
        )
