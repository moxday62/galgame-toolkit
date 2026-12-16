"""只读依赖方向审计：解析包内相对导入，按 L0/L1/L2 标注跨层方向。

分层（单包内）：
  L0 common: 底座，不依赖业务模块
  L1 纯工具域: core events visual rig assets script_tools ui(纯数据/布局)
  L2 装配层:  render story_builder engine loop toolbox cli
规则: L0 不可依赖 L1/L2；L1 不可依赖 L2；L2 可依赖 L1。
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "galgame_toolkit"

L0 = {"common"}
L2 = {"render", "story_builder", "engine", "loop", "toolbox", "cli", "mcp"}
# 其余目录归入 L1

IMPORT_RE = re.compile(r"^from\s+(\.+)([A-Za-z0-9_./]*)\s+import\s+(.*)$")


def layer(module_parts: list[str]) -> str:
    if not module_parts:
        return "root"
    top = module_parts[0]
    if top in L0:
        return "L0"
    if top in L2:
        return "L2"
    return "L1"


def resolve(source_file: Path, dots: str, rel: str) -> list[str]:
    rel_parts = [p for p in rel.split("/") if p]
    depth = len(dots) - 1
    # 文件所在目录（相对包根）
    file_dir = source_file.parent.relative_to(ROOT).parts
    base = list(file_dir)
    # dots=1 -> 同目录；dots=2 -> 上一级
    cut = depth
    if cut > 0:
        base = base[:-cut]
    return base + rel_parts


rows = []
for f in ROOT.rglob("*.py"):
    if f.name == "__init__.py":
        pass
    source_mod = list(f.relative_to(ROOT).parts)
    if f.name != "__init__.py":
        source_mod[-1] = source_mod[-1].rsplit(".", 1)[0]
    src_layer = layer(source_mod)
    for line in f.read_text(encoding="utf-8").splitlines():
        m = IMPORT_RE.match(line.strip())
        if not m:
            continue
        dots, rel, names = m.group(1), m.group(2), m.group(3)
        tgt = resolve(f, dots, rel)
        tgt_layer = layer(tgt)
        rows.append((f.relative_to(ROOT).as_posix(), src_layer, ".".join(tgt), tgt_layer, names.strip()))

# 方向判定
def violation(src: str, tgt: str) -> bool:
    order = {"L0": 0, "L1": 1, "L2": 2}
    if src == "root" or tgt == "root":
        return False
    return order[tgt] < order[src]  # 目标比源更底层 = 反向


print("=== 反向/可疑依赖（源层 -> 目标层） ===")
viol = [r for r in rows if violation(r[1], r[3])]
for src, sl, tgt, tl, names in sorted(viol):
    print(f"[{sl}->{tl}] {src}  ->  {tgt}   ({names[:40]})")

print()
print("=== 按模块统计跨 L2 引用（L1/L0 -> L2） ===")
cross = [r for r in rows if r[3] == "L2" and r[1] in ("L0", "L1")]
for src, sl, tgt, tl, names in sorted(cross):
    print(f"[{sl}->L2] {src} -> {tgt}")

print()
print(f"总相对导入条数: {len(rows)}; 反向/可疑: {len(viol)}")
