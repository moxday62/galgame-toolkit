# -*- coding: utf-8 -*-
"""内核总入口：给定参数，产出一整套 numpy 数组。

这一层完全不知道 Blender 的存在。它可以被任何 Python 环境调用，
也可以直接移植到其他语言（骨架部分是纯数值逻辑）。

三种骨架模式（mode 参数）：
  hybrid     默认。递归分叉定结构 + 空间殖民填细节，两条路线的长处合起来
  colonize   纯空间殖民：最自然，但结构难精确控制
  recursive  纯递归分叉：最可控，但容易长得规整
"""
from __future__ import annotations

import hashlib
import time

import numpy as np

from .core import field, foliage, ground, skeleton, wood
from .core.hybrid import grow_hybrid
from .core.nn import available_backend
from .core.recursive import RecursiveParams, grow_recursive, truncate_skeleton
from .core.skeleton import TreeParams

MODES = ("hybrid", "colonize", "recursive")


def _make_recursive_params(**kw):
    rp = RecursiveParams()
    for k, v in kw.items():
        # 只判 None：light 可能是 numpy 数组，不能用 == 比较
        if v is None:
            continue
        if isinstance(v, str) and v == "":
            continue
        if hasattr(rp, k):
            setattr(rp, k, v)
    return rp


def _mesh_fingerprint(meshes):
    """顶点坐标指纹（SHA-256）。

    取的是最终写进 Blender 的 float32 顶点序列，所以"指纹相同"等价于
    "几何逐位相同"。用它验证"同 seed 可复现"这句话，比对统计数字可靠得多。
    """
    h = hashlib.sha256()
    for key in ("wood", "twigs", "leaves", "fallen", "grass"):
        arr = meshes.get(key)
        if arr is None:
            continue
        h.update(key.encode("ascii"))
        h.update(np.ascontiguousarray(arr["V"], dtype="<f4").tobytes())
    return h.hexdigest()


def generate(seed=21, mode="hybrid", leaf_target=32000, leaf_scale=1.0, crown_scale=1.0,
             grass=False, progress=None, light=None, phototropism=0.0, light_reach=0.0,
             gradient_axis=2, gradient_strength=0.0, gradient_reverse=False,
             gradient_curve=1.0, recursive=None, tp_overrides=None):
    """生成一棵树。

    progress 是 0~1 的生长进度（None 等同 1.0）：
      三种模式都按"到根的路径长度"裁剪骨架，结构不变，所以同一 seed 的幼树和成树
      是同一棵树的不同阶段；colonize / hybrid 额外按比例限制殖民轮数。
      设为 1.0（默认）时不做任何裁剪。

    返回 dict，包含：
      stats    形态统计（节点数、枝梢数、主干半径、树高、叶片数、顶点指纹等）
      meshes   各部件的 numpy 数组（wood / twigs / leaves / fallen / grass）
      leaf_pos 叶片位置数组，供特写机位取景用
      timings  各阶段耗时
    """
    if mode not in MODES:
        raise ValueError("mode 必须是 %s 之一" % "/".join(MODES))
    prog = 1.0 if progress is None else float(progress)
    if not 0.0 < prog <= 1.0:
        raise ValueError("progress 必须在 (0, 1] 之间，当前 %r" % progress)

    t0 = time.time()
    tp = TreeParams().scaled(crown_scale=crown_scale, leaf_scale=leaf_scale,
                             leaf_target=leaf_target)
    if tp_overrides:
        for k, v in tp_overrides.items():
            if hasattr(tp, k) and v is not None:
                setattr(tp, k, v)
    rng = np.random.default_rng(seed)
    timings = {}

    rp = _make_recursive_params(
        light=field.light_dir_from(light), phototropism=phototropism,
        light_reach=light_reach, gradient_axis=gradient_axis,
        gradient_strength=gradient_strength, gradient_reverse=gradient_reverse,
        gradient_curve=gradient_curve, **(recursive or {}))

    # 1. skeleton
    t = time.time()
    if mode == "colonize":
        P, par, alive_left, rounds = skeleton.grow_skeleton(
            rng, tp, progress=None, max_rounds=max(1, int(500 * prog)))
    elif mode == "recursive":
        # 纯递归模式下没有殖民算法兜底，必须靠自己的深度长出细枝。
        # 约束全部放开（骨架自己就要长满树冠），但要给够深度和衰减比，
        # 否则要么太稀、要么失控长高。
        rp_rec = _make_recursive_params(**{**{k: getattr(rp, k) for k in rp.__dataclass_fields__},
                                           "max_depth": 6,
                                           "seg": 0.17, "min_length": 0.22,
                                           "length_decay": 0.74,
                                           "confine_to_crown": False,
                                           "crown_r": tuple(v * 1.35 for v in rp.crown_r)})
        P, par = grow_recursive(rng, rp_rec, progress=prog)
        alive_left, rounds = 0, 1
    else:
        P, par, alive_left, rounds = grow_hybrid(rng, tp, rp, progress=prog)
    if prog < 1.0 and mode != "recursive":
        # 殖民类模式先长完再按路径长度裁剪：骨架结构不变，只是"还没长到位"，
        # 这样同一 seed 的幼树和成树是同一棵树的不同阶段。
        P, par = truncate_skeleton(P, par, prog)
    P, children, r, dtip = skeleton.smooth_and_measure(P, par, tp)
    timings["skeleton"] = round(time.time() - t, 3)

    # 2. wood
    t = time.time()
    wood_arr, n_chains = wood.build_wood(P, par, children, r, rng, seed)
    timings["wood"] = round(time.time() - t, 3)

    # 3. twigs + leaf anchors
    t = time.time()
    twig_arr, LO, LA, LD, n_shoot = foliage.build_twigs_and_leaves(P, par, r, dtip, rng, tp)
    timings["twigs"] = round(time.time() - t, 3)

    # 4. leaves
    t = time.time()
    n = len(LO)
    sizes, rnd, dry = foliage.sample_leaf_attrs(n, rng, tp)
    A, Nn = foliage.leaf_frames(rng, LA, LD)
    leaf_arr = foliage.leaf_arrays(LO, A, Nn, sizes, rnd, dry, rng)
    timings["leaves"] = round(time.time() - t, 3)

    # 5. ground
    t = time.time()
    fallen_arr = ground.fallen_leaves_arrays(rng, 650)
    grass_arr = ground.grass_arrays(rng, 110000, 140000) if grass else None
    timings["ground"] = round(time.time() - t, 3)

    stats = skeleton.skeleton_stats(P, children, r)
    meshes = {
        "wood": wood_arr,
        "twigs": twig_arr,
        "leaves": leaf_arr,
        "fallen": fallen_arr,
        "grass": grass_arr,
    }
    stats.update({
        "leaves": int(n),
        "leaf_target": int(tp.leaf_target),
        "leaf_target_ratio": round(float(n) / max(int(tp.leaf_target), 1), 3),
        "fallen_leaves": 650,
        "chains": int(n_chains),
        "shoot_nodes": int(n_shoot),
        "growth_rounds": int(rounds),
        "attraction_points_left": int(alive_left),
        "seed": int(seed),
        "mode": mode,
        "progress": prog,
        "nn_backend": available_backend(),
        "mesh_sha256": _mesh_fingerprint(meshes),
    })
    return {
        "stats": stats,
        "meshes": meshes,
        "leaf_pos": LO,
        "crown_c": np.asarray(tp.crown_c, float),
        "timings": timings,
        "total_seconds": round(time.time() - t0, 3),
    }
