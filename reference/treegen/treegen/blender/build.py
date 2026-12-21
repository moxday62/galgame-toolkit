# -*- coding: utf-8 -*-
"""构建流程：内核 -> Blender 场景 -> 自检 -> 渲染 -> 结构化结果。

在 Blender 进程内运行。返回的 dict 可以直接序列化成 JSON，
调用方（人或模型）不需要读日志就能知道成败、产出和质量问题。

批量模式（seeds 非空）下逐棵重建场景并渲染，最后把各棵的整树图拼成一张
contact sheet，方便调用方一次看到全部形态再挑。
"""
from __future__ import annotations

import os
import time

try:
    import bpy
except ImportError:
    bpy = None

import numpy as np

from .. import generate as _gen
from . import checks as _checks
from . import materials as _mats
from . import scene as _scene
from .mesh import mesh_from_arrays, new_obj


def _mesh_stats(ob):
    me = ob.data
    co = [0.0] * (len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    return {
        "vertices": len(me.vertices),
        "faces": len(me.polygons),
        "triangles": _checks.triangle_count(me),
    }


def _gen_kwargs(params, seed):
    return dict(
        seed=seed,
        mode=params.get("mode", "hybrid"),
        leaf_target=params["leaf_target"],
        leaf_scale=params["leaf_scale"],
        crown_scale=params["crown_scale"],
        grass=params["grass"],
        light=params.get("light"),
        phototropism=params.get("phototropism", 0.0),
        gradient_axis=params.get("gradient_axis", 2),
        gradient_strength=params.get("gradient", 0.0),
        gradient_reverse=params.get("gradient_reverse", False),
    )


def _build_one(params, out_dir, seed, save_blend, log):
    """建一棵树的完整场景。返回结果 dict。"""
    t0 = time.time()
    result = {"ok": False, "seed": seed, "params": dict(params), "outputs": {},
              "warnings": [], "render_devices": {}}

    gen = _gen.generate(**_gen_kwargs(params, seed))
    log("kernel done in %.1fs" % gen["total_seconds"])
    result["stats"] = gen["stats"]
    result["timings"] = dict(gen["timings"])

    sc, coll, env = _scene.setup_scene()
    device, fallback = _scene.setup_render(sc, params["samples"], params["scale"], params["device"])
    result["render_device"] = device
    log("render device:", device)

    m = gen["meshes"]
    objs = {}
    objs["Tree_Trunk_Branches"] = new_obj(
        "Tree_Trunk_Branches",
        mesh_from_arrays("Tree_Wood", m["wood"], {"bark": ('FLOAT_VECTOR', m["wood"]["bark"])}),
        coll, _mats.make_bark_material("Bark", **_mats.BARK_TRUNK))
    objs["Tree_Twigs"] = new_obj(
        "Tree_Twigs",
        mesh_from_arrays("Tree_Twigs", m["twigs"], {"bark": ('FLOAT_VECTOR', m["twigs"]["bark"])}),
        coll, _mats.make_bark_material("TwigBark", **_mats.BARK_TWIG))

    leaf_mat = _mats.make_leaf_material()
    la = m["leaves"]
    objs["Tree_Leaves"] = new_obj(
        "Tree_Leaves",
        mesh_from_arrays("Tree_Leaves", la, {"leaf_rand": ('FLOAT', la["leaf_rand"]),
                                             "leaf_dry": ('FLOAT', la["leaf_dry"])}),
        coll, leaf_mat)

    fa = m["fallen"]
    objs["Fallen_Leaves"] = new_obj(
        "Fallen_Leaves",
        mesh_from_arrays("Fallen_Leaves", fa, {"leaf_rand": ('FLOAT', fa["leaf_rand"]),
                                               "leaf_dry": ('FLOAT', fa["leaf_dry"])}),
        env, leaf_mat)

    gme = bpy.data.meshes.new("Ground")
    s = 1500.0
    gme.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    gme.update()
    objs["Ground"] = new_obj("Ground", gme, env, _mats.make_ground_material())

    if m["grass"] is not None:
        ga = m["grass"]
        objs["Grass"] = new_obj(
            "Grass",
            mesh_from_arrays("Grass", ga, {"grass_rand": ('FLOAT', ga["grass_rand"])}),
            env, _mats.make_grass_material())

    _scene.setup_world(sc)
    cams = _scene.make_cameras(sc, gen["leaf_pos"], gen["crown_c"])
    sc.camera = cams["full"]
    sc["tree_info"] = "procedural tree: %d leaves, %d skeleton nodes, mode=%s" % (
        gen["stats"]["leaves"], gen["stats"]["nodes"], gen["stats"]["mode"])

    result["objects"] = {k: _mesh_stats(v) for k, v in objs.items()}

    if params["check"]:
        result["checks"] = _checks.run_checks(objs, mode=params.get("mode", "hybrid"),
                                              leaf_count=gen["stats"]["leaves"])
        bad = [c for c in result["checks"] if not c["ok"]]
        if bad:
            result["warnings"].append("自检未通过：%s" % ", ".join(c["name"] for c in bad))
    log("scene built")

    os.makedirs(out_dir, exist_ok=True)
    if save_blend and params["blend"]:
        blend_path = os.path.abspath(os.path.join(out_dir, params["blend"]))
        # 覆盖已有工程时 Blender 会自动留一份 .blend1 备份，单个几十 MB。
        # 批量重跑一次就是十几个这种文件，而产物本来就能由参数复现，不需要备份。
        try:
            bpy.context.preferences.filepaths.save_version = 0
        except Exception:
            pass
        bpy.ops.wm.save_as_mainfile(filepath=blend_path, compress=True)
        result["outputs"]["blend"] = blend_path
        log("saved", blend_path)

    for view in params["views"]:
        path = os.path.abspath(os.path.join(out_dir, "render_%s.png" % view))
        t = time.time()
        ok, used, err = _scene.render_view(sc, cams[view], view, path, fallback)
        if ok:
            result["outputs"].setdefault("renders", {})[view] = path
            # "current" = 没走降级链，用的就是当前已配置的设备，直接记成设备名
            result["render_devices"][view] = device if used == "current" else used
            log("rendered %s in %.1fs (%s)" % (view, time.time() - t, used))
            if used not in (device, "current"):
                result["warnings"].append("渲染设备从 %s 降级到 %s" % (device, used))
                # 写进设备缓存：下个进程直接跳过失败的那个，不再白试一次。
                # 只在 auto 模式下记，显式指定 device 时用户自己说了算。
                if params["device"] == "auto":
                    _scene.remember_device(device, used)
                device = used
                # 必须回写：否则 render_device 报的是 setup 选中的设备，
                # 而真正出图的是降级后的那个，调用方会被误导。
                result["render_device"] = device
        else:
            result["warnings"].append("渲染 %s 失败：%s" % (view, err))
            result["ok"] = False

    result["timings"]["total"] = round(time.time() - t0, 2)
    if params["check"]:
        result["ok"] = not any(not c["ok"] for c in result["checks"])
    else:
        result["ok"] = True
    return result


def _contact_sheet(paths, out_path, cols=None, tile=560):
    """把多张图拼成一张网格图。返回 (是否成功, 尺寸或错误)。"""
    if not paths:
        return False, "没有可拼的图"
    try:
        imgs = []
        for p in paths:
            im = bpy.data.images.load(p)
            w, h = im.size
            k = float(tile) / max(w, h)
            nw, nh = max(1, int(w * k)), max(1, int(h * k))
            im.scale(nw, nh)
            px = np.zeros(nw * nh * 4, np.float32)
            im.pixels.foreach_get(px)
            imgs.append(px.reshape(nh, nw, 4))
            bpy.data.images.remove(im)
        n = len(imgs)
        cols = cols or min(4, n)
        rows = (n + cols - 1) // cols
        H = max(i.shape[0] for i in imgs)
        W = max(i.shape[1] for i in imgs)
        gap = 6
        sheet = np.zeros((rows * H + (rows + 1) * gap, cols * W + (cols + 1) * gap, 4), np.float32)
        sheet[..., 3] = 1.0
        for i, im in enumerate(imgs):
            r, c = i // cols, i % cols
            y0 = (rows - 1 - r) * (H + gap) + gap          # blender 行序自下而上
            x0 = c * (W + gap) + gap
            hh, ww = im.shape[:2]
            sheet[y0:y0 + hh, x0:x0 + ww] = im
        out = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0], alpha=False)
        out.pixels.foreach_set(sheet.ravel())
        out.filepath_raw = out_path
        out.file_format = 'PNG'
        out.save()
        bpy.data.images.remove(out)
        return True, [sheet.shape[1], sheet.shape[0]]
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)


