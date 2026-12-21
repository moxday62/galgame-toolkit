# -*- coding: utf-8 -*-
"""环境场：向光性与密度梯度。

这两个机制都是**确定性的环境响应**，不参与随机数——同一棵树、同一个环境，
结果必然相同。这是它们和"个体随机"（seed）的根本区别：

  seed        管个体差异（枝形、疏密、抖动），可复现
  环境场      管生长倾向（朝哪偏、哪边密），确定性

把两者分层之后，量产时可以用 random 批量抛种子，而向光方向不会跟着乱抖。
"""
from __future__ import annotations

import numpy as np


def light_dir_from(light):
    """把用户给的 light 参数规整成单位向量（指向光源）。

    接受三种写法：``(x, y, z)`` 元组 / numpy 数组 / ``"x,y,z"`` 字符串。
    None、空串、零向量都表示关闭向光。字符串形式在这里就地解析，
    这样直接调 generate(light="1,0,0") 的库用法不会因为没走 CLI 校验而崩。
    """
    if light is None:
        return None
    if isinstance(light, str):
        raw = light.strip()
        if not raw:
            return None
        parts = [p.strip() for p in raw.split(",")]
        if len(parts) != 3:
            raise ValueError("light 必须写成 x,y,z 三个分量，当前是 %r" % light)
        try:
            v = np.array([float(p) for p in parts], float)
        except ValueError:
            raise ValueError("light 的分量必须是数字，当前是 %r" % light)
    else:
        v = np.asarray(light, float).reshape(-1)
        if v.size != 3:
            raise ValueError("light 必须是 x,y,z 三个分量")
    n = float(np.linalg.norm(v))
    if n < 1e-9:
        return None
    return v / n


def phototropic_bias(pos, light_dir, strength, reach=None):
    """返回向光偏置向量。

    strength  0~1，0 表示不偏，1 表示生长方向被光源方向完全主导。
    reach     可选，作用半径。给了就按距离衰减：离光越近偏得越狠，
              超过 reach 之外不再偏。不给则全场均匀偏。
    """
    if light_dir is None or strength <= 0.0:
        return np.zeros(3)
    if reach is None or reach <= 0:
        return light_dir * strength
    # 用"沿光源方向的深度"做衰减：越靠近光源一侧，偏得越狠
    depth = float(np.dot(pos, light_dir))
    w = float(np.clip(0.5 + 0.5 * depth / reach, 0.0, 1.0))
    return light_dir * strength * w


def gradient_t(pos, axis, lo, hi):
    """把位置映射到梯度轴上的归一化位置 0~1。"""
    v = float(pos[axis])
    span = hi - lo
    if span < 1e-6:
        return 0.5
    return float(np.clip((v - lo) / span, 0.0, 1.0))


DENSITY_FLOOR = 0.12        # 密度系数下限：再疏也得留一点，否则骨架会退化成一根棍子


def density_factor(t, strength, reverse=False, curve=1.0, floor=DENSITY_FLOOR):
    """由梯度位置算出密度系数。

    strength  0~1，0 表示均匀，1 表示一端满密度、另一端接近 0。
    reverse   反转梯度方向。
    curve     >1 让衰减集中在远端，<1 让衰减集中在近端。
    floor     系数下限。抽枝概率被压到 0 时骨架会退化成一根光秃主干，
              所以即使 strength=1 也保留 floor 的量。
    """
    if strength <= 0.0:
        return 1.0
    if reverse:
        t = 1.0 - t
    return float(np.clip(1.0 - strength * (t ** curve), floor, 1.0))


def thin_points(pts, rng, axis, lo, hi, strength, reverse=False, curve=1.0,
                floor=DENSITY_FLOOR):
    """按密度梯度对吸引点做确定性抽稀。

    抽稀用 rng，但 rng 本身由 seed 派生，所以同种子仍然逐位可复现。
    floor 是保留概率下限，与 density_factor 一致，避免极端梯度把树冠抽空。
    """
    if strength <= 0.0 or len(pts) == 0:
        return pts
    v = pts[:, axis]
    span = hi - lo
    t = np.clip((v - lo) / max(span, 1e-6), 0.0, 1.0)
    if reverse:
        t = 1.0 - t
    keep_prob = np.clip(1.0 - strength * (t ** curve), floor, 1.0)
    keep = rng.random(len(pts)) < keep_prob
    # 至少留下一小部分，避免极端梯度下树冠被整个抽空
    if keep.sum() < max(8, int(0.04 * len(pts))):
        order = np.argsort(-keep_prob)
        keep = np.zeros(len(pts), bool)
        keep[order[:max(8, int(0.04 * len(pts)))]] = True
    return pts[keep]
