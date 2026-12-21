# -*- coding: utf-8 -*-
"""小枝与叶片。

叶片是真实网格：锯齿叶缘、主脉折痕、叶尖下垂、边缘波浪、叶柄。
每片 10×5 = 50 个顶点，绕序保证法线朝上（+N 一侧为叶面）。
"""
from __future__ import annotations

import math

import numpy as np

from .meshbuf import MeshBuf, add_tube
from .skeleton import DOWN, TAU, UP, normalize, perp_with_angle


def build_twigs_and_leaves(P, par, r, dtip, rng, tp):
    """返回 (小枝数组字典, 叶柄位置, 叶片朝向, 下垂量)。

    leaf_target 是**目标值而非硬约束**：叶片挂在骨架上，骨架有多少枝梢是
    骨架算法定的，所以实际叶片数只能在一定范围内跟随。返回值里带
    actual/target 的比例，调用方能看到偏离了多少。
    """
    n = len(P)
    twigs = MeshBuf()
    LO, LA, LD = [], [], []
    shoot = [i for i in range(1, n) if dtip[i] < tp.shoot_len and r[i] < tp.shoot_max_r]
    n_shoot = max(len(shoot), 1)
    # 每个 shoot 平均长 1.85 根小枝，每根小枝 3 个挂点 + 1 个顶端，
    # 每个挂点基础 1 片、另按 p_extra 概率再加 1 片。
    # 所以"每 shoot 的叶片数" ≈ 1.85 × (3 × (1 + p_extra) + 1)。
    # 反解 p_extra 让总叶数贴近目标，再 clip 到 [0, 1]——clip 到 0 会让枝条光秃，
    # clip 到 1 是每挂点 2 片，再密就不像真叶了。
    per_shoot = tp.leaf_target / n_shoot
    p_extra = float(np.clip((per_shoot / 1.85 - 4.0) / 3.0, 0.0, 1.0))
    # 目标远高于骨架能承载的量时，靠加挂点密度补；远低于时靠抽稀 shoot 补
    if p_extra >= 1.0 and per_shoot > 1.85 * 7.0:
        shoot_keep = 1.0
        extra_per_anchor = int(min(4, round((per_shoot / (1.85 * 4.0)) - 1.0)))
    elif per_shoot < 1.85 * 4.0:
        shoot_keep = float(np.clip(per_shoot / (1.85 * 4.0), 0.08, 1.0))
        extra_per_anchor = 0
    else:
        shoot_keep = 1.0
        extra_per_anchor = 0
    for i in shoot:
        if shoot_keep < 1.0 and rng.random() > shoot_keep:
            continue
        T = normalize(P[i] - P[par[i]])
        ntw = 1 + int(rng.random() < 0.60) + int(rng.random() < 0.25)
        base_a = rng.uniform(0, TAU)
        for t in range(ntw):
            ang = base_a + t * 2.39996 + rng.normal(0, 0.3)
            rad = perp_with_angle(T, ang)
            d = normalize(0.45 * T + 0.90 * rad + 0.35 * UP + rng.normal(0, 0.15, 3))
            L = rng.uniform(0.18, 0.52)
            pts = [P[i].copy()]
            dd = d
            for k in range(3):
                dd = normalize(dd + 0.12 * DOWN + 0.18 * rad + rng.normal(0, 0.12, 3))
                pts.append(pts[-1] + dd * (L / 3.0))
            pts = np.array(pts)
            rr = np.linspace(max(0.0034, r[i] * 0.55), 0.0017, 4)
            add_tube(twigs, pts, rr, 5, cap=True)
            for k in range(1, 4):
                for _ in range(1 + extra_per_anchor + int(rng.random() < p_extra)):
                    radk = perp_with_angle(dd, rng.uniform(0, TAU))
                    LO.append(pts[k])
                    LA.append(normalize(0.85 * radk + 0.65 * dd + 0.25 * UP))
                    LD.append(rng.uniform(0.25, 1.0))
            LO.append(pts[3])
            LA.append(normalize(dd + 0.2 * UP))
            LD.append(rng.uniform(0.1, 0.5))
        if rng.random() < 0.4:
            radk = perp_with_angle(T, rng.uniform(0, TAU))
            LO.append(P[i])
            LA.append(normalize(0.8 * radk + 0.6 * T + 0.2 * UP))
            LD.append(rng.uniform(0.3, 0.9))
    return twigs.arrays(), np.array(LO), np.array(LA), np.array(LD), len(shoot)


