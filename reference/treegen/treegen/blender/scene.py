# -*- coding: utf-8 -*-
"""场景搭建：集合、渲染设置、天空与太阳、相机。

渲染设备的选择逻辑集中在这里。已知部分显卡（如 RTX 4050）OptiX 内核
编译会失败，所以 auto 模式会在渲染真正报错时自动降级到 CUDA / CPU，
而不是只在初始化时探测一次。

降级结果会写进一个缓存文件（默认 ``tree/.device_cache.json``）：下一个进程
读到后直接把已知不可用的设备从候选链里剔掉，不再白试一次失败的渲染。
缓存带 Blender 版本、显卡名和 30 天有效期，任何一项对不上就当它不存在；
写不进去也不影响渲染。可用环境变量 ``TREEGEN_DEVICE_CACHE`` 改路径，
把它指向 ``/dev/null`` 之类的不可写路径即可彻底关掉缓存。
"""
from __future__ import annotations

import json
import math
import os
import time

import numpy as np

try:
    import bpy
    from mathutils import Vector
except ImportError:
    bpy = None
    Vector = None

from .materials import _link

VIEWS = {
    "full": (1600, 2000),
    "leaf": (1920, 1280),
    "trunk": (1600, 1280),
}

SUN_AZ = -112.0
SUN_EL = 41.0


def setup_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'
    coll = bpy.data.collections.new("Tree")
    sc.collection.children.link(coll)
    env = bpy.data.collections.new("Environment")
    sc.collection.children.link(env)
    return sc, coll, env


def _try_device(sc, kind):
    """尝试切到指定计算设备，成功返回 True。"""
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = kind
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == kind)
    sc.cycles.device = 'GPU'


# --------------------------------------------------------------------------- 设备缓存
CACHE_PATH = os.environ.get("TREEGEN_DEVICE_CACHE") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    ".device_cache.json")
CACHE_TTL = 30 * 24 * 3600


def _gpu_names():
    """当前机器上参与渲染的显卡名，用作缓存的校验键。"""
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.get_devices()
        return sorted({d.name for d in prefs.devices if d.type in ("OPTIX", "CUDA")})
    except Exception:
        return []


def _read_cache():
    """读缓存。过期、Blender 版本或显卡对不上、文件坏了，一律当作没有。"""
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            c = json.load(f)
    except Exception:
        return None
    if not isinstance(c, dict):
        return None
    try:
        if time.time() - float(c.get("ts", 0)) > CACHE_TTL:
            return None
    except (TypeError, ValueError):
        return None
    if c.get("blender") != bpy.app.version_string:
        return None
    if c.get("gpus") != _gpu_names():
        return None
    return c


def remember_device(failed, good):
    """记下 failed 渲染不了、good 可以，下次新进程直接跳过 failed。

    任何异常都吞掉：缓存只是省时间的优化，写不进去不该让渲染失败。
    """
    if not failed or not good or failed.upper() == good.upper():
        return
    try:
        cur = _read_cache() or {}
        bad = {str(b).upper() for b in (cur.get("bad") or [])}
        bad.add(failed.upper())
        bad.discard(good.upper())
        data = {"blender": bpy.app.version_string, "gpus": _gpu_names(),
                "good": good.upper(), "bad": sorted(bad), "ts": time.time()}
        tmp = CACHE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CACHE_PATH)
    except Exception:
        pass


def _auto_chain():
    """auto 模式的候选链：默认 OptiX → CUDA → CPU，按缓存剔除已知不可用的。

    返回 (候选链, 命中的缓存或 None)。
    """
    chain = ["OPTIX", "CUDA", "CPU"]
    c = _read_cache()
    if not c:
        return chain, None
    bad = {str(b).upper() for b in (c.get("bad") or [])}
    good = str(c.get("good") or "").upper()
    kept = [t for t in chain if t not in bad]
    if good in kept and kept[0] != good:
        kept.remove(good)
        kept.insert(0, good)
    if "CPU" not in kept:
        kept.append("CPU")
    return kept or ["CPU"], c


