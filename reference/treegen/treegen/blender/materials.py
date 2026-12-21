# -*- coding: utf-8 -*-
"""材质：全部程序化，不使用任何外部图片贴图。

树皮  —— Voronoi 裂纹 + 噪声凹凸，坐标来自自定义顶点属性 bark
叶片  —— UV 上的数学条纹画叶脉，逐叶随机属性控制深浅与枯黄
地面  —— 程序噪声 + 树根附近的裸土
草叶  —— 逐草随机属性 + UV 渐变
"""
from __future__ import annotations

try:
    import bpy
except ImportError:
    bpy = None


def _link(nt, a, b):
    nt.links.new(a, b)


def _math(nt, op, a, b=None, c=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            _link(nt, v, n.inputs[i])
    return n.outputs[0]


def _mix(nt, fac, a, b, blend='MIX'):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = 'RGBA'
    n.blend_type = blend
    n.clamp_factor = True
    for idx, v in ((0, fac), (6, a), (7, b)):
        if isinstance(v, (int, float)):
            n.inputs[idx].default_value = v
        elif isinstance(v, tuple):
            n.inputs[idx].default_value = (v[0], v[1], v[2], 1.0)
        else:
            _link(nt, v, n.inputs[idx])
    return n.outputs[2]


def _ramp(nt, fac, stops):
    n = nt.nodes.new("ShaderNodeValToRGB")
    cr = n.color_ramp
    cr.elements[0].position = stops[0][0]
    cr.elements[0].color = (*stops[0][1], 1.0)
    cr.elements[1].position = stops[-1][0]
    cr.elements[1].color = (*stops[-1][1], 1.0)
    for p, c in stops[1:-1]:
        e = cr.elements.new(p)
        e.color = (*c, 1.0)
    _link(nt, fac, n.inputs[0])
    return n.outputs["Color"]


def _smooth(nt, v, lo, hi):
    n = nt.nodes.new("ShaderNodeMapRange")
    n.interpolation_type = 'SMOOTHSTEP'
    n.inputs["From Min"].default_value = lo
    n.inputs["From Max"].default_value = hi
    _link(nt, v, n.inputs["Value"])
    return n.outputs["Result"]


def _noise(nt, vec, scale, detail=8.0, rough=0.6, distortion=0.0):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    n.inputs["Distortion"].default_value = distortion
    if vec is not None:
        _link(nt, vec, n.inputs["Vector"])
    return n


def _vmath(nt, op, a, b=None, scale=None):
    n = nt.nodes.new("ShaderNodeVectorMath")
    n.operation = op
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, tuple):
            n.inputs[i].default_value = v
        else:
            _link(nt, v, n.inputs[i])
    if scale is not None:
        n.inputs["Scale"].default_value = scale
    return n.outputs[0]