# ---- leaf blade template -----------------------------------------------------
TB = np.array([0.05, 0.20, 0.36, 0.52, 0.68, 0.84, 0.95])
ROWS_T = np.concatenate([[0.0, 0.11], 0.12 + 0.88 * TB, [1.0]])
_w = 2.6 * TB ** 0.6 * (1 - TB) ** 1.1 / 0.863
ROWS_HW = np.concatenate([[0.012, 0.010], 0.27 * _w, [0.0015]])
TOOTH = np.array([0, 0, 1, -1, 1, -1, 1, -1, 1, 0], float)      # serration, per row
COLS_W = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])
NR, NC = len(ROWS_T), len(COLS_W)
_edge = (np.abs(COLS_W) == 1.0)[None, :]
_tb = np.clip((ROWS_T - 0.12) / 0.88, 0.0, 1.0)
LX = ROWS_T[:, None] + _edge * (TOOTH[:, None] > 0) * 0.035
LY = COLS_W[None, :] * ROWS_HW[:, None] * (1.0 + _edge * TOOTH[:, None] * 0.11)
LZF = np.abs(COLS_W)[None, :] * ROWS_HW[:, None]
LZC = -(_tb ** 2) * 0.5
LZW = ROWS_HW[:, None] * np.abs(COLS_W)[None, :] * np.sin(_tb[:, None] * 3.0 * math.pi)
LZW2 = ROWS_HW[:, None] * np.abs(COLS_W)[None, :] * np.cos(_tb[:, None] * 3.0 * math.pi)
LEAF_UV = np.stack([np.repeat(((COLS_W + 1) / 2)[None, :], NR, 0), np.repeat(ROWS_T[:, None], NC, 1)], -1)
_qi, _qk = np.meshgrid(np.arange(NR - 1), np.arange(NC - 1), indexing='ij')
# winding chosen so the face normal is +N (upper side of the blade)
LEAF_QUADS = np.stack([_qi * NC + _qk, (_qi + 1) * NC + _qk, (_qi + 1) * NC + _qk + 1, _qi * NC + _qk + 1], -1).reshape(-1, 4)
LEAF_QUV = np.stack([LEAF_UV[_qi, _qk], LEAF_UV[_qi + 1, _qk], LEAF_UV[_qi + 1, _qk + 1], LEAF_UV[_qi, _qk + 1]], -2).reshape(-1, 2)

LEAF_VERTS = NR * NC
LEAF_FACES = (NR - 1) * (NC - 1)


def leaf_frames(rng, A, droop):
    """给每片叶子定朝向：叶尖按 droop 下垂，再加一点随机滚转。"""
    A = normalize(A)
    up = UP[None, :] + rng.normal(0, 0.28, A.shape)
    Nn = normalize(up - (up * A).sum(-1, keepdims=True) * A)
    c, s = np.cos(droop)[:, None], np.sin(droop)[:, None]
    A2 = normalize(A * c - Nn * s)             # tip hangs down
    N2 = Nn * c + A * s
    roll = rng.uniform(-0.45, 0.45, len(A))[:, None]
    N3 = normalize(N2 * np.cos(roll) + np.cross(A2, N2) * np.sin(roll))
    return A2, N3


def leaf_arrays(O, A, Nn, sizes, rnd, dry, rng):
    """把叶片模板按每片叶子的朝向/尺寸/形变展开成网格数组。

    返回 dict：V / quads / uv / leaf_rand / leaf_dry。
    """
    n = len(O)
    A = normalize(A)
    Nn = normalize(Nn - (Nn * A).sum(-1, keepdims=True) * A)
    Sd = np.cross(Nn, A)
    M = np.stack([A, Sd, Nn], axis=-1)
    fold = rng.uniform(0.06, 0.36, n)
    curl = rng.uniform(0.05, 0.55, n)
    wamp = rng.uniform(0.0, 0.10, n)
    ph = rng.uniform(0, TAU, n)
    local = np.empty((n, NR, NC, 3))
    local[..., 0] = LX[None] * sizes[:, None, None]
    local[..., 1] = LY[None] * sizes[:, None, None]
    local[..., 2] = (fold[:, None, None] * LZF[None] + curl[:, None, None] * LZC[None, :, None]
                     + wamp[:, None, None] * (LZW[None] * np.sin(ph)[:, None, None]
                                              + LZW2[None] * np.cos(ph)[:, None, None])) * sizes[:, None, None]
    W = O[:, None, None, :] + np.einsum('nrcj,nij->nrci', local, M)
    quads = (LEAF_QUADS[None] + (np.arange(n) * NR * NC)[:, None, None]).reshape(-1, 4)
    uv = np.tile(LEAF_QUV, (n, 1))
    return {
        "V": W.reshape(-1, 3),
        "quads": quads,
        "uv": uv,
        "leaf_rand": np.repeat(rnd, NR * NC),
        "leaf_dry": np.repeat(dry, NR * NC),
    }


def sample_leaf_attrs(n, rng, tp):
    """每片叶子的尺寸、颜色随机值、枯黄程度。"""
    sizes = rng.uniform(tp.leaf_len[0], tp.leaf_len[1], n)
    rnd = rng.beta(2.3, 2.3, n)
    dry = np.where(rng.random(n) < 0.05, rng.uniform(0.3, 0.75, n), rng.uniform(0.0, 0.08, n))
    return sizes, rnd, dry