def setup_render(sc, samples, scale, device="auto"):
    """配置 Cycles。返回 (实际设备名, 候选降级链)。"""
    sc.render.engine = 'CYCLES'
    cache = None
    if device == "cpu":
        chain = ["CPU"]
    elif device != "auto":
        chain = [device.upper(), "CUDA", "CPU"]
    else:
        chain, cache = _auto_chain()
    used = "CPU"
    for t in chain:
        if t == "CPU":
            break
        try:
            _try_device(sc, t)
            used = t
            break
        except Exception:
            continue
    if used == "CPU":
        sc.cycles.device = 'CPU'
    if cache is not None:
        # 只为日志：说明这次是吃缓存直接选中的，没有重新试错
        skipped = ",".join(cache.get("bad") or []) or "无"
        print("[treegen] 渲染设备缓存命中：%s（跳过 %s）" % (used, skipped))
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    try:
        sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    sc.cycles.max_bounces = 8
    sc.cycles.diffuse_bounces = 4
    sc.cycles.glossy_bounces = 3
    sc.cycles.transmission_bounces = 6
    sc.cycles.transparent_max_bounces = 8
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = 'PNG'
    try:
        sc.view_settings.view_transform = 'AgX'
        sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    sc.render.resolution_percentage = int(100 * scale)
    rest = [t for t in chain if t != used]
    return used, rest


def setup_world(sc, sun_az=SUN_AZ, sun_el=SUN_EL):
    w = bpy.data.worlds.new("Sky")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = 'MULTIPLE_SCATTERING'
    sky.sun_disc = False
    sky.sun_elevation = math.radians(sun_el)
    sky.sun_rotation = math.radians(sun_az - 90.0)
    try:
        sky.aerosol_density = 0.5
        sky.ozone_density = 2.0
    except Exception:
        pass
    bg.inputs["Strength"].default_value = 0.30
    _link(nt, sky.outputs[0], bg.inputs["Color"])
    _link(nt, bg.outputs[0], out.inputs["Surface"])

    sun = bpy.data.lights.new("Sun", 'SUN')
    sun.energy = 5.2
    sun.angle = math.radians(1.6)
    sun.color = (1.0, 0.955, 0.89)
    ob = bpy.data.objects.new("Sun", sun)
    sc.collection.objects.link(ob)
    S = Vector((math.cos(math.radians(sun_el)) * math.cos(math.radians(sun_az)),
                math.cos(math.radians(sun_el)) * math.sin(math.radians(sun_az)),
                math.sin(math.radians(sun_el))))
    ob.rotation_euler = S.to_track_quat('Z', 'Y').to_euler()


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def make_camera(sc, name, loc, target, lens, fstop=None):
    cam = bpy.data.cameras.new(name)
    cam.lens = lens
    cam.clip_start = 0.05
    cam.clip_end = 5000
    ob = bpy.data.objects.new(name, cam)
    sc.collection.objects.link(ob)
    ob.location = loc
    look_at(ob, target)
    if fstop:
        cam.dof.use_dof = True
        cam.dof.aperture_fstop = fstop
        cam.dof.focus_distance = (Vector(target) - Vector(loc)).length
    return ob


def make_cameras(sc, leaf_pos, crown_c):
    """三个机位：整树、树干特写、叶丛特写。

    叶丛特写取受光侧最外层的叶子，保证逆光时能透出黄绿色。
    """
    cams = {}
    cams["full"] = make_camera(sc, "Cam_Full", (11.0, -17.0, 1.8), (0.2, 0.0, 4.55), 50.0)
    cams["trunk"] = make_camera(sc, "Cam_Trunk", (2.5, -3.3, 0.85), (0.05, 0.0, 0.95), 35.0, fstop=6.3)

    sa = math.radians(SUN_AZ + 70.0)          # side-lit: lit faces + glowing translucent edges
    cd_leaf = np.array([math.cos(sa), math.sin(sa), 0.0])
    d = leaf_pos[:, :2] - crown_c[:2]
    score = (d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)) @ cd_leaf[:2]
    cand = np.nonzero((leaf_pos[:, 2] > 4.2) & (leaf_pos[:, 2] < 6.2))[0]
    order = cand[np.argsort(score[cand])]
    tgt = leaf_pos[order[int(len(order) * 0.995)]]
    loc = tgt + cd_leaf * 2.6 + np.array([0.0, 0.0, -0.30])
    cams["leaf"] = make_camera(sc, "Cam_Leaf", tuple(loc), tuple(tgt), 85.0, fstop=8.0)
    return cams


def render_view(sc, cam, view, path, fallback):
    """渲染一个机位。设备报错时按 fallback 链降级重试。

    返回 (是否成功, 实际使用的设备, 错误信息或 None)。
    """
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = VIEWS[view]
    sc.render.filepath = path
    errors = []
    for kind in [None] + list(fallback):
        if kind is not None:
            try:
                if kind == "CPU":
                    sc.cycles.device = 'CPU'
                else:
                    _try_device(sc, kind)
            except Exception as e:
                errors.append("%s: %s" % (kind, e))
                continue
        try:
            bpy.ops.render.render(write_still=True)
            return True, (kind or "current"), None
        except RuntimeError as e:
            errors.append("%s: %s" % (kind or "current", e))
    return False, None, "; ".join(errors)
