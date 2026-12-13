"""待机微生命动作与弹簧角速度激励。

对照参考 ``viewer/rig.js`` 的 ``stepSimulation``：

- 待机（idle）：头部多频率正弦漂移 + 呼吸相位；
- 思考（thinking）：视线缓慢漂移 + 呆毛高频抽动；
- 弹簧：由头部/身体角速度差分激发发束、耳朵、尾巴的滞后摆动。

这里只产出目标段值与冲量系数，不绑定具体渲染后端，可在离线评估与单元测试中直接步进。
"""

from __future__ import annotations

import math
from typing import Any, Mapping

# 头部满量程角度（°），身体满量程角度（°），与状态归一化换算一致。
_HEAD_RANGE = 30.0
_BODY_RANGE = 15.0


def idle_drift(sim_time: float) -> dict[str, float]:
    """返回待机头部漂移与呼吸相位（归一化）。

    对应参考 ``idleHeadX/idleHeadY/idleHeadZ/breathPhase``。
    """

    t = sim_time
    idle_x = (math.sin(t * 0.72) * 1.6 + math.sin(t * 0.31) * 0.9) / _HEAD_RANGE
    idle_y = math.sin(t * 0.53 + 1.1) * 1.1 / _HEAD_RANGE
    idle_z = math.sin(t * 0.61 + 0.5) * 1.2 / _HEAD_RANGE
    breath = 0.5 + 0.5 * math.sin(t * 2.15)
    return {"head_x": idle_x, "head_y": idle_y, "head_z": idle_z, "breath": breath}


def thinking_drift(sim_time: float) -> dict[str, float]:
    """返回思考表情的视线漂移与呆毛抽动量。

    对应参考 ``thinkGazeX/thinkGazeY/thinkAhoge``。
    """

    t = sim_time
    return {
        "gaze_x": math.sin(t * 1.4) * 0.22,
        "gaze_y": math.cos(t * 0.9) * 0.14,
        "ahoge": math.sin(t * 9.0) * 0.22,
    }


def _field(obj: Any, name: str, default: float) -> float:
    """从字典或运行时状态对象取数值字段。"""

    if isinstance(obj, Mapping):
        return float(obj.get(name, default))
    return float(getattr(obj, name, default))


def _wind_gust(wind: float, sim_time: float) -> float:
    return wind * (0.85 + 0.25 * math.sin(sim_time * 5.2))


def spring_targets(
    runtime: Mapping[str, Any],
    sim_time: float,
    think_ahoge: float,
    segments: list[str],
) -> dict[str, float]:
    """按参考各段目标曲线组装弹簧段目标值。

    ``runtime`` 提供 ``wind / ear_drop / tail_boost`` 等当前状态量；
    返回只包含已注册 ``segments`` 的段 → 目标段值。
    """

    t = sim_time
    wind = _field(runtime, "wind", 0.0)
    ear_drop = _field(runtime, "ear_drop", 0.0)
    tail_boost = _field(runtime, "tail_boost", 0.0)
    hop_y = _field(runtime, "hop_y", 0.0)
    chest_y = _field(runtime, "chest_y", 0.0)
    wind_gust = _wind_gust(wind, t)
    sway_idle = math.sin(t * 1.9) * 0.012

    wag_freq = 6.2 if tail_boost > 0.5 else 2.1
    wag_amp = (0.28 if tail_boost > 0.5 else 0.085)
    tail_base = math.sin(t * wag_freq) * wag_amp + wind_gust * 0.08

    back = wind_gust * 0.13 + math.sin(t * 1.45) * 0.018
    table: dict[str, float] = {
        "bangs_x": wind_gust * 0.055 + sway_idle,
        "bangs_y": 0.0,
        "side_hair_left": wind_gust * 0.095 + sway_idle * 1.5,
        "side_hair_right": wind_gust * 0.095 - sway_idle * 1.3,
        "back_hair": back,
        "back_hair_tip": back * 1.45 + math.sin(t * 2.3 + 0.8) * 0.016,
        "ahoge": wind_gust * 0.35 + think_ahoge + math.sin(t * 2.5) * 0.04,
        "ear_left": ear_drop * 0.22 + math.sin(t * 1.8) * 0.015,
        "ear_right": ear_drop * 0.22 + math.sin(t * 1.8 + 0.4) * 0.015,
        "tail_base": tail_base,
        "tail_tip": tail_base * 1.55 + math.sin(t * wag_freq - 1.15) * wag_amp * 0.9,
        "chest_y": chest_y,
        "hop_y": hop_y,
    }
    return {seg: table[seg] for seg in segments if seg in table}


def spring_impulses(
    prev: Mapping[str, float],
    runtime: Mapping[str, Any],
    dt: float,
    segments: list[str],
) -> dict[str, float]:
    """由头部/身体角速度差分组装各段弹簧冲量。

    参考用角度差分；这里先把归一化状态量转回角度再求差分，保持冲量系数量级一致。
    ``prev`` 为上一帧归一化的 ``head_x/head_y/head_z/body_x``。
    """

    step = max(dt, 0.004)
    head_x = _field(runtime, "head_x", 0.0) * _HEAD_RANGE
    head_y = _field(runtime, "head_y", 0.0) * _HEAD_RANGE
    head_z = _field(runtime, "head_z", 0.0) * _HEAD_RANGE
    body_x = _field(runtime, "body_x", 0.0) * _BODY_RANGE
    hop_y = _field(runtime, "hop_y", 0.0)
    chest_y = _field(runtime, "chest_y", 0.0)

    prev_head_x = float(prev.get("head_x", 0.0)) * _HEAD_RANGE
    prev_head_y = float(prev.get("head_y", 0.0)) * _HEAD_RANGE
    prev_head_z = float(prev.get("head_z", 0.0)) * _HEAD_RANGE
    prev_body_x = float(prev.get("body_x", 0.0)) * _BODY_RANGE
    prev_hop = float(prev.get("hop_y", 0.0))
    prev_chest = float(prev.get("chest_y", 0.0))

    d_hx = (head_x - prev_head_x) / step
    d_hy = (head_y - prev_head_y) / step
    d_hz = (head_z - prev_head_z) / step
    d_bx = (body_x - prev_body_x) / step
    d_hop = (hop_y - prev_hop) / step
    d_chest = (chest_y - prev_chest) / step

    table: dict[str, float] = {
        "bangs_x": -d_hx * 0.015 - d_hz * 0.022,
        "bangs_y": -d_hy * 0.012,
        "side_hair_left": -d_hx * 0.022 - d_hz * 0.032 - d_bx * 0.02,
        "side_hair_right": -d_hx * 0.020 - d_hz * 0.030 - d_bx * 0.02,
        "back_hair": -d_hx * 0.025 - d_hz * 0.038 - d_bx * 0.03,
        "back_hair_tip": 0.0,
        "ahoge": -d_hz * 0.06 - d_hx * 0.035,
        "ear_left": -d_hy * 0.012,
        "ear_right": -d_hy * 0.012,
        "tail_base": -d_bx * 0.025 - d_hz * 0.015,
        "tail_tip": 0.0,
        "chest_y": d_chest * 0.6,
        "hop_y": d_hop * 0.9,
    }
    return {seg: table[seg] for seg in segments if seg in table}
