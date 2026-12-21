# -*- coding: utf-8 -*-
"""枝干网格：按"最粗子枝延续"拆链，逐链生成圆管。

主干额外做根部外扩、地表根和几何起伏；圆管的 UV 用展开的圆柱坐标，
存在顶点属性 bark 里，材质靠它做无缝的 3D 树皮纹理。
"""
from __future__ import annotations

import math

import numpy as np

from .meshbuf import MeshBuf, add_tube, resample_chain
from .skeleton import TAU


def build_wood(P, par, children, r, rng, seed):
    """返回 (数组字典, 链数)。"""
    n = len(P)
    wood = MeshBuf()

    # ---- chains: follow the thickest child, branch off the others
    chains = []

    def walk(start, first=None):
        chain = [start] if first is None else [first, start]
        cur = start
        while True:
            ch = children[cur]
            if not ch:
                break
            if len(ch) == 1:
                cur = ch[0]
            else:
                cur = max(ch, key=lambda c: r[c])
                for c in ch:
                    if c != cur:
                        walk(c, cur)
            chain.append(cur)
        chains.append(chain)

    walk(0)

    # ---- surface roots
    R0 = r[0]
    root_angles = []
    nroot = 7
    base_a = rng.uniform(0, TAU)
    for j in range(nroot):
        a0 = base_a + j * TAU / nroot + rng.normal(0, 0.22)
        root_angles.append((a0, rng.uniform(0.6, 1.0)))
        L = rng.uniform(1.3, 2.5)
        pts, rad = [], []
        ph = rng.uniform(0, TAU)
        wob = rng.uniform(0.15, 0.45)
        for k in range(9):
            t = k / 8.0
            a = a0 + wob * math.sin(t * 3.0 + ph) * t
            dist = 0.30 * R0 + L * t
            z = 0.30 * (1 - t) ** 1.6 - 0.16 * t
            pts.append([dist * math.cos(a), dist * math.sin(a), z])
            rad.append(R0 * 0.46 * (1 - t) ** 1.25 + 0.018)
        pts = np.array(pts)
        pts[:, 0] += P[0, 0]
        pts[:, 1] += P[0, 1]
        pp, rr = resample_chain(pts, np.array(rad), lambda s, q: 0.06)
        add_tube(wood, pp, rr, 14, cap=True)

    _lump_rng = np.random.default_rng(seed + 5)
    _lumps = [(5, 1.1, 0.045), (9, 2.3, 0.028), (11, 4.1, 0.016)]

    def trunk_mod(V, pts, rr, s):
        z = np.maximum(pts[:, 2], 0.0)[:, None]
        az = np.arctan2(V[..., 1] - pts[:, 1:2], V[..., 0] - pts[:, 0:1])
        flare = 1.0 + 0.95 * np.exp(-z / 0.36)
        lobes = np.zeros_like(az)
        for a0, w in root_angles:
            d = np.angle(np.exp(1j * (az - a0)))
            lobes += w * np.exp(-(d / 0.33) ** 2)
        flare = flare * (1.0 + 0.60 * np.exp(-z / 0.60) * lobes)
        big = np.clip((rr - 0.02) / 0.05, 0.0, 1.0)
        ridge = np.ones_like(az)
        for fq, fs, amp in _lumps:                         # real geometric lumps in the silhouette
            ridge += amp * np.sin(fq * az + _lump_rng.uniform(0, TAU) + fs * s[:, None])
        return rr * flare * (1.0 + (ridge - 1.0) * big)

    for ci, chain in enumerate(chains):
        cp = P[chain]
        cr = r[chain]
        rmax = cr.max()
        if ci == 0:
            nseg = 48
            step = lambda s, q: 0.04 if s < 2.6 else 0.085
            pp, rr = resample_chain(cp, cr, step)
            add_tube(wood, pp, rr, nseg, mod=trunk_mod, cap=True)
        else:
            nseg = 40 if rmax > 0.10 else 24 if rmax > 0.05 else 14 if rmax > 0.02 else 9 if rmax > 0.008 else 6
            pp, rr = resample_chain(cp, cr, lambda s, q: float(np.clip(q * 0.9, 0.05, 0.17)))
            add_tube(wood, pp, rr, nseg, cap=True)

    return wood.arrays(), len(chains)
