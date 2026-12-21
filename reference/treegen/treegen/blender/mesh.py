# -*- coding: utf-8 -*-
"""numpy 数组 -> Blender 网格对象。

这是内核与 Blender 之间唯一的几何桥梁。
"""
from __future__ import annotations

import numpy as np

try:
    import bpy
except ImportError:                                          # 允许在无 Blender 环境导入本模块
    bpy = None


def build_mesh(name, V, quads=None, tris=None, uv=None, attrs=None):
    """由顶点/面数组创建网格。attrs 形如 {名字: (属性类型, 数组)}。"""
    if bpy is None:
        raise RuntimeError("build_mesh 需要在 Blender 内运行")
    V = np.asarray(V, np.float32)
    nq = 0 if quads is None else len(quads)
    nt = 0 if tris is None else len(tris)
    loops = []
    if nq:
        loops.append(np.asarray(quads, np.int32).ravel())
    if nt:
        loops.append(np.asarray(tris, np.int32).ravel())
    loops = np.concatenate(loops)
    starts = np.concatenate([np.arange(nq, dtype=np.int32) * 4,
                             nq * 4 + np.arange(nt, dtype=np.int32) * 3])
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V))
    me.vertices.foreach_set("co", V.ravel())
    me.loops.add(len(loops))
    me.loops.foreach_set("vertex_index", loops)
    me.polygons.add(nq + nt)
    me.polygons.foreach_set("loop_start", starts)
    try:
        me.polygons.foreach_set("loop_total",
                                np.concatenate([np.full(nq, 4, np.int32), np.full(nt, 3, np.int32)]))
    except Exception:
        pass
    me.update(calc_edges=True)
    if uv is not None:
        uvl = me.uv_layers.new(name="UVMap")
        uvl.data.foreach_set("uv", np.asarray(uv, np.float32).ravel())
    for k, (typ, arr) in (attrs or {}).items():
        a = me.attributes.new(name=k, type=typ, domain='POINT')
        a.data.foreach_set("vector" if typ == 'FLOAT_VECTOR' else "value",
                           np.asarray(arr, np.float32).ravel())
    try:
        me.shade_smooth()
    except Exception:
        me.polygons.foreach_set("use_smooth", np.ones(nq + nt, bool))
    me.validate(verbose=False)
    return me


def new_obj(name, me, coll, mat=None):
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    return ob


def mesh_from_arrays(name, arr, attrs):
    """把内核产出的数组字典转成网格。attrs 说明哪些键要写成顶点属性。"""
    return build_mesh(name, arr["V"], arr.get("quads"), arr.get("tris"), arr.get("uv"), attrs)
