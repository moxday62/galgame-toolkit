# -*- coding: utf-8 -*-
"""地面：草叶网格与落叶。纯 numpy。

草叶是 5 顶点的弯曲薄片（一个四边形 + 一个三角形），不是贴图。
"""
from __future__ import annotations

import numpy as np

from .foliage import leaf_arrays
from .skeleton import TAU, UP


def grass_arrays(rng, n_near, n_far):
    """返回 dict：V / quads / tris / uv / grass_rand。"""
    n = n_near + n_far
    rad = np.concatenate([0.42 + 8.6 * rng.random(n_near) ** 0.9,
                          9.0 + 37.0 * rng.random(n_far) ** 1.6])
    wsc = np.concatenate([np.ones(n_near), np.full(n_far, 2.6)])
    hsc = np.concatenate([np.ones(n_near), np.full(n_far, 1.25)])
    ang = rng.uniform(0, TAU, n)
    px, py = rad * np.cos(ang), rad * np.sin(ang)
    h = rng.uniform(0.06, 0.22, n) * (1.0 - 0.35 * np.clip(rad / 12.0, 0, 1)) * hsc
    w = rng.uniform(0.005, 0.011, n) * wsc
    yaw = rng.uniform(0, TAU, n)
    lean = rng.uniform(0.0, 0.55, n) * h
    dx, dy = np.cos(yaw), np.sin(yaw)
    sx, sy = -dy, dx
    base = np.stack([px, py, np.zeros(n)], -1)
    p0 = base + np.stack([-sx * w / 2, -sy * w / 2, np.zeros(n)], -1)
    p1 = base + np.stack([sx * w / 2, sy * w / 2, np.zeros(n)], -1)
    mid = base + np.stack([dx * lean * 0.35, dy * lean * 0.35, h * 0.55], -1)
    p2 = mid + np.stack([-sx * w * 0.38, -sy * w * 0.38, np.zeros(n)], -1)
    p3 = mid + np.stack([sx * w * 0.38, sy * w * 0.38, np.zeros(n)], -1)
    tip = base + np.stack([dx * lean, dy * lean, h], -1)
    V = np.stack([p0, p1, p3, p2, tip], 1).reshape(-1, 3)
    off = (np.arange(n) * 5)[:, None]
    quads = (np.array([[0, 1, 3, 2]])[None] + off[:, :, None]).reshape(-1, 4)
    tris = (np.array([[2, 3, 4]])[None] + off[:, :, None]).reshape(-1, 3)
    quv = np.tile(np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 0.55], [0.0, 0.55]]), (n, 1))
    tuv = np.tile(np.array([[0.0, 0.55], [1.0, 0.55], [0.5, 1.0]]), (n, 1))
    return {
        "V": V,
        "quads": quads,
        "tris": tris,
        "uv": np.concatenate([quv, tuv]),
        "grass_rand": np.repeat(rng.random(n), 5),
    }


def fallen_leaves_arrays(rng, n):
    """散落在树下的叶片，复用同一套叶片模板。"""
    rad = 0.7 + 6.0 * rng.random(n) ** 1.5
    ang = rng.uniform(0, TAU, n)
    O = np.stack([rad * np.cos(ang), rad * np.sin(ang), np.full(n, 0.045)], -1)
    a = rng.uniform(0, TAU, n)
    A = np.stack([np.cos(a), np.sin(a), rng.normal(0, 0.12, n)], -1)
    Nn = UP[None, :] + rng.normal(0, 0.15, A.shape)
    sizes = rng.uniform(0.15, 0.22, n)
    return leaf_arrays(O, A, Nn, sizes, rng.uniform(0.45, 1.0, n), rng.uniform(0.25, 1.0, n), rng)
