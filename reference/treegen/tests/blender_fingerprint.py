# -*- coding: utf-8 -*-
"""确定性回归：在 Blender 里跑，核对"同 seed 几何逐位不变"。

    blender -b --factory-startup --python tests/blender_fingerprint.py

做法：生成两棵种子树，对最终写进 Blender 的 float32 顶点序列取 SHA-256，
再跑一遍完整的 build() 核对自检数值与三角面数，全部与
``fingerprint_baseline.json`` 比对。任何一项变了都会打印 FAIL 并以非零码退出。

什么时候用：改了内核的数值路径（骨架、网格、自检）之后。
指纹变了说明几何变了——如果这是有意的，先更新 baseline 再提交。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from treegen import schema                     # noqa: E402
from treegen.blender import build as B         # noqa: E402
from treegen.generate import generate          # noqa: E402

BASELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fingerprint_baseline.json")
STAT_KEYS = ("nodes", "tips", "leaves", "leaf_target_ratio", "trunk_base_radius_m",
             "height_m", "chains", "shoot_nodes", "growth_rounds")


def _fp(arrs):
    h = hashlib.sha256()
    for k in ("wood", "twigs", "leaves", "fallen"):
        h.update(k.encode())
        h.update(np.ascontiguousarray(arrs[k]["V"], dtype="<f4").tobytes())
    return h.hexdigest()[:16]


def main():
    with open(BASELINE, encoding="utf-8") as f:
        base = json.load(f)

    got = {}
    for seed in (21, 7):
        r = generate(seed=seed, grass=False)
        got["seed%d" % seed] = {
            "fp": _fp(r["meshes"]),
            "stats": {k: r["stats"][k] for k in STAT_KEYS},
        }
    params, err = schema.parse(["seed=21", "grass=0", "views=", "blend=", "check=1",
                               "quality=preview"])
    assert not err, err
    res = B.build(schema.resolve(params), os.path.join(ROOT, "mcp_out", "fingerprint"),
                  log=lambda *a: None)
    got["checks"] = {c["name"]: c["value"] for c in res["checks"]}
    got["tris"] = {k: v["triangles"] for k, v in res["objects"].items()}

    bad = []
    for key in ("seed21", "seed7"):
        for field in ("fp", "stats"):
            if base[key][field] != got[key][field]:
                bad.append("%s.%s: %s -> %s" % (key, field, base[key][field], got[key][field]))
    for key in ("checks", "tris"):
        if base[key] != got[key]:
            bad.append("%s: %s -> %s" % (key, base[key], got[key]))

    for key in ("seed21", "seed7"):
        print("  %s 指纹 %s  节点 %s  叶片 %s" % (key, got[key]["fp"],
                                              got[key]["stats"]["nodes"],
                                              got[key]["stats"]["leaves"]))
    print("  自检 %s" % json.dumps(got["checks"], ensure_ascii=False))
    if bad:
        print("FAIL  与 baseline 不一致：")
        for b in bad:
            print("   -", b)
        return 1
    print("PASS  几何与自检数值和 baseline 完全一致")
    return 0


if __name__ == "__main__":
    code = main()
    # Blender 的 --python 不会用返回值当退出码，这里显式退出
    if code:
        sys.exit(code)
