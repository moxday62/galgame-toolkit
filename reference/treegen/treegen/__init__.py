# -*- coding: utf-8 -*-
"""treegen —— 程序化树木生成内核。

分层结构：
  treegen.core.*    纯 numpy 内核（骨架、枝干、叶片、地面），不依赖 Blender
  treegen.generate  内核总入口，产出 numpy 数组
  treegen.blender.* Blender 适配层（网格、材质、场景、渲染、自检）
  treegen.schema    参数 schema 与校验
  treegen.cli       命令行入口
  treegen.mcp_server MCP 服务器（stdio，零第三方依赖）

三种骨架模式：
  hybrid     递归分叉定结构 + 空间殖民填细节（默认，最像真树）
  colonize   纯空间殖民（最自然，但结构难精确控制）
  recursive  纯递归分叉（最可控，但容易长得规整稀疏）

内核可以在没有 Blender 的环境里单独使用：
    from treegen.generate import generate
    result = generate(seed=21, mode="hybrid", grass=False)
    print(result["stats"])

参数全部有默认值，零参数即可运行：
    python -m treegen
"""
from __future__ import annotations

__version__ = "0.5.2"