# --------------------------------------------------------------------------- 树皮
def make_bark_material(name, base_stops, bump_strength=1.0, lichen=0.35):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "bark"
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 0.20)       # stretch along the branch
    _link(nt, attr.outputs["Vector"], mp.inputs["Vector"])

    # warp the coordinates so the furrows meander instead of running dead straight
    nd = _noise(nt, mp.outputs["Vector"], 4.5, 3.0, 0.5, 0.0)
    warp = _vmath(nt, 'SCALE', _vmath(nt, 'SUBTRACT', nd.outputs["Color"], (0.5, 0.5, 0.5)), scale=0.11)
    coord = _vmath(nt, 'ADD', mp.outputs["Vector"], warp)

    vor = nt.nodes.new("ShaderNodeTexVoronoi")               # big plates / furrows
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs["Scale"].default_value = 26.0
    _link(nt, coord, vor.inputs["Vector"])
    vor2 = nt.nodes.new("ShaderNodeTexVoronoi")              # fine cracks
    vor2.feature = 'DISTANCE_TO_EDGE'
    vor2.inputs["Scale"].default_value = 62.0
    _link(nt, coord, vor2.inputs["Vector"])
    crack = _math(nt, 'SUBTRACT', 1.0, _smooth(nt, vor.outputs["Distance"], 0.0, 0.13))
    crack2 = _math(nt, 'SUBTRACT', 1.0, _smooth(nt, vor2.outputs["Distance"], 0.0, 0.10))

    n1 = _noise(nt, coord, 14.0, 10.0, 0.66, 0.8)
    fine = _noise(nt, coord, 75.0, 6.0, 0.7, 0.0)
    base = _ramp(nt, n1.outputs[0], base_stops)
    cracks = _math(nt, 'MAXIMUM', crack, _math(nt, 'MULTIPLY', crack2, 0.45))
    col = _mix(nt, _math(nt, 'MULTIPLY', cracks, 0.9), base, (0.008, 0.006, 0.005))
    col = _mix(nt, _math(nt, 'MULTIPLY', fine.outputs[0], 0.32), col, (0.150, 0.118, 0.085))

    tc = nt.nodes.new("ShaderNodeTexCoord")
    lich = _noise(nt, tc.outputs["Object"], 1.7, 6.0, 0.55, 0.3)
    lmask = _smooth(nt, lich.outputs[0], 0.60, 0.72)
    col = _mix(nt, _math(nt, 'MULTIPLY', lmask, lichen), col, (0.26, 0.29, 0.20))

    height = _math(nt, 'ADD', _math(nt, 'MULTIPLY', vor.outputs["Distance"], 0.9),
                   _math(nt, 'MULTIPLY', n1.outputs[0], 0.5))
    height = _math(nt, 'ADD', height, _math(nt, 'MULTIPLY', fine.outputs[0], 0.16))
    height = _math(nt, 'SUBTRACT', height, _math(nt, 'MULTIPLY', crack2, 0.12))
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.05
    _link(nt, height, bump.inputs["Height"])
    _link(nt, bump.outputs["Normal"], bsdf.inputs["Normal"])
    _link(nt, col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.92
    bsdf.inputs["Specular IOR Level"].default_value = 0.22
    _link(nt, bsdf.outputs[0], out.inputs["Surface"])
    return mat


# --------------------------------------------------------------------------- 叶片
def make_leaf_material():
    mat = bpy.data.materials.new("Leaf")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
    mixs = nt.nodes.new("ShaderNodeMixShader")

    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "UVMap"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    _link(nt, uvn.outputs["UV"], sep.inputs[0])
    u, v = sep.outputs["X"], sep.outputs["Y"]
    du = _math(nt, 'ABSOLUTE', _math(nt, 'SUBTRACT', u, 0.5))
    vc = _math(nt, 'SUBTRACT', _math(nt, 'MULTIPLY', v, 9.0), _math(nt, 'MULTIPLY', du, 8.0))
    vf = _math(nt, 'FRACT', vc)
    side = _math(nt, 'SUBTRACT', 1.0, _smooth(nt, vf, 0.0, 0.17))
    mid = _math(nt, 'SUBTRACT', 1.0, _smooth(nt, du, 0.0, 0.05))
    blade = _smooth(nt, v, 0.10, 0.17)
    veins = _math(nt, 'MAXIMUM', _math(nt, 'MULTIPLY', side, 0.40), mid)
    veins = _math(nt, 'MULTIPLY', veins, blade)

    a_rnd = nt.nodes.new("ShaderNodeAttribute")
    a_rnd.attribute_name = "leaf_rand"
    a_dry = nt.nodes.new("ShaderNodeAttribute")
    a_dry.attribute_name = "leaf_dry"
    base = _ramp(nt, a_rnd.outputs["Fac"], [
        (0.00, (0.010, 0.042, 0.008)),
        (0.30, (0.020, 0.080, 0.012)),
        (0.62, (0.042, 0.130, 0.018)),
        (0.86, (0.095, 0.185, 0.024)),
        (1.00, (0.180, 0.245, 0.034))])
    col = _mix(nt, _math(nt, 'MULTIPLY', veins, 0.42), base, (0.26, 0.36, 0.10))
    drycol = _ramp(nt, a_dry.outputs["Fac"], [(0.0, (0.20, 0.22, 0.03)), (0.5, (0.36, 0.22, 0.04)),
                                              (1.0, (0.20, 0.10, 0.04))])
    col = _mix(nt, a_dry.outputs["Fac"], col, drycol)
    col = _mix(nt, _math(nt, 'MULTIPLY', _math(nt, 'SUBTRACT', 1.0, blade), 0.85), col, (0.17, 0.17, 0.05))

    geo = nt.nodes.new("ShaderNodeNewGeometry")
    back = geo.outputs["Backfacing"]
    col = _mix(nt, _math(nt, 'MULTIPLY', back, 0.55), col, _mix(nt, 0.5, col, (0.22, 0.30, 0.13)))

    _link(nt, col, bsdf.inputs["Base Color"])
    _link(nt, _math(nt, 'ADD', 0.36, _math(nt, 'MULTIPLY', back, 0.25)), bsdf.inputs["Roughness"])
    bsdf.inputs["Specular IOR Level"].default_value = 0.55

    tcol = _mix(nt, 0.45, col, (0.42, 0.55, 0.06))
    _link(nt, tcol, trans.inputs["Color"])

    nz = _noise(nt, None, 260.0, 3.0, 0.5, 0.0)
    hgt = _math(nt, 'SUBTRACT', _math(nt, 'MULTIPLY', nz.outputs[0], 0.12), veins)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.004
    _link(nt, hgt, bump.inputs["Height"])
    _link(nt, bump.outputs["Normal"], bsdf.inputs["Normal"])
    _link(nt, bump.outputs["Normal"], trans.inputs["Normal"])

    mixs.inputs[0].default_value = 0.34
    _link(nt, bsdf.outputs[0], mixs.inputs[1])
    _link(nt, trans.outputs[0], mixs.inputs[2])
    _link(nt, mixs.outputs[0], out.inputs["Surface"])
    return mat


# --------------------------------------------------------------------------- 地面
def make_ground_material():
    mat = bpy.data.materials.new("Ground")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    n1 = _noise(nt, geo.outputs["Position"], 0.45, 7.0, 0.6, 0.4)
    n2 = _noise(nt, geo.outputs["Position"], 7.0, 8.0, 0.7, 0.0)
    n3 = _noise(nt, geo.outputs["Position"], 60.0, 5.0, 0.7, 0.0)
    f = _math(nt, 'ADD', _math(nt, 'MULTIPLY', n1.outputs[0], 0.55), _math(nt, 'MULTIPLY', n2.outputs[0], 0.45))
    col = _ramp(nt, f, [(0.25, (0.010, 0.016, 0.003)), (0.50, (0.018, 0.030, 0.005)),
                        (0.75, (0.034, 0.046, 0.008))])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    _link(nt, geo.outputs["Position"], sep.inputs[0])
    flat = nt.nodes.new("ShaderNodeCombineXYZ")
    _link(nt, sep.outputs["X"], flat.inputs["X"])
    _link(nt, sep.outputs["Y"], flat.inputs["Y"])
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = 'LENGTH'
    _link(nt, flat.outputs[0], ln.inputs[0])
    soil = _math(nt, 'SUBTRACT', 1.0, _smooth(nt, ln.outputs["Value"], 0.9, 3.2))
    soil = _math(nt, 'MULTIPLY', soil, _smooth(nt, n2.outputs[0], 0.25, 0.7))
    col = _mix(nt, _math(nt, 'MULTIPLY', soil, 0.8), col, (0.055, 0.040, 0.026))
    _link(nt, col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.95
    bsdf.inputs["Specular IOR Level"].default_value = 0.05
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.05
    _link(nt, _math(nt, 'ADD', n2.outputs[0], _math(nt, 'MULTIPLY', n3.outputs[0], 0.5)), bump.inputs["Height"])
    _link(nt, bump.outputs["Normal"], bsdf.inputs["Normal"])
    _link(nt, bsdf.outputs[0], out.inputs["Surface"])
    return mat


def make_grass_material():
    mat = bpy.data.materials.new("Grass")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
    mixs = nt.nodes.new("ShaderNodeMixShader")
    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "UVMap"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    _link(nt, uvn.outputs["UV"], sep.inputs[0])
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = "grass_rand"
    col = _ramp(nt, a.outputs["Fac"], [(0.0, (0.020, 0.060, 0.010)), (0.5, (0.050, 0.120, 0.018)),
                                       (1.0, (0.130, 0.190, 0.035))])
    col = _mix(nt, _math(nt, 'MULTIPLY', sep.outputs["Y"], 0.55), col, (0.11, 0.19, 0.03))
    _link(nt, col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.5
    _link(nt, _mix(nt, 0.4, col, (0.3, 0.45, 0.06)), trans.inputs["Color"])
    mixs.inputs[0].default_value = 0.3
    _link(nt, bsdf.outputs[0], mixs.inputs[1])
    _link(nt, trans.outputs[0], mixs.inputs[2])
    _link(nt, mixs.outputs[0], out.inputs["Surface"])
    return mat


# --------------------------------------------------------------------------- 预设
BARK_TRUNK = dict(base_stops=[(0.25, (0.022, 0.014, 0.009)), (0.55, (0.085, 0.052, 0.030)),
                              (0.85, (0.170, 0.125, 0.085))], bump_strength=1.0, lichen=0.16)
BARK_TWIG = dict(base_stops=[(0.25, (0.050, 0.036, 0.020)), (0.6, (0.120, 0.095, 0.050)),
                             (0.9, (0.170, 0.160, 0.080))], bump_strength=0.4, lichen=0.0)
