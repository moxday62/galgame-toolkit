# -*- coding: utf-8 -*-
"""内置自检。

把"渲染出来才知道有问题"变成"返回结果里就能看到问题"。每项检查返回
{name, ok, value, expect}，调用方不需要解析日志就能判断结果是否可用。

检查项：
  leaf_normals_up      叶片法线朝上比例（绕序反了会接近 0）
  wood_normals_out     枝干有向体积（负值说明法线朝内）
  no_external_images   工程内是否含外部图片贴图（本工具应为 0）
  triangle_budget      总三角面数（提示性的，不设硬失败）
  has_leaves           叶片数量是否合理
"""
from __future__ import annotations

import numpy as np

from ..core.foliage import LEAF_VERTS

try:
    import bpy
except ImportError:
    bpy = None


def _poly_data(me):
    n = len(me.polygons)
    nor = np.zeros(n * 3, np.float32)
    me.polygons.foreach_get("normal", nor)
    cen = np.zeros(n * 3, np.float32)
    me.polygons.foreach_get("center", cen)
    area = np.zeros(n, np.float32)
    me.polygons.foreach_get("area", area)
    return nor.reshape(-1, 3), cen.reshape(-1, 3), area


def signed_volume(me):
    """有向体积。正值表示法线整体朝外。

    注意：这只对"单个封闭实体"是可靠判据。枝干网格是几百根互相穿插的细管，
    负体积会被放大，所以主判据用 outward_fraction()，本函数只作参考。
    """
    nor, cen, area = _poly_data(me)
    return float((cen * nor).sum(1).__mul__(area).sum() / 3.0)


def _loop_total(me, n):
    """读取每个面的顶点数。取不到（老版本 API）时返回 None。"""
    lt = np.zeros(n, np.int32)
    try:
        me.polygons.foreach_get("loop_total", lt)
    except Exception:
        return None
    return lt


