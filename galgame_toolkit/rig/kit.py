"""角色 kit 口径与离线校验（对照 PixelCore ``references/characters.md``）。

本模块把 figure kit 的可复用规则结构化为纯 Python 模型与度量，不绑定
Live2D/RuiC/Spine 或具体渲染后端，也不内置 WebGL2：

- **视图**：标准转面表（正面 / 四分之三 / 侧面 / 背面…）与多视图一致性口径；
- **步态**：走/跑的站位占比、半步幅、起伏、抬脚、摆臂、前倾与步速区间，
  以及步态相位；
- **接触阴影**：落地软阴影宽度、随离地高度收缩淡化、不爬墙的口径；
- **尺寸/头身比**：身高下限、头占比下限与特写画幅口径；
- **逐 tick 不跳变**：包围盒宽/高变化、视线位移、最长静止帧的带宽度量；
- **循环无缝**：循环片段首末帧姿态一致性校验。

阈值来自 PixelCore 规则区间（§1 尺寸、§5 运动数值、§13 no-pop、§18 软阴影、
§19 视图），属于参考口径；工程层可按题材覆盖。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

from .motion import MotionClip

# ---------------------------------------------------------------------------
# 视图口径（§19）
# ---------------------------------------------------------------------------

VIEW_FRONT = "front"
VIEW_THREE_QUARTER = "three_quarter"
VIEW_SIDE = "side"
VIEW_THREE_QUARTER_BACK = "three_quarter_back"
VIEW_BACK = "back"
VIEW_SIDE_LEFT = "side_left"
VIEW_THREE_QUARTER_LEFT = "three_quarter_left"
VIEW_THREE_QUARTER_BACK_LEFT = "three_quarter_back_left"

#: 标准转面表：列数 n -> 视图标签序列。4 为正/侧四分之三/侧/背；5 加后侧四分之三；8 全周。
STANDARD_VIEW_SETS: dict[int, tuple[str, ...]] = {
    4: (VIEW_FRONT, VIEW_THREE_QUARTER, VIEW_SIDE, VIEW_BACK),
    5: (VIEW_FRONT, VIEW_THREE_QUARTER, VIEW_SIDE, VIEW_THREE_QUARTER_BACK, VIEW_BACK),
    8: (
        VIEW_FRONT,
        VIEW_THREE_QUARTER,
        VIEW_SIDE,
        VIEW_THREE_QUARTER_BACK,
        VIEW_BACK,
        VIEW_THREE_QUARTER_BACK_LEFT,
        VIEW_SIDE_LEFT,
        VIEW_THREE_QUARTER_LEFT,
    ),
}


def standard_views(count: int) -> tuple[str, ...]:
    """返回标准转面表视图标签；仅支持 4 / 5 / 8 列。"""

    if count not in STANDARD_VIEW_SETS:
        raise ValueError(f"标准视图列数仅支持 4/5/8，得到 {count}")
    return STANDARD_VIEW_SETS[count]


@dataclass(frozen=True)
class ViewSpec:
    """单视图：视角标签、偏航角与展示名。"""

    view: str
    yaw: float
    label: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "view": self.view,
            "yaw": self.yaw,
            "label": self.label,
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ViewSpec":
        return cls(
            view=str(data["view"]),
            yaw=float(data.get("yaw", 0.0)),
            label=str(data.get("label", "")),
            meta=dict(data.get("meta", {})),
        )


# ---------------------------------------------------------------------------
# 步态区间（§5，数值均按身高 H 归一化）
# ---------------------------------------------------------------------------

WALK_STANCE_MIN, WALK_STANCE_MAX = 0.60, 0.72
RUN_STANCE_MIN, RUN_STANCE_MAX = 0.35, 0.50
WALK_HALF_STRIDE_MIN, WALK_HALF_STRIDE_MAX = 0.17, 0.20
RUN_HALF_STRIDE = 0.30
FOOT_LIFT_WALK_MIN, FOOT_LIFT_WALK_MAX = 0.05, 0.07
FOOT_LIFT_RUN_MIN, FOOT_LIFT_RUN_MAX = 0.12, 0.20
ARM_SWING_MIN, ARM_SWING_MAX = 0.30, 0.45
LEAN_WALK_MIN, LEAN_WALK_MAX = 0.05, 0.12
LEAN_RUN_MIN, LEAN_RUN_MAX = 0.12, 0.17
WALK_SPEED_MIN, WALK_SPEED_MAX = 0.9, 1.6
RUN_SPEED = 6.7

GAIT_KINDS = ("walk", "run")


@dataclass(frozen=True)
class GaitSpec:
    """走/跑步态参数。

    ``stance`` 为站位占身高比；``half_stride`` 为着地时脚超前髋部的半步幅（H）；
    ``bob`` 为身体起伏（px，H≤30 时 ≤1）；``foot_lift`` 抬脚高度（H）；
    ``arm_swing`` 摆臂幅度（rad）；``lean`` 前倾剪切；``speed`` 步速（H/s）。
    """

    kind: str
    stance: float
    half_stride: float
    bob: float
    foot_lift: float
    arm_swing: float
    lean: float
    speed: float
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.kind not in GAIT_KINDS:
            raise ValueError(f"未知步态 {self.kind!r}，合法值：{GAIT_KINDS}")

    def stride_phase(self, t: float, cycle_len: float) -> float:
        """返回 t 处的步态相位（0~1，一个步幅周期）。"""

        if cycle_len <= 0:
            raise ValueError("cycle_len 必须为正数")
        return (t % cycle_len) / cycle_len

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "stance": self.stance,
            "half_stride": self.half_stride,
            "bob": self.bob,
            "foot_lift": self.foot_lift,
            "arm_swing": self.arm_swing,
            "lean": self.lean,
            "speed": self.speed,
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GaitSpec":
        return cls(
            kind=str(data["kind"]),
            stance=float(data["stance"]),
            half_stride=float(data["half_stride"]),
            bob=float(data["bob"]),
            foot_lift=float(data["foot_lift"]),
            arm_swing=float(data["arm_swing"]),
            lean=float(data["lean"]),
            speed=float(data["speed"]),
            meta=dict(data.get("meta", {})),
        )


def _in_range(value: float, lo: float, hi: float) -> bool:
    return lo <= value <= hi


def validate_gait(gait: GaitSpec) -> list[str]:
    """对照 §5 步态区间检查参数，返回越界告警列表（空表示通过）。"""

    warnings: list[str] = []
    if gait.kind == "walk":
        if not _in_range(gait.stance, WALK_STANCE_MIN, WALK_STANCE_MAX):
            warnings.append(f"行走站位 {gait.stance:.2f} 不在区间 {WALK_STANCE_MIN}~{WALK_STANCE_MAX}")
        if not _in_range(gait.half_stride, WALK_HALF_STRIDE_MIN, WALK_HALF_STRIDE_MAX):
            warnings.append(f"行走半步幅 {gait.half_stride:.2f} 不在 {WALK_HALF_STRIDE_MIN}~{WALK_HALF_STRIDE_MAX} H")
        if not _in_range(gait.foot_lift, FOOT_LIFT_WALK_MIN, FOOT_LIFT_WALK_MAX):
            warnings.append(f"行走抬脚 {gait.foot_lift:.2f} 不在 {FOOT_LIFT_WALK_MIN}~{FOOT_LIFT_WALK_MAX} H")
        if not _in_range(gait.speed, WALK_SPEED_MIN, WALK_SPEED_MAX):
            warnings.append(f"步速 {gait.speed:.2f} 不在 {WALK_SPEED_MIN}~{WALK_SPEED_MAX} H/s")
        if not _in_range(gait.lean, LEAN_WALK_MIN, LEAN_WALK_MAX):
            warnings.append(f"行走前倾 {gait.lean:.2f} 不在 {LEAN_WALK_MIN}~{LEAN_WALK_MAX}")
    else:
        if not _in_range(gait.stance, RUN_STANCE_MIN, RUN_STANCE_MAX):
            warnings.append(f"跑步站位 {gait.stance:.2f} 不在 {RUN_STANCE_MIN}~{RUN_STANCE_MAX}")
        if gait.half_stride < RUN_HALF_STRIDE:
            warnings.append(f"跑步半步幅 {gait.half_stride:.2f} 应约 {RUN_HALF_STRIDE} H")
        if not _in_range(gait.foot_lift, FOOT_LIFT_RUN_MIN, FOOT_LIFT_RUN_MAX):
            warnings.append(f"跑步抬脚 {gait.foot_lift:.2f} 不在 {FOOT_LIFT_RUN_MIN}~{FOOT_LIFT_RUN_MAX} H")
        if not _in_range(gait.lean, LEAN_RUN_MIN, LEAN_RUN_MAX):
            warnings.append(f"跑步前倾 {gait.lean:.2f} 不在 {LEAN_RUN_MIN}~{LEAN_RUN_MAX}")
    if not _in_range(gait.arm_swing, ARM_SWING_MIN, ARM_SWING_MAX):
        warnings.append(f"摆臂幅度 {gait.arm_swing:.2f} 不在 {ARM_SWING_MIN}~{ARM_SWING_MAX} rad")
    return warnings


# ---------------------------------------------------------------------------
# 接触阴影（§18）
# ---------------------------------------------------------------------------

#: 双足角色接触阴影宽度 ≈ 0.5 H；四足取身体长度。
CONTACT_WIDTH_BIPED = 0.5
#: 离地高度达到 1.5 倍宽度时阴影消失。
SHADOW_FADE_LIFT_RATIO = 1.5
SHADOW_ALPHA_DEFAULT = 0.5


@dataclass(frozen=True)
class ContactShadowSpec:
    """落地软阴影口径。

    ``width`` 为阴影宽度（px）；``lift`` 为离地高度（px）；``alpha`` 基础不透明度；
    ``steps`` 为嵌套椭圆层数；``full`` 为俯视地面时画整椭圆；``color`` 为阴影色值。
    """

    width: float
    lift: float = 0.0
    alpha: float = SHADOW_ALPHA_DEFAULT
    steps: int = 3
    color: int = 0x000000
    full: bool = False
    meta: dict[str, Any] = field(default_factory=dict)

    def fade_lift(self) -> float:
        """阴影消失的离地高度（px）。"""

        return self.width * SHADOW_FADE_LIFT_RATIO

    def visible(self) -> bool:
        """当前离地高度下阴影是否可见。"""

        return self.lift < self.fade_lift()

    def scale(self) -> float:
        """随离地高度的收缩比（0~1），消失边缘 clamp 到 0。"""

        if self.width <= 0:
            return 0.0
        return max(0.0, 1.0 - self.lift / self.fade_lift())

    def effective_alpha(self) -> float:
        """随收缩淡化后的不透明度。"""

        return max(0.0, min(1.0, self.alpha * self.scale()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "width": self.width,
            "lift": self.lift,
            "alpha": self.alpha,
            "steps": self.steps,
            "color": self.color,
            "full": self.full,
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ContactShadowSpec":
        return cls(
            width=float(data["width"]),
            lift=float(data.get("lift", 0.0)),
            alpha=float(data.get("alpha", SHADOW_ALPHA_DEFAULT)),
            steps=int(data.get("steps", 3)),
            color=int(data.get("color", 0x000000)),
            full=bool(data.get("full", False)),
            meta=dict(data.get("meta", {})),
        )


# ---------------------------------------------------------------------------
# 尺寸与头身比（§1 / §19）
# ---------------------------------------------------------------------------

BODY_PX_MIN = 14
FACE_PX_MIN = 24
HEAD_SHARE_MIN = 0.30
CLOSEUP_MIN = 80
CLOSEUP_FLOOR = 40

VALID_FIGURE_ROLES = ("hero", "npc", "crowd", "closeup")


def check_figure_size(height_px: float, head_share: float, role: str = "hero") -> list[str]:
    """检查角色身高与头身比下限，返回告警列表（空表示通过）。

    ``height_px`` 为站立身高（px）；``head_share`` 为头部占身高比例；``role`` 为
    角色类型（hero / npc / crowd / closeup）。
    """

    warnings: list[str] = []
    if role not in VALID_FIGURE_ROLES:
        warnings.append(f"未知角色类型 {role!r}，合法值：{VALID_FIGURE_ROLES}")
    floor = CLOSEUP_MIN if role == "closeup" else BODY_PX_MIN
    if height_px < floor:
        warnings.append(f"角色身高 {height_px:.0f} px 低于 {floor} px 下限")
    if role != "crowd" and head_share < HEAD_SHARE_MIN:
        warnings.append(f"头占比 {head_share:.2f} 低于 {HEAD_SHARE_MIN:.2f} 下限")
    if role == "closeup" and height_px < CLOSEUP_FLOOR:
        warnings.append(f"特写角色 {height_px:.0f} px 不应低于 {CLOSEUP_FLOOR} px")
    return warnings


# ---------------------------------------------------------------------------
# 逐 tick 不跳变度量（§13）
# ---------------------------------------------------------------------------

BOX_W_STEP_MAX = 4
BOX_H_STEP_MAX = 3
EYE_STEP_MAX = 4
PROP_STEP_MAX = 5
IDLE_STILL_MAX = 20


@dataclass(frozen=True)
class PoseFrame:
    """一帧包围盒与视线快照，供 no-pop 度量。

    ``box`` 为 ``(x0, y0, x1, y1)``；``look`` 为视线 ``(look_x, look_y)``；
    ``key`` 为像素签名，相邻帧签名相同判为静止。``key`` 为 ``None`` 表示未提供
    签名，该帧不参与静止判定，不会被当成「与上一帧相同」。
    """

    box: tuple[float, float, float, float]
    look: tuple[float, float] = (0.0, 0.0)
    key: str | None = None


@dataclass(frozen=True)
class NoPopReport:
    """逐 tick 不跳变度量结果。"""

    max_width_step: float
    max_height_step: float
    max_eye_travel: float
    longest_still: int
    failures: tuple[str, ...] = field(default_factory=tuple)

    @property
    def passed(self) -> bool:
        return not self.failures

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_width_step": self.max_width_step,
            "max_height_step": self.max_height_step,
            "max_eye_travel": self.max_eye_travel,
            "longest_still": self.longest_still,
            "passed": self.passed,
            "failures": list(self.failures),
        }


def check_no_pop(frames: Sequence[PoseFrame]) -> NoPopReport:
    """对照 §13 带宽检查相邻帧：包围盒宽/高变化、视线位移、最长静止帧。

    带宽：宽 ≤4 px/tick、高 ≤3 px/tick、视线 ≤4 px/tick、静止 ≤20 ticks。
    少于 2 帧视为无可校验帧，返回明确 failure，不放行通过。
    """

    failures: list[str] = []
    if len(frames) < 2:
        return NoPopReport(
            max_width_step=0.0,
            max_height_step=0.0,
            max_eye_travel=0.0,
            longest_still=0,
            failures=("无可校验帧（至少 2 帧）",),
        )

    max_w = max_h = max_eye = 0.0
    longest_still = 0
    still = 0
    prev: PoseFrame | None = None
    for frame in frames:
        if prev is not None:
            pw = prev.box[2] - prev.box[0]
            ph = prev.box[3] - prev.box[1]
            w = frame.box[2] - frame.box[0]
            h = frame.box[3] - frame.box[1]
            dw = abs(w - pw)
            dh = abs(h - ph)
            eye = abs(frame.look[0] - prev.look[0]) + abs(frame.look[1] - prev.look[1])
            max_w, max_h, max_eye = max(max_w, dw), max(max_h, dh), max(max_eye, eye)
            # 仅当两帧都提供签名时才判静止；任一为 None 不视为静止延续。
            if prev.key is not None and frame.key is not None:
                still = still + 1 if frame.key == prev.key else 0
            else:
                still = 0
            longest_still = max(longest_still, still)
        prev = frame

    if max_w > BOX_W_STEP_MAX:
        failures.append(f"包围盒宽变化 {max_w:.1f} px/tick 超过带宽 {BOX_W_STEP_MAX}")
    if max_h > BOX_H_STEP_MAX:
        failures.append(f"包围盒高变化 {max_h:.1f} px/tick 超过带宽 {BOX_H_STEP_MAX}")
    if max_eye > EYE_STEP_MAX:
        failures.append(f"视线位移 {max_eye:.1f} px/tick 超过带宽 {EYE_STEP_MAX}")
    if longest_still > IDLE_STILL_MAX:
        failures.append(f"最长静止 {longest_still} ticks 超过 {IDLE_STILL_MAX}")

    return NoPopReport(
        max_width_step=max_w,
        max_height_step=max_h,
        max_eye_travel=max_eye,
        longest_still=longest_still,
        failures=tuple(failures),
    )


# ---------------------------------------------------------------------------
# 循环无缝校验（§6）
# ---------------------------------------------------------------------------


def _frame_pose(frame: Any) -> dict[str, Any]:
    """取关键帧姿态可比量（位移/旋转/缩放/透明度/面部）。

    数值量返回 float，嘴型/眉毛返回字符串；比较时按类型分别走差值或相等判断。
    """

    face = getattr(frame, "face", None)

    # 眼睛开合的真实默认值为睁眼 1.0；其余数值量默认 0.0。
    _EYE_OPEN_FIELDS = ("eye_open_left", "eye_open_right")

    def face_value(name: str, default: float = 0.0) -> float:
        eye_open = name in _EYE_OPEN_FIELDS
        fallback = 1.0 if eye_open else default
        if face is None:
            return fallback
        return float(getattr(face, name, fallback))

    def face_str(name: str, default: str = "neutral") -> str:
        if face is None:
            return default
        return str(getattr(face, name, default))

    return {
        "offset_x": float(frame.offset[0]),
        "offset_y": float(frame.offset[1]),
        "rotation": float(frame.rotation),
        "scale_x": float(frame.scale[0]),
        "scale_y": float(frame.scale[1]),
        "opacity": float(frame.opacity),
        "eye_open_left": face_value("eye_open_left"),
        "eye_open_right": face_value("eye_open_right"),
        "mouth_open": face_value("mouth_open"),
        "look_x": face_value("look_x"),
        "look_y": face_value("look_y"),
        "blush": face_value("blush"),
        "mouth_shape": face_str("mouth_shape", "neutral"),
        "brows": face_str("brows", "neutral"),
    }


def check_loop_seam(clip: MotionClip, tol: float = 1e-6) -> list[str]:
    """校验循环片段首末帧姿态一致（无缝闭环），返回告警列表（空表示通过）。

    非循环片段直接通过；循环片段帧数不足时记明确 failure。比较首末帧各姿态量：
    数值量差值超过 ``tol``、字符串量不一致均记告警；另校验首末帧时间跨度递增，
    零跨度/未递增判为零间隔跳回。
    """

    warnings: list[str] = []
    if not clip.loop:
        return warnings
    if len(clip.frames) < 2:
        warnings.append("循环动作无可校验帧（至少 2 帧），无法判定闭环")
        return warnings

    first = clip.frames[0]
    last = clip.frames[-1]
    first_pose = _frame_pose(first)
    last_pose = _frame_pose(last)

    for key, first_value in first_pose.items():
        last_value = last_pose[key]
        if isinstance(first_value, str) or isinstance(last_value, str):
            if str(first_value) != str(last_value):
                warnings.append(f"循环首尾帧 {key} 不一致（{first_value} vs {last_value}）")
        elif abs(first_value - last_value) > tol:
            warnings.append(f"循环首尾帧 {key} 差 {abs(first_value - last_value):.4f}，未闭环")

    span = last.time - first.time
    if span <= tol:
        warnings.append(
            f"循环首末帧时间未递增（{first.time}s → {last.time}s），存在零间隔跳回"
        )
    return warnings
