# -*- coding: utf-8 -*-
"""参数 schema —— 内核对外的唯一入口。

纯标准库实现，不依赖 numpy / bpy。CLI 校验、MCP 工具声明、文档生成都从这里读，
保证"文档写的、CLI 收的、工具声明的"是同一份定义。

设计约束（面向大模型 Agent 的工具调用）：
  * 参数数量少，类型简单（int / float / bool / enum / list / str）
  * 每个参数都有默认值和明确的取值范围
  * 非法输入不抛异常，返回结构化错误
"""
from __future__ import annotations

# --------------------------------------------------------------------------- 档位
QUALITY = {
    "preview":  {"samples": 24,  "scale": 0.35},
    "standard": {"samples": 64,  "scale": 0.60},
    "final":    {"samples": 200, "scale": 1.00},
}

VIEWS = ("full", "leaf", "trunk")
MODES = ("hybrid", "colonize", "recursive")

# --------------------------------------------------------------------------- 参数
PARAMS = [
    dict(name="seed", type="int", default=21, min=0, max=2 ** 31 - 1,
         desc="随机种子。同一种子的骨架、叶片、材质逐位一致。"
              "批量模式用 seeds，二者互斥。"),
    dict(name="seeds", type="str", default="",
         desc="批量生成。写成 1-12 或 3,8,21 的形式，一次调用生成多棵不同的树，"
              "并输出一张拼图供挑选。与 seed 互斥。"),
    dict(name="mode", type="enum", default="hybrid", choices=MODES,
         desc="骨架模式。hybrid=递归定结构+殖民填细节（默认，最像真树）；"
              "colonize=纯空间殖民，最自然但结构难控；recursive=纯递归分叉，最可控但偏规整。"),
    dict(name="out", type="str", default="out",
         desc="输出目录，相对当前工作目录。"),
    dict(name="blend", type="str", default="tree.blend",
         desc="工程文件名。传空串则不保存 .blend。批量模式下每棵都存到各自的 seed_N 目录。"),
    dict(name="views", type="list", default=[], choices=VIEWS,
         desc="要渲染的机位：full 整树、leaf 叶丛特写、trunk 树干特写。空列表表示只建模不渲染。"),
    dict(name="quality", type="enum", default="standard",
         choices=tuple(QUALITY.keys()),
         desc="渲染档位。preview 约十几秒出小图用于确认形态，final 为交付质量。"),
    dict(name="samples", type="int", default=None, min=1, max=4096,
         desc="Cycles 采样数。不填则用 quality 档位的值。"),
    dict(name="scale", type="float", default=None, min=0.05, max=2.0,
         desc="分辨率缩放。不填则用 quality 档位的值。"),
    dict(name="grass", type="bool", default=False,
         desc="是否生成草地（约 25 万根草叶、125 万顶点）。默认关闭：它让 .blend 体积涨到 90MB 以上、"
              "建模多花几秒，对树木本身没有贡献。只有需要完整场景图时才打开。"),
    dict(name="device", type="enum", default="auto",
         choices=("auto", "optix", "cuda", "cpu"),
         desc="渲染设备。auto 会依次尝试 OptiX、CUDA，都不可用时回退 CPU。"),
    dict(name="leaf_target", type="int", default=32000, min=1000, max=200000,
         desc="目标叶片数量。这是目标值不是硬约束：叶片挂在骨架上，"
              "骨架有多少枝梢由骨架算法决定，所以实际数量会偏离。"
              "返回值 stats.leaves 是实际值，stats.leaf_target_ratio 是实际/目标之比。"),
    dict(name="leaf_scale", type="float", default=1.0, min=0.3, max=3.0,
         desc="叶片尺寸倍率。"),
    dict(name="crown_scale", type="float", default=1.0, min=0.5, max=2.0,
         desc="树冠半径倍率。"),
    dict(name="light", type="str", default="",
         desc="向光性：指向光源的方向，写成 x,y,z（如 1,0,0.6）。留空关闭。"
              "这是确定性环境场，不影响随机性，同种子同光源结果一致。"),
    dict(name="phototropism", type="float", default=0.0, min=0.0, max=1.0,
         desc="向光强度 0~1。0 不偏，1 表示枝条强烈朝光源方向生长。"),
    dict(name="gradient_axis", type="enum", default="z", choices=("x", "y", "z"),
         desc="密度梯度轴。z=上下，x/y=水平方向。"),
    dict(name="gradient", type="float", default=0.0, min=0.0, max=1.0,
         desc="密度梯度强度 0~1。0 为均匀；越大则沿 gradient_axis 一端密、另一端疏。"),
    dict(name="gradient_reverse", type="bool", default=False,
         desc="反转密度梯度方向。"),
    dict(name="check", type="bool", default=True,
         desc="是否运行内置自检（法线朝向、面数、是否含外部贴图等）。"),
]

BY_NAME = {p["name"]: p for p in PARAMS}