def build(params, out_dir, log=lambda *a: None):
    """按参数建好场景。批量模式下返回多棵树的结果。

    返回结果 dict。批量模式在顶层多一个 trees 列表和 contact_sheet 路径。
    """
    if bpy is None:
        raise RuntimeError("build() 必须在 Blender 内运行")

    seeds = params.get("seeds") or []
    if not seeds:
        return _build_one(params, out_dir, params["seed"], True, log)

    # ---- 批量模式
    t0 = time.time()
    trees = []
    views = list(params["views"]) or ["full"]
    if "full" not in views:
        # 拼图只能用整树图。不补上的话每棵都只渲染别的机位，最后一张都拼不出来。
        views.append("full")
        log("批量模式自动补上 full 机位用于拼图")
    base_params = dict(params)
    # 设备降级在第一棵树渲染时就确定了，后续直接沿用，避免每棵都重试一遍 OptiX
    forced_device = None
    for i, sd in enumerate(seeds):
        log("=== tree %d/%d  seed=%d ===" % (i + 1, len(seeds), sd))
        sub_dir = os.path.join(out_dir, "seed_%d" % sd)
        # 批量时每棵都渲染 full 视图用于拼图；其余视图只在第一棵上渲染
        p = dict(base_params)
        p["views"] = views if i == 0 else ["full"] if "full" in views else []
        if forced_device:
            p["device"] = forced_device.lower()
        r = _build_one(p, sub_dir, sd, True, log)
        if forced_device is None:
            for w in r["warnings"]:
                if w.startswith("渲染设备从") and "降级到" in w:
                    forced_device = w.split("降级到")[-1].strip()
                    break
        trees.append(r)

    full_paths = [t["outputs"].get("renders", {}).get("full") for t in trees]
    full_paths = [p for p in full_paths if p]
    sheet_path = os.path.abspath(os.path.join(out_dir, "contact_sheet.png"))
    ok, info = _contact_sheet(full_paths, sheet_path)

    result = {
        "ok": all(t["ok"] for t in trees),
        "batch": True,
        "seeds": seeds,
        "params": dict(params),
        "trees": trees,
        "outputs": {},
        "warnings": [],
        "timings": {"total": round(time.time() - t0, 2)},
    }
    if ok:
        result["outputs"]["contact_sheet"] = sheet_path
        result["contact_sheet_size"] = info
        log("contact sheet:", sheet_path)
    else:
        result["warnings"].append("拼图失败：%s" % info)
    for t in trees:
        result["warnings"].extend(t["warnings"])
    return result
