# -*- coding: utf-8 -*-
"""最近邻查询后端。

骨架生长每轮都要问"离这个吸引点最近的节点是哪个"，这是整个内核唯一的
性能热点。为了让内核能在 Blender 之外运行（纯 numpy），这里做了后端选择：

  mathutils  —— Blender 自带的 kdtree，速度快，与历史结果逐位一致
  scipy      —— Blender 之外若装了 scipy，用 cKDTree
  numpy      —— 兜底，分块暴力计算，不依赖任何外部库

注意：三者对"距离"的浮点精度处理不同（mathutils 内部用单精度存坐标），
所以**只有在 mathutils 后端下结果才与基准逐位一致**。另外两种后端可能
在个别临界情况下选出不同的最近节点，导致树形有细微差别。
"""
from __future__ import annotations

import numpy as np

_BACKEND = None


def available_backend():
    """返回当前可用的后端名，探测结果会被缓存。"""
    global _BACKEND
    if _BACKEND is not None:
        return _BACKEND
    try:
        from mathutils import kdtree  # noqa: F401
        _BACKEND = "mathutils"
    except Exception:
        try:
            from scipy.spatial import cKDTree  # noqa: F401
            _BACKEND = "scipy"
        except Exception:
            _BACKEND = "numpy"
    return _BACKEND


class NNIndex:
    """对一组点建索引，支持批量查询最近点。"""

    def __init__(self, points, backend=None):
        self.points = np.asarray(points, dtype=np.float64)
        self.backend = backend or available_backend()
        self._kd = None
        self._tree = None
        if self.backend == "mathutils":
            from mathutils import kdtree
            kd = kdtree.KDTree(len(self.points))
            for i, p in enumerate(self.points):
                kd.insert((p[0], p[1], p[2]), i)
            kd.balance()
            self._kd = kd
        elif self.backend == "scipy":
            from scipy.spatial import cKDTree
            self._tree = cKDTree(self.points)

    def query(self, queries):
        """返回 (索引数组, 距离数组)。"""
        q = np.asarray(queries, dtype=np.float64)
        if len(q) == 0:
            return np.zeros(0, np.int64), np.zeros(0, np.float64)
        if self.backend == "mathutils":
            idx = np.empty(len(q), np.int64)
            dist = np.empty(len(q), np.float64)
            find = self._kd.find
            for j in range(len(q)):
                _, i, d = find(q[j])
                idx[j] = i
                dist[j] = d
            return idx, dist
        if self.backend == "scipy":
            d, i = self._tree.query(q)
            return np.asarray(i, np.int64), np.asarray(d, np.float64)
        # numpy 分块暴力：一次算太多会吃掉几百 MB 内存
        idx = np.empty(len(q), np.int64)
        dist = np.empty(len(q), np.float64)
        step = 512
        for s in range(0, len(q), step):
            chunk = q[s:s + step]
            d = np.linalg.norm(chunk[:, None, :] - self.points[None, :, :], axis=2)
            i = np.argmin(d, axis=1)
            idx[s:s + step] = i
            dist[s:s + step] = d[np.arange(len(chunk)), i]
        return idx, dist
