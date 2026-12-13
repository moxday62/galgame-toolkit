"""角色渲染后端抽象。

核心引擎只输出 RenderCharacter 状态；具体后端负责加载模型、应用参数和绘制。
这样静态 PNG、Live2D、RuiC/Avatar、Spine 等后端可以独立替换。
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any

from ..rig import CharacterRig, MotionPlayer, PartPose
from ..rig.expressions import SPRING_PRESETS, expression_to_state
from ..rig.face import FaceMotionState
from ..rig.life_motion import idle_drift, spring_impulses, spring_targets, thinking_drift
from ..rig.motion_presets import LOOP_MOTIONS, MOTION_DURATION, motion_targets
from ..rig.physics import RigSpringSet
from ..rig.state import (
    RATE_EYE,
    RATE_EYE_BLINK,
    BlinkController,
    RigRuntimeState,
)
from .scene import RenderCharacter

logger = logging.getLogger(__name__)


class CharacterBackend(ABC):
    """角色后端接口。"""

    backend_name: str = "abstract"

    @abstractmethod
    def load_model(self, character_id: str, rig: Any | None = None) -> None:
        """加载角色模型或绑定工程。"""
        raise NotImplementedError

    @abstractmethod
    def apply_state(self, character: RenderCharacter) -> None:
        """把角色状态应用到当前模型。"""
        raise NotImplementedError

    @abstractmethod
    def render(self, target: Any) -> None:
        """绘制到具体后端目标上。"""
        raise NotImplementedError

    def unload(self, character_id: str) -> None:
        """释放模型资源，默认无操作。"""
        return None


class StaticSpriteBackend(CharacterBackend):
    """静态差分立绘后端。

    只记录当前角色和图片路径；真实贴图由渲染器缓存层完成。
    """

    backend_name = "static_sprite"

    def __init__(self):
        self.models: dict[str, RenderCharacter] = {}

    def load_model(self, character_id: str, rig: Any | None = None) -> None:
        self.models.setdefault(
            character_id,
            RenderCharacter(character_id=character_id),
        )

    def apply_state(self, character: RenderCharacter) -> None:
        self.models[character.character_id] = character

    def render(self, target: Any) -> None:
        return None

    def unload(self, character_id: str) -> None:
        self.models.pop(character_id, None)

    def active_characters(self) -> list[RenderCharacter]:
        return list(self.models.values())


class Rig2DBackend(CharacterBackend):
    """纯 Python 2D 部件骨骼后端。

    为每个角色绑定一个 `MotionPlayer`：加载绑定工程、按表情/服装状态
    切换动作、求值部件世界姿态。分层绘制由具体渲染器消费 `poses()` 完成；
    网格控制点形变不在本后端范围内。
    """

    backend_name = "rig2d"

    def __init__(self, resolver: Any | None = None):
        self._resolver = resolver
        self._players: dict[str, MotionPlayer] = {}
        self._states: dict[str, RenderCharacter] = {}
        self._presets: dict[str, dict[str, Any] | None] = {}
        self._runtime: dict[str, RigRuntimeState] = {}
        self._blink: dict[str, BlinkController] = {}
        self._springs: dict[str, RigSpringSet] = {}
        self._sim_time: dict[str, float] = {}
        self._prev: dict[str, dict[str, float]] = {}
        self._expr: dict[str, str] = {}
        self._mouth_warnings: set[tuple[str, str]] = set()

    def load_model(self, character_id: str, rig: Any | None = None) -> None:
        if rig is None:
            return
        if isinstance(rig, dict):
            rig = CharacterRig.from_dict(rig)
        self._players[character_id] = MotionPlayer(rig)
        self._states.setdefault(character_id, RenderCharacter(character_id=character_id))
        self._runtime.setdefault(character_id, RigRuntimeState.zero())
        self._blink.setdefault(character_id, BlinkController())
        self._springs.setdefault(character_id, RigSpringSet())
        self._sim_time.setdefault(character_id, 0.0)
        self._prev.setdefault(character_id, {})
        self._expr.setdefault(character_id, "neutral")

    def apply_state(self, character: RenderCharacter) -> None:
        self._states[character.character_id] = character
        self._presets[character.character_id] = self._resolve_preset(character)
        self._expr[character.character_id] = character.expression
        runtime = self._runtime.setdefault(character.character_id, RigRuntimeState.zero())
        self._apply_extra_state(runtime, character.extra)
        player = self._players.get(character.character_id)
        if player is None:
            return
        motions = player.available_motions()
        if character.expression in motions:
            player.play(character.expression)
        elif player.playing:
            player.stop()

    def tick(self, delta: float) -> None:
        """推进所有角色的动作时钟、眨眼状态机、头部姿态派生、动作曲线与弹簧物理。"""
        for player in self._players.values():
            player.update(delta)
        for blink in self._blink.values():
            blink.update(delta)
        for character_id, player in self._players.items():
            runtime = self._runtime.get(character_id)
            if runtime is None:
                continue
            self._tick_runtime(character_id, player, runtime, delta)

    def _tick_runtime(self, character_id: str, player: MotionPlayer, runtime: RigRuntimeState, delta: float) -> None:
        sim_time = self._sim_time.get(character_id, 0.0) + max(0.0, delta)
        self._sim_time[character_id] = sim_time
        expr = self._expr.get(character_id, "neutral")

        base = expression_to_state(expr) or RigRuntimeState.zero()
        preset = self._presets.get(character_id)
        if preset and preset.get("face"):
            self._apply_preset_face(base, preset["face"])

        # 动作帧头部姿态先派生到运行时，作为头部基础量，再叠加动作增量与待机漂移。
        self._derive_head_state(player.rig, player.pose(), runtime)

        targets = self._motion_targets(player)
        idle = idle_drift(sim_time)
        think = thinking_drift(sim_time) if expr == "thinking" else {"gaze_x": 0.0, "gaze_y": 0.0, "ahoge": 0.0}

        target = RigRuntimeState.zero()
        target.eye_l = base.eye_l
        target.eye_r = base.eye_r
        target.gaze_x = base.gaze_x + think["gaze_x"]
        target.gaze_y = base.gaze_y + think["gaze_y"]
        target.brow = base.brow
        target.blush = base.blush
        target.ear_drop = base.ear_drop
        target.mouth_pout = base.mouth_pout
        target.mouth_surp = base.mouth_surp
        target.pupil_scale = base.pupil_scale
        target.head_x = runtime.head_x + idle["head_x"] + targets.get("head_x", 0.0)
        target.head_y = runtime.head_y + idle["head_y"] + targets.get("head_y", 0.0)
        target.head_z = runtime.head_z + idle["head_z"] + targets.get("head_z", 0.0)
        # 身体滞后跟随头部（参考 bodyX = headX*0.16，bodyZ = headZ*0.22）。
        target.body_x = targets.get("body_x", 0.0) + target.head_x * 0.16
        target.body_z = targets.get("body_z", 0.0) + target.head_z * 0.22
        target.mouth = max(base.mouth, targets.get("mouth", 0.0))
        target.wind = base.wind + targets.get("wind", 0.0)
        target.tail_boost = targets.get("tail_boost", 0.0)
        target.hop_y = targets.get("hop_y", 0.0)
        target.chest_y = targets.get("chest_y", 0.0)
        target.breath = idle["breath"]
        target.mouth_shape = targets.get("mouth_shape", base.mouth_shape)
        target.meta = {**base.meta, "think_ahoge": think["ahoge"]}

        blink = self._blink.get(character_id)
        eye_k = RATE_EYE_BLINK if blink is not None and blink.phase != "idle" else RATE_EYE
        runtime.approach(target, delta, rates={"eye_l": eye_k, "eye_r": eye_k})

        self._step_springs(character_id, player, runtime, sim_time, think["ahoge"])

        # 眨眼乘到睁眼度；wink 右眼按参考不被自动眨眼闭合。
        if blink is not None:
            runtime.eye_l = min(runtime.eye_l, blink.eye_open)
            if expr != "wink":
                runtime.eye_r = min(runtime.eye_r, blink.eye_open)
        runtime.clamp_all()

    # FaceMotionState 字段 → 运行时状态字段映射。
    _PRESET_FACE_MAP: dict[str, str] = {
        "eye_open_left": "eye_l",
        "eye_open_right": "eye_r",
        "look_x": "gaze_x",
        "look_y": "gaze_y",
        "blush": "blush",
        "mouth_open": "mouth",
    }

    def _apply_preset_face(self, base: RigRuntimeState, face: dict[str, Any]) -> None:
        """把外部角色表情预设的面部字段并入基础状态；嘴型字符串单独写入。"""

        for face_key, state_key in self._PRESET_FACE_MAP.items():
            if face_key in face:
                setattr(base, state_key, face[face_key])
        if face.get("mouth_shape"):
            base.mouth_shape = face["mouth_shape"]

    def _motion_targets(self, player: MotionPlayer) -> dict[str, float]:
        """取当前动作帧的增量目标；单次动作到时自动停止。"""

        if not player.playing or player.current_motion_id is None:
            return {}
        motion_id = player.current_motion_id
        elapsed = player.time
        if motion_id not in LOOP_MOTIONS and elapsed >= MOTION_DURATION.get(motion_id, float("inf")):
            player.stop()
            return {}
        return motion_targets(motion_id, elapsed)

    def _step_springs(
        self,
        character_id: str,
        player: MotionPlayer,
        runtime: RigRuntimeState,
        sim_time: float,
        think_ahoge: float,
    ) -> None:
        springs = self._springs[character_id]
        for part in player.rig.parts:
            self._ensure_spring(springs, part)
        segments = list(springs.springs.keys())
        targets = spring_targets(runtime, sim_time, think_ahoge, segments)
        # 未被标准段表覆盖的自定义弹簧段，回退到头部滚转目标，保持滞后跟随。
        for seg in segments:
            targets.setdefault(seg, runtime.head_z)
        prev = self._prev.get(character_id, {})
        impulses = spring_impulses(prev, runtime, 1.0 / 60.0, segments)
        springs.step(targets, 1.0 / 60.0, impulses)
        self._prev[character_id] = {
            "head_x": runtime.head_x,
            "head_y": runtime.head_y,
            "head_z": runtime.head_z,
            "body_x": runtime.body_x,
            "hop_y": runtime.hop_y,
            "chest_y": runtime.chest_y,
        }

    def render(self, target: Any) -> None:
        return None

    def unload(self, character_id: str) -> None:
        self._players.pop(character_id, None)
        self._states.pop(character_id, None)
        self._presets.pop(character_id, None)
        self._runtime.pop(character_id, None)
        self._blink.pop(character_id, None)
        self._springs.pop(character_id, None)
        self._sim_time.pop(character_id, None)
        self._prev.pop(character_id, None)
        self._expr.pop(character_id, None)

    def active_characters(self) -> list[RenderCharacter]:
        return list(self._states.values())

    def poses(self, character_id: str) -> list[PartPose]:
        player = self._players.get(character_id)
        if player is None:
            return []
        character = self._states.get(character_id)
        transparency = character.transparency if character else 100
        outfit = character.outfit if character else None
        rig = player.rig

        runtime = self._runtime.get(character_id)

        poses: list[PartPose] = []
        for pose in player.pose():
            part = self._safe_part(rig, pose.part_id)
            variants = (part.meta or {}).get("variants", {}) if part else {}
            relative = variants.get(outfit) or pose.image_path
            pose.image_path = self._resolve_part_image(character_id, relative)
            pose.opacity = max(0, min(100, round(pose.opacity * transparency / 100)))
            pose.position = self._spring_offset(character_id, part, pose.position)
            pose.position = self._gaze_offset(part, runtime, pose.position)
            if runtime is not None:
                pose.face = runtime.to_face()
            poses.append(pose)

        if runtime is not None:
            self._derive_head_state(rig, poses, runtime)
        self._apply_linked_visibility(rig, poses, runtime)
        return poses

    @staticmethod
    def _safe_part(rig: Any, part_id: str) -> Any:
        try:
            return rig.part(part_id)
        except KeyError:
            return None

    def player(self, character_id: str) -> MotionPlayer | None:
        return self._players.get(character_id)

    def play_motion(self, character_id: str, motion_id: str) -> bool:
        """对外动作入口：让指定角色播放内置参数曲线动作或工程动作。

        内置动作（nod/tilt/talk/breeze/bounce/tailwag）无需工程预置 MotionClip；
        动作不存在时返回 False，不抛异常打断编排。
        """

        player = self._players.get(character_id)
        if player is None:
            return False
        try:
            player.play(motion_id)
        except KeyError:
            return False
        self._states.setdefault(character_id, RenderCharacter(character_id=character_id))
        return True

    def runtime(self, character_id: str) -> RigRuntimeState | None:
        """读取某角色当前运行时状态（只读观察用）。"""
        return self._runtime.get(character_id)

    def _derive_head_state(self, rig: Any, poses: list[PartPose], runtime: RigRuntimeState) -> None:
        """从头部部件的当前姿态派生运行时头部位姿量，供弹簧与视线复用。

        滚转以 12° 为满量程归一化（满量程角可在工程层按角色调整）；位移以 120px 归一化。
        """

        for pose in poses:
            part = self._safe_part(rig, pose.part_id)
            if part is None or part.part_kind != "head":
                continue
            runtime.head_z = max(-1.0, min(1.0, pose.rotation / 12.0))
            runtime.head_x = max(-1.0, min(1.0, pose.position[0] / 120.0))
            runtime.head_y = max(-1.0, min(1.0, pose.position[1] / 120.0))
            break

    def _apply_extra_state(self, runtime: RigRuntimeState, extra: dict[str, Any]) -> None:
        for name in runtime.to_dict():
            if name in extra:
                setattr(runtime, name, extra[name])
        # 嘴型字符串映射到对应驱动量：张嘴/噘嘴/惊讶互斥叠加。
        shape = extra.get("mouth_shape")
        if shape in {"open", "A", "I", "O", "U", "E", "half_A"}:
            runtime.mouth = 1.0
        elif shape == "pout":
            runtime.mouth_pout = 1.0
        elif shape in {"surprised", "surp"}:
            runtime.mouth_surp = 1.0
        runtime.clamp_all()

    def _spring_offset(
        self,
        character_id: str,
        part: Any,
        position: tuple[float, float],
    ) -> tuple[float, float]:
        """按部件弹簧配置叠加滞后位移。

        弹簧段值为无量纲量，``scale_x/scale_y`` 是乘到画布宽/高上的 UV 系数
        （对齐参考查看器 ``*0.08`` 水平、``*0.10`` 垂直）；垂直段（段名以 ``_y``
        结尾）走 y 轴，屏幕坐标 y 向下，上抬取负。
        """

        springs = self._springs.get(character_id)
        if springs is None or part is None:
            return position
        spring = self._ensure_spring(springs, part)
        if spring is None:
            return position
        config = self._spring_config(part) or {}
        segment = str(config.get("segment", part.part_id))
        rig = self._players.get(character_id)
        canvas = rig.rig.canvas_size if rig is not None else None
        cw, ch = (float(canvas[0]), float(canvas[1])) if canvas else (512.0, 768.0)
        scale_x = float(config.get("scale_x", config.get("scale", 0.08)))
        scale_y = float(config.get("scale_y", config.get("scale", 0.10)))

        if segment.endswith("_y"):
            dx, dy = 0.0, -spring.y * scale_y * ch
        else:
            dx, dy = spring.x * scale_x * cw, 0.0
        return (position[0] + dx, position[1] + dy)

    @staticmethod
    def _gaze_offset(
        part: Any,
        runtime: RigRuntimeState | None,
        position: tuple[float, float],
    ) -> tuple[float, float]:
        """虹膜层随视线平移；参考按虹膜半径比例缩放，缺半径时用占位偏移。"""

        if part is None or runtime is None:
            return position
        if "iris" not in part.part_id.lower():
            return position
        meta = part.meta or {}
        rx = float(meta.get("iris_rx", 12.0))
        ry = float(meta.get("iris_ry", 12.0))
        dx = runtime.gaze_x * rx * 0.35
        dy = runtime.gaze_y * ry * 0.35
        return (position[0] + dx, position[1] + dy)

    @staticmethod
    def _spring_config(part: Any) -> dict[str, Any] | None:
        return (part.meta or {}).get("spring") if part else None

    def _ensure_spring(self, springs: RigSpringSet, part: Any) -> Any:
        """按部件弹簧配置注册（或取回）对应弹簧段。

        部件 meta 未显式给刚度/阻尼/缩放时，回退到 ``SPRING_PRESETS`` 里该段的
        标定值；段名在标定表中缺失才用默认弹簧参数。
        """

        config = self._spring_config(part)
        if not config:
            return None
        segment = config.get("segment", part.part_id)
        preset = SPRING_PRESETS.get(segment, {})
        return springs.ensure(
            segment,
            stiffness=float(config.get("stiffness", preset.get("stiffness", 120.0))),
            damping=float(config.get("damping", preset.get("damping", 12.0))),
        )

    def _apply_linked_visibility(
        self,
        rig: Any,
        poses: list[PartPose],
        runtime: RigRuntimeState | None,
    ) -> None:
        """按眼/嘴状态给主层与差分层分配平滑权重，避免双重轮廓。

        对照参考查看器的层权重选择：
        - 眼：``eyeOpen = clamp(eye/0.75)``，sclera/iris/lid/lash 乘 eyeOpen，
          closed 层乘 ``eyeClosed = 1 - eyeOpen``；
        - 嘴：张嘴 wO、噘嘴 wP、惊讶 wS 按参考抑制关系分配，闭嘴层取剩余权重。
        """

        by_id = {pose.part_id: pose for pose in poses}
        if runtime is None:
            return
        for part in rig.parts:
            if not part.linked_ids:
                continue
            weights: dict[str, float] = {lid: 0.0 for lid in part.linked_ids}

            if part.part_kind == "mouth":
                w_open = min(1.0, runtime.mouth / 0.5)
                w_pout = min(1.0, runtime.mouth_pout / 0.7) * (1.0 - w_open)
                w_surp = min(1.0, runtime.mouth_surp / 0.7) * (1.0 - max(w_open, w_pout))
                w_closed = 1.0 - max(w_open, w_pout, w_surp)
                for lid in part.linked_ids:
                    if "open" in lid:
                        weights[lid] = w_open
                    elif "pout" in lid:
                        weights[lid] = w_pout
                    elif "surprised" in lid or "surp" in lid:
                        weights[lid] = w_surp
                self._apply_weights(by_id, part.part_id, w_closed, weights)
                if max(w_open, w_pout, w_surp) > 0.0 and not any(weights.values()):
                    self._warn_mouth_fallback(part, runtime)
            elif part.part_kind == "eye":
                eye = self._eye_value(part, runtime)
                close = self._close_strength(eye)
                for lid in part.linked_ids:
                    lid_low = lid.lower()
                    if "closed" in lid_low:
                        # 闭眼弧线/闭合线：随闭眼强度显隐。
                        weights[lid] = close
                    elif "lid" in lid_low:
                        # 上眼睑皮肤基底：始终保留，不随半闭整体变淡；
                        # 下落覆盖由 _apply_lid_drop 按闭眼强度处理。
                        weights[lid] = 1.0
                    else:
                        # 眼白 / 虹膜 / 睫毛：被眼皮遮住的部分随闭眼减少。
                        weights[lid] = 1.0 - close
                self._apply_weights(by_id, part.part_id, 1.0 - close, weights)
                self._apply_lid_drop(by_id, part.linked_ids, close)

    @staticmethod
    def _apply_weights(
        by_id: dict[str, PartPose],
        main_id: str,
        main_weight: float,
        weights: dict[str, float],
    ) -> None:
        main = by_id.get(main_id)
        if main is not None:
            main.opacity = max(0, min(100, round(100 * main_weight)))
            main.visible = main.opacity > 0
        for lid, weight in weights.items():
            target = by_id.get(lid)
            if target is None:
                continue
            target.opacity = max(0, min(100, round(100 * weight)))
            target.visible = target.opacity > 0

    def _apply_lid_drop(
        self,
        by_id: dict[str, PartPose],
        linked_ids: list[str],
        close: float,
    ) -> None:
        """上眼睑皮肤层按闭眼强度向下覆盖，模拟眼皮下落而非整眼淡出。"""

        if close <= 0.0:
            return
        drop = close * 0.06 * 768.0
        for lid in linked_ids:
            if "lid" not in lid.lower():
                continue
            pose = by_id.get(lid)
            if pose is None:
                continue
            x, y = pose.position
            pose.position = (x, y + drop)

    @staticmethod
    def _eye_value(part: Any, runtime: RigRuntimeState) -> float:
        """按部件 id 取对应单眼睁度；无法区分左右时退回双眼联动。"""

        pid = part.part_id.lower()
        if "right" in pid or pid.endswith("_r") or pid.startswith("r_"):
            return runtime.eye_r
        if "left" in pid or pid.endswith("_l") or pid.startswith("l_"):
            return runtime.eye_l
        return min(runtime.eye_l, runtime.eye_r)

    @staticmethod
    def _close_strength(eye: float) -> float:
        """单眼睁度映射到闭眼强度 0~1。

        对齐参考查看器 ``eyeClosed = 1 - eye/0.75``：睁度 ≥0.75 不闭，
        睁度 0 全闭；0.35 的半闭态给出约 0.53 的闭眼强度，而非直接记 0。
        """

        return max(0.0, min(1.0, 1.0 - eye / 0.75))

    def _warn_mouth_fallback(self, part: Any, runtime: RigRuntimeState) -> None:
        """嘴型缺少对应差分层时记一次告警，避免静默退回闭嘴层。"""

        key = (part.part_id, runtime.mouth_shape)
        if key in self._mouth_warnings:
            return
        self._mouth_warnings.add(key)
        logger.warning(
            "嘴部部件 %s 缺少嘴型 '%s' 对应差分层，退回闭嘴层；已有差分: %s",
            part.part_id,
            runtime.mouth_shape,
            part.linked_ids,
        )

    def _resolve_preset(self, character: RenderCharacter) -> dict[str, Any] | None:
        if self._resolver is None:
            return None
        return self._resolver.expression_preset(character.character_id, character.expression)

    def _resolve_part_image(self, character_id: str, relative: str | None) -> str | None:
        if self._resolver is None:
            return relative
        resolved = self._resolver.part_image(character_id, relative)
        return str(resolved) if resolved is not None else relative