# --------------------------------------------------------------------------- 解析
def _convert(spec, raw):
    """把字符串转成目标类型，失败时抛 ValueError。"""
    t = spec["type"]
    if t == "int":
        return int(raw)
    if t == "float":
        return float(raw)
    if t == "bool":
        v = raw.strip().lower()
        if v in ("1", "true", "yes", "on"):
            return True
        if v in ("0", "false", "no", "off"):
            return False
        raise ValueError("布尔值只接受 1/0/true/false")
    if t == "enum":
        if raw not in spec["choices"]:
            raise ValueError("取值必须是 %s 之一" % "/".join(spec["choices"]))
        return raw
    if t == "list":
        items = [s.strip() for s in raw.split(",") if s.strip()]
        bad = [s for s in items if s not in spec["choices"]]
        if bad:
            raise ValueError("未知项 %s，可选项为 %s" % ("/".join(bad), "/".join(spec["choices"])))
        return items
    return raw


def parse_seeds(raw):
    """解析 seeds 参数。支持 "1-12" / "3,8,21" / "1-4,9,20-22"。

    返回 (种子列表, 错误信息或 None)。
    """
    raw = (raw or "").strip()
    if not raw:
        return [], None
    out = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            try:
                lo, hi = int(a), int(b)
            except ValueError:
                return [], "seeds 里的区间 %r 不是整数" % part
            if lo > hi:
                return [], "seeds 区间 %s 起止写反了" % part
            out.extend(range(lo, hi + 1))
        else:
            try:
                out.append(int(part))
            except ValueError:
                return [], "seeds 里的 %r 不是整数" % part
    if not out:
        return [], "seeds 没有解析出任何种子"
    if len(out) > 64:
        return [], "seeds 一次最多 64 棵，当前 %d 棵" % len(out)
    if len(set(out)) != len(out):
        return [], "seeds 里有重复的种子"
    return out, None


def parse_light(raw):
    """解析 light 参数 "x,y,z"。返回 (三元组或 None, 错误信息或 None)。"""
    raw = (raw or "").strip()
    if not raw:
        return None, None
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 3:
        return None, "light 必须写成 x,y,z 三个分量，当前是 %r" % raw
    try:
        v = tuple(float(p) for p in parts)
    except ValueError:
        return None, "light 的分量必须是数字，当前是 %r" % raw
    if all(abs(x) < 1e-9 for x in v):
        return None, "light 三个分量不能全为 0"
    return v, None


def parse(argv):
    """解析 ``key=value`` 形式的参数。

    返回 ``(params, errors)``。errors 为空表示全部合法。
    """
    params, errors, seen = {}, [], set()
    for item in argv:
        if "=" not in item:
            errors.append({"name": item, "message": "参数必须写成 key=value 的形式"})
            continue
        key, raw = item.split("=", 1)
        key = key.strip()
        if key not in BY_NAME:
            errors.append({"name": key, "message": "未知参数，可用参数：%s"
                           % ", ".join(sorted(BY_NAME))})
            continue
        if key in seen:
            errors.append({"name": key, "message": "参数重复给出"})
            continue
        seen.add(key)
        spec = BY_NAME[key]
        if spec["name"] == "light":
            v, err = parse_light(raw)
            if err:
                errors.append({"name": key, "message": err})
            else:
                params[key] = v
            continue
        if spec["name"] == "seeds":
            v, err = parse_seeds(raw)
            if err:
                errors.append({"name": key, "message": err})
            else:
                params[key] = v
            continue
        try:
            val = _convert(spec, raw)
        except ValueError as e:
            errors.append({"name": key, "message": str(e)})
            continue
        if spec["type"] in ("int", "float"):
            lo, hi = spec.get("min"), spec.get("max")
            if (lo is not None and val < lo) or (hi is not None and val > hi):
                errors.append({"name": key, "message": "取值 %s 超出范围 [%s, %s]"
                               % (val, lo, hi)})
                continue
        params[key] = val

    # seeds 与 seed 互斥
    if params.get("seeds"):
        if "seed" in seen:
            errors.append({"name": "seed", "message": "seed 与 seeds 互斥，批量模式只传 seeds"})
        else:
            params["seed"] = params["seeds"][0]

    for spec in PARAMS:
        if spec["name"] not in params and spec["default"] is not None:
            params[spec["name"]] = spec["default"]
    # light 的默认值是空串，统一规整成 None（表示关闭向光）
    if params.get("light") == "":
        params["light"] = None
    if params.get("seeds") == "":
        params["seeds"] = []
    return params, errors


def resolve(params):
    """补齐 samples / scale：显式给了就用显式的，否则取 quality 档位。"""
    out = dict(params)
    q = QUALITY[out.get("quality", "standard")]
    if out.get("samples") is None:
        out["samples"] = q["samples"]
    if out.get("scale") is None:
        out["scale"] = q["scale"]
    out.setdefault("seeds", [])
    out.setdefault("light", None)
    out["gradient_axis"] = {"x": 0, "y": 1, "z": 2}.get(out.get("gradient_axis", "z"), 2)
    return out


def schema_json():
    """导出 JSON 友好的 schema，供 MCP 工具声明或文档生成使用。"""
    return {
        "params": [dict(p) for p in PARAMS],
        "quality_presets": {k: dict(v) for k, v in QUALITY.items()},
        "modes": list(MODES),
    }
