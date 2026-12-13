"""参考查看器的表情标定预设与弹簧分段参数。

对照参考仓库 ``viewer/rig.js``：``EXPRESSIONS`` 表给出 7 套表情的目标状态量，
``sp`` 字典给出 12 段弹簧各自的刚度/阻尼。这里把它们结构化为可序列化数据，
映射到 :class:`RigRuntimeState` 字段；参考里的角度量按满量程归一化到 -1~1。

边界：这些是参考工程的标定初值，工程层可按角色覆盖；核心求值器本身不绑定具体表情。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .state import RigRuntimeState

# 参考 ``sp`` 弹簧段：segment -> (stiffness, damping, 位移缩放)。
# ``scale`` 是乘到画布宽/高上的 UV 归一化系数（对齐参考查看器 *0.08 水平、
# *0.10 垂直），不是像素系数；水平段走 scale_x，垂直段（段名以 ``_y`` 结尾）
# 走 scale_y。
SPRING_PRESETS: dict[str, dict[str, float]] = {
    "bangs_x": {"stiffness": 120.0, "damping": 12.0, "scale": 0.06},
    "bangs_y": {"stiffness": 95.0, "damping": 10.0, "scale": 0.09},
    "side_hair_left": {"stiffness": 110.0, "damping": 11.0, "scale": 0.08},
    "side_hair_right": {"stiffness": 110.0, "damping": 11.0, "scale": 0.08},
    "back_hair": {"stiffness": 70.0, "damping": 8.0, "scale": 0.09},
    "back_hair_tip": {"stiffness": 85.0, "damping": 9.0, "scale": 0.10},
    "ahoge": {"stiffness": 150.0, "damping": 13.0, "scale": 0.07},
    "ear_left": {"stiffness": 100.0, "damping": 10.0, "scale": 0.06},
    "ear_right": {"stiffness": 100.0, "damping": 10.0, "scale": 0.06},
    "tail_base": {"stiffness": 90.0, "damping": 10.0, "scale": 0.09},
    "tail_tip": {"stiffness": 110.0, "damping": 11.0, "scale": 0.11},
    "chest_y": {"stiffness": 80.0, "damping": 9.0, "scale": 0.08},
    "hop_y": {"stiffness": 60.0, "damping": 7.0, "scale": 0.10},
}


@dataclass(frozen=True)
class ExpressionPresetSpec:
    """一套表情的标定目标量（与参考 EXPRESSIONS 一项对应）。"""

    expression_id: str
    label: str
    state: dict[str, Any]
    brow_ang: float = 0.0
    brow_arch: float = 0.0
    brow_asym: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)


def _preset(
    expression_id: str,
    label: str,
    state: dict[str, Any],
    brow_ang: float = 0.0,
    brow_arch: float = 0.0,
    brow_asym: float = 0.0,
) -> ExpressionPresetSpec:
    return ExpressionPresetSpec(
        expression_id=expression_id,
        label=label,
        state=state,
        brow_ang=brow_ang,
        brow_arch=brow_arch,
        brow_asym=brow_asym,
    )


# 参考表情表；headX/headY/headZ 原为 -30°~30° 角度，这里已按 30° 归一化。
EXPRESSION_PRESETS: list[ExpressionPresetSpec] = [
    _preset("normal", "自然", {}),
    _preset(
        "pout",
        "噘嘴",
        {"mouth_pout": 1.0, "blush": 0.25, "pupil_scale": 0.9, "eye_l": 0.85, "eye_r": 0.85},
        brow_ang=-0.35,
        brow_arch=0.25,
    ),
    _preset(
        "blush",
        "脸红",
        {"blush": 1.0, "eye_l": 0.9, "eye_r": 0.9},
        brow_arch=0.15,
        brow_asym=0.1,
    ),
    _preset(
        "wink",
        "眨眼",
        {"eye_r": 0.0, "eye_l": 1.0, "mouth_pout": 0.45, "blush": 0.3, "pupil_scale": 1.05},
        brow_arch=0.2,
    ),
    _preset(
        "surprised",
        "惊讶",
        {"eye_l": 1.0, "eye_r": 1.0, "mouth_surp": 1.0, "mouth": 1.0, "pupil_scale": 1.15},
        brow_arch=0.5,
        brow_asym=-0.1,
    ),
    _preset(
        "sleepy",
        "困倦",
        {"eye_l": 0.35, "eye_r": 0.35, "head_y": 0.15, "head_z": 0.1, "ear_drop": 0.35, "breath": 0.25, "pupil_scale": 0.85},
        brow_arch=-0.2,
    ),
    _preset(
        "thinking",
        "思考",
        {"gaze_x": -0.45, "gaze_y": -0.15, "eye_l": 0.9, "eye_r": 0.9, "mouth_pout": 0.2},
        brow_ang=0.15,
        brow_asym=-0.35,
    ),
]

_PRESET_BY_ID = {spec.expression_id: spec for spec in EXPRESSION_PRESETS}


def expression_preset_ids() -> list[str]:
    """返回全部参考表情 id。"""

    return list(_PRESET_BY_ID.keys())


def get_expression_spec(expression_id: str) -> ExpressionPresetSpec | None:
    """按 id 取表情标定规格，不存在返回 None。"""

    return _PRESET_BY_ID.get(expression_id)


def expression_to_state(expression_id: str) -> RigRuntimeState | None:
    """把参考表情标定换算成运行时状态；未知表情返回 None。"""

    spec = get_expression_spec(expression_id)
    if spec is None:
        return None
    state = RigRuntimeState.zero()
    for name, value in spec.state.items():
        if hasattr(state, name):
            setattr(state, name, value)
    # 眉三参数合并进统一 brow 量，未覆盖的偏移量留存 meta 供后端取用。
    state.brow = spec.brow_arch
    state.meta = {
        "brow_ang": spec.brow_ang,
        "brow_arch": spec.brow_arch,
        "brow_asym": spec.brow_asym,
    }
    state.clamp_all()
    return state
