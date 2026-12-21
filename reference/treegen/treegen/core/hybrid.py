# -*- coding: utf-8 -*-
"""混合生长：递归骨架定结构，空间殖民填细节。

这是 treegen 的默认路线，也是把两条路线的长处合起来的那一条：

  递归分叉   出主干和主枝 —— 层级、角度、主干裸长都直接可控
  空间殖民   在骨架上继续长 —— 细枝靠竞争长出来，自然、不规整

两者共用同一套 (P, par) 数据结构、同一套管道模型和同一套网格生成，
所以混合起来没有额外的拼接成本。

关键点：递归骨架的节点直接作为空间殖民的**初始节点**，
吸引点照常撒在树冠里，只是殖民算法从"一根主干"变成"已经长好的骨架"。
"""
from __future__ import annotations

import numpy as np

from . import field
from .nn import NNIndex
from .recursive import RecursiveParams, grow_recursive
from .skeleton import TreeParams, make_attraction_points, normalize


def grow_hybrid(rng, tp, rp, progress=1.0, callback=None):
    """混合生长。返回 (P, par, 剩余吸引点数, 轮数)。"""
    # —— 第一阶段：递归骨架 ——
    P, par = grow_recursive(rng, rp, progress=1.0)
    pos = [p.copy() for p in P]
    parents = list(par)

    if callback is not None:
        callback(0, len(pos))

    # —— 第二阶段：空间殖民填充 ——
    ap = make_attraction_points(rng, tp)
    if rp.gradient_strength > 0.0:
        ax = int(rp.gradient_axis)
        lo = tp.crown_c[ax] - tp.crown_r[ax]
        hi = tp.crown_c[ax] + tp.crown_r[ax]
        ap = field.thin_points(ap, rng, ax, lo, hi,
                               rp.gradient_strength, rp.gradient_reverse,
                               rp.gradient_curve)

    alive = np.ones(len(ap), bool)
    light = field.light_dir_from(rp.light)
    rounds = 0
    max_rounds = 500 if progress >= 1.0 else max(1, int(500 * progress))

    for it in range(max_rounds):
        rounds = it + 1
        kd = NNIndex(np.array(pos))
        alive_idx = np.nonzero(alive)[0]
        if len(alive_idx) == 0:
            break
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
            # 向光偏置：确定性环境场，叠在随机扰动之上
            if light is not None and rp.phototropism > 0.0:
                d = normalize(d + field.phototropic_bias(
                    pos[idx], light, rp.phototropism * 0.6, rp.light_reach))
            npnt = pos[idx] + d * tp.seg
            if npnt[2] < tp.min_branch_z:
                continue
            _, dist = kd.query(npnt[None, :])
            if dist[0] < tp.seg * 0.45:
                continue
            pos.append(npnt)
            parents.append(idx)
            added += 1

        dead = near_dist < tp.kill
        alive[alive_idx[dead]] = False
        if callback is not None:
            callback(rounds, len(pos))
        if added == 0:
            break

    return np.array(pos), np.array(parents), int(alive.sum()), rounds