def _islands(me):
    """按共享顶点把面分成连通块。add_tube 生成的每根管是一个独立的块。

    用 numpy 做标签传播（挂接 + 指针跳跃），替代逐面的 Python 并查集：
    面数到几十万时 Python 版本要一秒多，向量化后几十毫秒，结果相同。
    """
    n = len(me.polygons)
    if n == 0:
        return np.zeros(0, np.int64)
    loops = np.zeros(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", loops)
    ls = np.zeros(n, np.int32)
    me.polygons.foreach_get("loop_start", ls)
    lt = _loop_total(me, n)
    nv = len(me.vertices)

    if lt is None or not np.array_equal(ls, np.concatenate([[0], np.cumsum(lt)[:-1]]).astype(np.int32)):
        return _islands_slow(me, loops, ls, n)          # 面的环不连续时退回慢路径

    poly_of_loop = np.repeat(np.arange(n), lt)
    k = np.arange(len(loops)) - ls[poly_of_loop]
    sel = k > 0
    a = loops[ls[poly_of_loop][sel]].astype(np.int64)   # 每个面的第一个顶点
    b = loops[sel].astype(np.int64)                     # 同面的其余顶点

    parent = np.arange(nv, dtype=np.int64)
    while True:
        pa, pb = parent[a], parent[b]
        m = np.minimum(pa, pb)
        new = parent.copy()
        np.minimum.at(new, pa, m)
        np.minimum.at(new, pb, m)
        while True:                                     # 指针跳跃，压平到根
            nn = new[new]
            if np.array_equal(nn, new):
                break
            new = nn
        if np.array_equal(new, parent):
            break
        parent = new

    roots = parent[loops[ls]]
    _, comp = np.unique(roots, return_inverse=True)
    return comp


def _islands_slow(me, loops, ls, n):
    """并查集慢路径：只在面的环不连续或读不到 loop_total 时使用。"""
    lt = np.zeros(n, np.int32)
    me.polygons.foreach_get("loop_total", lt)
    parent = np.arange(len(me.vertices))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(n):
        vs = loops[ls[i]:ls[i] + lt[i]]
        r0 = find(vs[0])
        for v in vs[1:]:
            r = find(v)
            if r != r0:
                parent[r] = r0
    roots = np.array([find(loops[ls[i]]) for i in range(n)])
    _, comp = np.unique(roots, return_inverse=True)
    return comp


def outward_fraction(me):
    """面法线背离所属管子轴线的面积占比。1.0 表示全部朝外。

    做法：按连通块分出每根管，再把每根管沿长度切成小段，每段单独求轴线，
    判断该段的面法线是否背离本段轴线。

    为什么要切段：长管是弯曲的，用整根管的 PCA 主轴当"轴线"在弯处会失准；
    切小段之后每段近似直管，判据才成立。

    逐管判断比整体有向体积可靠得多——枝干网格是几百根互相穿插的细管，
    整体体积的负贡献会被放大。
    """
    nor, cen, area = _poly_data(me)
    if len(cen) == 0:
        return 1.0
    total_area = float(area.sum())
    if total_area <= 0:
        return 1.0
    comp = _islands(me)
    out_area = 0.0
    # 按连通块分组。逐块 np.nonzero(comp == c) 是 O(块数 × 面数)，60 万面时要几秒；
    # 排序后切片是 O(面数)。稳定排序保证块内、块间的处理顺序与旧实现一致。
    comp_order = np.argsort(comp, kind="stable")
    cs = comp[comp_order]
    cuts = np.flatnonzero(np.diff(cs)) + 1
    starts = np.concatenate([[0], cuts])
    ends = np.concatenate([cuts, [len(comp_order)]])
    for s0, e0 in zip(starts, ends):
        idx = comp_order[s0:e0]
        cc = cen[idx]
        if len(idx) < 4:
            continue
        # 面心沿管长方向排布，用主轴投影排序后切成段
        g = cc.mean(axis=0)
        _, _, vt = np.linalg.svd(cc - g, full_matrices=False)
        t = (cc - g) @ vt[0]
        order = idx[np.argsort(t)]
        seg = max(12, min(48, len(order) // 6))
        for s in range(0, len(order), seg):
            sl = order[s:s + seg]
            if len(sl) < 4:
                continue
            sc = cen[sl]
            sg = sc.mean(axis=0)
            d = sc - sg
            if len(sl) > 2:
                _, _, svt = np.linalg.svd(d, full_matrices=False)
                d = d - np.outer(d @ svt[0], svt[0])
            dot = (d * nor[sl]).sum(1)
            out_area += float(area[sl][dot > 0].sum())
    return out_area / total_area


def leaf_up_fraction(me):
    nor, _, _ = _poly_data(me)
    return float((nor[:, 2] > 0).mean())


def triangle_count(me):
    """三角面数。向量化读取，读不到 loop_total 时退回逐面累加。"""
    n = len(me.polygons)
    if n == 0:
        return 0
    lt = _loop_total(me, n)
    if lt is None:
        return int(sum(len(p.vertices) - 2 for p in me.polygons))
    return int((lt - 2).sum())


def run_checks(objs, mode="hybrid", leaf_count=None):
    """objs 是 {名字: 对象}。返回检查结果列表。

    mode 影响法线阈值：纯递归模式的细枝特别细、节点密，圆管互相嵌套较多，
    朝外比例天然低一些，用更宽的容差。

    leaf_count 给出时直接用它（来自内核统计），否则按叶片模板顶点数反推。
    """
    checks = []

    if "Tree_Leaves" in objs:
        frac = leaf_up_fraction(objs["Tree_Leaves"].data)
        checks.append({"name": "leaf_normals_up", "ok": frac > 0.75, "value": round(frac, 4),
                       "expect": "> 0.75"})

    thr = 0.70 if mode == "recursive" else 0.85
    for name, key in (("Tree_Trunk_Branches", "wood_normals_out"), ("Tree_Twigs", "twig_normals_out")):
        if name in objs:
            frac = outward_fraction(objs[name].data)
            checks.append({"name": key, "ok": frac > thr, "value": round(frac, 4),
                       "expect": "> %.2f" % thr})

    imgs = [i.name for i in bpy.data.images if i.source == 'FILE']
    checks.append({"name": "no_external_images", "ok": len(imgs) == 0,
                   "value": len(imgs), "expect": "== 0"})

    if "Tree_Leaves" in objs:
        nleaf = leaf_count if leaf_count is not None \
            else len(objs["Tree_Leaves"].data.vertices) // LEAF_VERTS
        checks.append({"name": "has_leaves", "ok": nleaf > 1000, "value": int(nleaf),
                       "expect": "> 1000"})

    total = sum(triangle_count(o.data) for o in objs.values() if o.type == 'MESH')
    checks.append({"name": "triangle_budget", "ok": True, "value": int(total),
                   "expect": "informational"})
    return checks
