"""参考查看器的循环/单次动作参数曲线。

对照参考仓库 ``viewer/rig.js`` 的动作分支：nod / tilt / talk / breeze /
bounce / tailwag 六套动作基于已经过的秒数 ``elapsed``（而非归一化 t）输出目标状态量。
这里只给参数曲线，具体部件姿态仍由后端与弹簧物理求值；参考里的角度量按满量程归一化
（头部 ±30°、身体 ±15°）。

包络与复位时长取自参考：
- nod：起收 smoothstep，1.85s 自动结束；
- tilt：起收 smoothstep，2.6s 自动结束；
- bounce：踢弹簧激励，1.05s 结束；
- talk / breeze / tailwag：可循环，再次触发时切回。
"""

from __future__ import annotations

import math

MOTION_IDS = ("nod", "tilt", "talk", "breeze", "bounce", "tailwag")

# 可循环动作（参考中再次触发时切回，不自动结束）。
LOOP_MOTIONS: frozenset[str] = frozenset({"talk", "breeze", "tailwag"})

# 单次动作的自动复位时长（秒），与参考 ``motionTime > N`` 分支一致。
MOTION_DURATION: dict[str, float] = {
    "nod": 1.85,
    "tilt": 2.6,
    "bounce": 1.05,
}

_HEAD_RANGE = 30.0
_BODY_RANGE = 15.0


def _smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def motion_targets(motion_id: str, elapsed: float) -> dict[str, float]:
    """返回某动作在经过 ``elapsed`` 秒后的目标状态量（状态字段名 → 归一化值）。

    未知动作返回空字典；``talk`` 的嘴型写在返回的 ``mouth_shape`` 键里。
    """

    t = max(0.0, elapsed)
    if motion_id == "nod":
        env = _smoothstep(0.0, 0.12, t) * (1.0 - _smoothstep(1.3, 1.8, t))
        return {"head_y": -math.sin(t * 9.5) * 14.0 * env / _HEAD_RANGE}

    if motion_id == "tilt":
        env = _smoothstep(0.0, 0.25, t) * (1.0 - _smoothstep(2.0, 2.5, t))
        return {
            "head_z": 18.5 * env / _HEAD_RANGE,
            "head_x": -6.0 * env / _HEAD_RANGE,
            "head_y": 4.0 * env / _HEAD_RANGE,
            "body_z": 4.2 * env / _BODY_RANGE,
        }

    if motion_id == "talk":
        syll = max(0.0, math.sin(t * 11.5) * 0.55 + math.sin(t * 19.3) * 0.32 + 0.28)
        return {
            "mouth": max(0.0, min(1.0, syll * 0.92)),
            "head_y": math.sin(t * 4.8) * 3.8 / _HEAD_RANGE,
            "head_z": math.sin(t * 2.7) * 3.2 / _HEAD_RANGE,
            "head_x": math.sin(t * 1.9) * 3.5 / _HEAD_RANGE,
            "eye_l": 1.0,
            "eye_r": 1.0,
            "mouth_shape": "A",
        }

    if motion_id == "breeze":
        wind = 0.72 + 0.28 * math.sin(t * 2.4)
        return {
            "wind": wind,
            "head_z": math.sin(t * 1.8) * 2.2 / _HEAD_RANGE,
        }

    if motion_id == "bounce":
        # 起跳上抛 -> 落地回落 -> 一次轻余弹；hop_y 为上抬量（归一化），
        # chest_y 反向跟随产生身体下压/回弹，由后端弹簧垂直轴跟进。
        t = elapsed
        up = math.sin(min(t / 0.5, 1.0) * math.pi) * 0.55
        if t > 0.5:
            up += math.sin(min((t - 0.5) / 0.22, 1.0) * math.pi) * 0.16
        return {"hop_y": up, "chest_y": -up * 0.35, "tail_boost": 0.0}

    if motion_id == "tailwag":
        return {
            "tail_boost": 1.0,
            "body_z": math.sin(t * 5.2) * 2.4 / _BODY_RANGE,
            "head_z": -math.sin(t * 5.2) * 3.0 / _HEAD_RANGE,
        }

    return {}


def breeze_spring_targets(t: float) -> dict[str, float]:
    """微风动作下各弹簧段的摆动目标（segment → 目标段值）。

    对照参考 ``breeze`` 对侧发、后发、呆毛、尾巴的分段驱动；段名与
    :data:`galgame_toolkit.rig.expressions.SPRING_PRESETS` 一致。
    """

    t = max(0.0, t)
    s = math.sin(2.0 * math.pi * t)
    return {
        "side_hair_left": s * 0.5,
        "side_hair_right": -s * 0.5,
        "back_hair": s * 0.3,
        "back_hair_tip": s * 0.45,
        "ahoge": s * 0.4,
        "tail_base": s * 0.35,
        "tail_tip": s * 0.55,
    }
