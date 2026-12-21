# -*- coding: utf-8 -*-
"""骨架生长：空间殖民算法 + 管道模型。

纯 numpy 实现，不依赖 bpy。所有随机数都从外部传入的 rng 取得，
调用顺序与历史版本完全一致，因此同一种子逐位可复现。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .nn import NNIndex

TAU = 2.0 * math.pi
UP = np.array([0.0, 0.0, 1.0])
DOWN = -UP


@dataclass
class TreeParams:
    """形态参数。默认值就是交付那棵树所用的取值。"""
    crown_c: tuple = (0.15, -0.10, 5.55)
    crown_r: tuple = (3.95, 3.95, 2.95)
    n_attract: int = 3600
    n_cluster: int = 14
    seg: float = 0.17
    influence: float = 1.45
    kill: float = 0.30
    pipe_exp: float = 2.3
    tip_r: float = 0.0105
    min_branch_z: float = 2.05
    shoot_len: float = 1.00
    shoot_max_r: float = 0.020
    leaf_len: tuple = (0.130, 0.215)
    leaf_target: int = 32000

    def scaled(self, crown_scale=1.0, leaf_scale=1.0, leaf_target=None):
        """返回一个按倍率调整过的新参数对象。"""
        p = TreeParams(**{k: getattr(self, k) for k in self.__dataclass_fields__})
        p.crown_r = tuple(v * crown_scale for v in self.crown_r)
        p.leaf_len = tuple(v * leaf_scale for v in self.leaf_len)
        if leaf_target is not None:
            p.leaf_target = int(leaf_target)
        return p


def normalize(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-9)


def _cross3(a, b):
    """三维向量叉积。

    不用 np.cross：它对单个 3 维向量要走 moveaxis / normalize_axis_tuple 一整套
    通用路径，实测比直接算慢 10 倍，而这里每棵树要调用八万多次。
    运算顺序与 np.cross 一致，结果逐位相同。
    """
    return np.array([a[1] * b[2] - a[2] * b[1],
                     a[2] * b[0] - a[0] * b[2],
                     a[0] * b[1] - a[1] * b[0]])


def perp_with_angle(t, ang):
    t = normalize(t)
    a = np.array([0.0, 0.0, 1.0]) if abs(t[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    p = normalize(_cross3(t, a))
    q = _cross3(t, p)
    return p * math.cos(ang) + q * math.sin(ang)


# --------------------------------------------------------------------------- 吸引点
def _crown_point(d, f, tp):
    cc = np.asarray(tp.crown_c, float)
    cr = np.asarray(tp.crown_r, float)
    az = math.atan2(d[1], d[0])
    el = math.asin(np.clip(d[2], -1, 1))
    mod = (1.0 + 0.13 * math.sin(3 * az + 0.7) * math.cos(2 * el)
           + 0.07 * math.sin(5 * az + 2.1) * math.cos(3 * el + 0.4))
    p = cc + d * cr * mod * f
    if d[2] < 0:                                   # flatten the underside
        p[2] = cc[2] + (p[2] - cc[2]) * 0.72
    return p


def make_attraction_points(rng, tp):
    """吸引点分布在若干"子冠"簇里，让轮廓有起伏和缺口，再加一层稀疏背景。"""
    centers, radii = [], []
    guard = 0
    while len(centers) < tp.n_cluster and guard < 4000:
        guard += 1
        d = normalize(rng.normal(size=3))
        if d[2] < -0.42:
            continue
        f = rng.uniform(0.50, 0.92)
        c = _crown_point(d, f, tp)
        if any(np.linalg.norm(c - o) < 1.75 for o in centers):
            continue
        centers.append(c)
        radii.append(rng.uniform(0.95, 1.45) * (0.72 + 0.42 * f))
    centers = np.array(centers)
    radii = np.array(radii)
    n_cl = int(tp.n_attract * 0.86)
    vol = radii ** 3
    share = (vol / vol.sum() * n_cl).astype(int)
    pts = []
    for c, rc, k in zip(centers, radii, share):
        d = normalize(rng.normal(size=(k, 3)))
        f = rng.random(k) ** 0.45
        pts.append(c + d * f[:, None] * np.array([rc, rc, rc * 0.78]))
    n_bg = tp.n_attract - sum(share)
    bg = []
    while len(bg) < n_bg:
        d = normalize(rng.normal(size=3))
        bg.append(_crown_point(d, rng.random() ** 0.4, tp))
    pts.append(np.array(bg))
    return np.concatenate(pts)


# --------------------------------------------------------------------------- 生长
def grow_skeleton(rng, tp, progress=None, max_rounds=500):
    """空间殖民主循环。返回 (节点坐标, 父节点索引, 剩余吸引点数, 迭代轮数)。

    progress(轮数, 节点数) 可选，用于生长动画或进度上报。
    max_rounds 限制生长轮数，用来模拟"还没长完"的状态。
    """
    pos, par = [], []
    zs = np.linspace(-0.30, 2.45, 17)                  # seed trunk: gentle lean + S-curve
    for i, z in enumerate(zs):
        pos.append(np.array([0.10 * z + 0.22 * math.sin(z * 0.9 + 0.5),
                             -0.06 * z + 0.16 * math.sin(z * 0.75 + 2.0), z]))
        par.append(i - 1)

    ap = make_attraction_points(rng, tp)
    alive = np.ones(len(ap), bool)
    rounds = 0
    for it in range(max_rounds):
        rounds = it + 1
        kd = NNIndex(np.array(pos))
        alive_idx = np.nonzero(alive)[0]
        near_idx, near_dist = kd.query(ap[alive_idx])

        pull = {}
        for j, idx, dist in zip(alive_idx, near_idx, near_dist):
            if dist < tp.influence and pos[idx][2] >= tp.min_branch_z - 0.6:
                pull[idx] = pull.get(idx, 0) + (ap[j] - pos[idx]) / max(dist, 1e-6)
        if not pull:
            break

        added = 0
        for idx, d in pull.items():
            d = normalize(d + np.array([0, 0, 0.10]) + rng.normal(0, 0.08, 3))
            npnt = pos[idx] + d * tp.seg
            if npnt[2] < tp.min_branch_z:
                continue
            j2, dist = kd.query(npnt[None, :])
            if dist[0] < tp.seg * 0.45:
                continue
            pos.append(npnt)
            par.append(idx)
            added += 1

        dead = near_dist < tp.kill
        alive[alive_idx[dead]] = False
        if progress is not None:
            progress(rounds, len(pos))
        if added == 0:
            break
    return np.array(pos), np.array(par), int(alive.sum()), rounds


# --------------------------------------------------------------------------- 粗细
def smooth_and_measure(P, par, tp):
    """拉普拉斯平滑去抖动 + 管道模型算半径。

    返回 (P, 子节点表, 半径, 到末梢的路径长度)。
    """
    n = len(P)
    children = [[] for _ in range(n)]
    for i in range(1, n):
        children[par[i]].append(i)

    for _ in range(3):                                  # laplacian smoothing
        Q = P.copy()
        for i in range(1, n):
            nb = [par[i]] + children[i]
            Q[i] = P[i] + 0.5 * (P[nb].mean(axis=0) - P[i])
        P = Q

    r = np.zeros(n)
    dtip = np.zeros(n)
    for i in range(n - 1, -1, -1):
        ch = children[i]
        if not ch:
            r[i] = tp.tip_r
            dtip[i] = 0.0
        else:
            r[i] = (sum(r[c] ** tp.pipe_exp for c in ch)) ** (1.0 / tp.pipe_exp)
            dtip[i] = min(dtip[c] + np.linalg.norm(P[c] - P[i]) for c in ch)
    # 管道模型单独算出来的主干太细，给主轴补一点粗度
    cur = 0
    while children[cur]:
        cur = max(children[cur], key=lambda c: r[c])
        r[cur] *= 1.0 + 0.45 * math.exp(-max(P[cur][2], 0.0) / 2.2)
    r[0] *= 1.45
    return P, children, r, dtip


def skeleton_stats(P, children, r):
    tips = [i for i in range(len(P)) if not children[i]]
    return {
        "nodes": int(len(P)),
        "tips": int(len(tips)),
        "trunk_base_radius_m": round(float(r[0]), 4),
        "height_m": round(float(P[:, 2].max()), 3),
    }
