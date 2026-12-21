# -*- coding: utf-8 -*-
"""网格缓冲区与管状体生成。纯 numpy，不依赖 bpy。

MeshBuf 只攒数组；真正创建 Blender 网格由适配层负责。
"""
from __future__ import annotations

import numpy as np

from .skeleton import TAU, normalize, perp_with_angle


class MeshBuf:
    """累积顶点 / 四边形 / 三角形 / UV / 顶点属性，最后一次性拼成数组。"""

    def __init__(self):
        self.V, self.Q, self.T = [], [], []
        self.QUV, self.TUV, self.BK = [], [], []
        self.nv = 0

    def add(self, V, quads, tris, quv, tuv, bark):
        self.V.append(V)
        self.Q.append(quads + self.nv)
        self.QUV.append(quv.reshape(-1, 2))
        self.BK.append(bark)
        if tris is not None:
            self.T.append(tris + self.nv)
            self.TUV.append(tuv.reshape(-1, 2))
        self.nv += len(V)

    def arrays(self):
        """返回 dict：V / quads / tris / uv / bark。"""
        return {
            "V": np.concatenate(self.V),
            "quads": np.concatenate(self.Q),
            "tris": np.concatenate(self.T) if self.T else None,
            "uv": np.concatenate(self.QUV + (self.TUV if self.TUV else [])),
            "bark": np.concatenate(self.BK),
        }

    def is_empty(self):
        return not self.V


def add_tube(buf, pts, radii, nseg, mod=None, cap=True):
    """沿折线生成一根圆管。mod 是可选的半径调制函数 (V, pts, r, s) -> r。"""
    pts = np.asarray(pts, float)
    radii = np.asarray(radii, float)
    m = len(pts)
    T = np.empty_like(pts)
    T[1:-1] = pts[2:] - pts[:-2]
    T[0] = pts[1] - pts[0]
    T[-1] = pts[-1] - pts[-2]
    T = normalize(T)
    N = np.empty_like(pts)
    N[0] = perp_with_angle(T[0], 0.0)
    for i in range(1, m):
        v = N[i - 1] - np.dot(N[i - 1], T[i]) * T[i]
        N[i] = v / max(np.linalg.norm(v), 1e-9)
    Bv = np.cross(T, N)
    th = np.arange(nseg) * TAU / nseg
    ct, st = np.cos(th), np.sin(th)
    dirs = ct[None, :, None] * N[:, None, :] + st[None, :, None] * Bv[:, None, :]
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    r = np.repeat(radii[:, None], nseg, axis=1)
    V = pts[:, None, :] + dirs * r[:, :, None]
    if mod is not None:
        r = mod(V, pts, r, s)
        V = pts[:, None, :] + dirs * r[:, :, None]
    bark = np.stack([r * ct[None, :], r * st[None, :], np.repeat(s[:, None], nseg, axis=1)], axis=-1)

    u = np.arange(nseg + 1) / nseg
    uv = np.stack([np.repeat(u[None, :], m, 0), np.repeat((s / 0.5)[:, None], nseg + 1, 1)], -1)
    i = np.arange(m - 1)[:, None]
    k = np.arange(nseg)[None, :]
    k1 = (k + 1) % nseg
    quads = np.stack([i * nseg + k, i * nseg + k1, (i + 1) * nseg + k1, (i + 1) * nseg + k], -1).reshape(-1, 4)
    quv = np.stack([uv[i, k], uv[i, k + 1], uv[i + 1, k + 1], uv[i + 1, k]], -2).reshape(-1, 4, 2)
    tris = tuv = None
    if cap:
        apex = pts[-1] + T[-1] * radii[-1] * 1.3
        V = np.concatenate([V.reshape(-1, 3), apex[None]], 0)
        bark = np.concatenate([bark.reshape(-1, 3), [[0.0, 0.0, s[-1] + radii[-1]]]], 0)
        ai = m * nseg
        last = (m - 1) * nseg
        tris = np.stack([last + k, last + k1, np.full_like(k, ai)], -1).reshape(-1, 3)
        ap_uv = np.stack([np.full(nseg, 0.5), np.full(nseg, (s[-1] + radii[-1]) / 0.5)], -1)
        tuv = np.stack([uv[m - 1, k], uv[m - 1, k + 1], ap_uv[None]], -2).reshape(-1, 3, 2)
    buf.add(V.reshape(-1, 3), quads, tris, quv, tuv, bark.reshape(-1, 3))


def resample_chain(P, R, step_fn):
    """Catmull-Rom 过节点折线，按自适应步长重采样。"""
    P = np.asarray(P, float)
    R = np.asarray(R, float)
    m = len(P)
    if m == 2:
        dense = np.linspace(P[0], P[1], 9)
        dr = np.linspace(R[0], R[1], 9)
    else:
        dense, dr = [], []
        for i in range(m - 1):
            p0 = P[max(i - 1, 0)]
            p1, p2 = P[i], P[i + 1]
            p3 = P[min(i + 2, m - 1)]
            for t in np.linspace(0, 1, 7, endpoint=False):
                q = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                           + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)
                dense.append(q)
                dr.append(R[i] + (R[i + 1] - R[i]) * t)
        dense.append(P[-1])
        dr.append(R[-1])
        dense, dr = np.array(dense), np.array(dr)
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1))])
    keep = [0]
    acc = 0.0
    for i in range(1, len(dense)):
        acc += s[i] - s[i - 1]
        if acc >= step_fn(s[i], dr[i]) or i == len(dense) - 1:
            keep.append(i)
            acc = 0.0
    return dense[keep], dr[keep]
