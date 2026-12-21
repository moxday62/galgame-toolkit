"""treegen 程序化树木生成附属工具包：适配登记 + subprocess 薄门面。

本包不导入 treegen 内核（numpy / bpy），只通过外部 CLI 调起；真实建模渲染依赖
外部 Blender 5.x，缺环境时守卫降级，不伪装产物。
"""

from __future__ import annotations

from .adapters import (
    TreegenAdapterProfile,
    get_treegen_adapter,
    list_treegen_adapters,
)
from .runner import TreegenResult, run_treegen

__all__ = [
    "TreegenAdapterProfile",
    "TreegenResult",
    "list_treegen_adapters",
    "get_treegen_adapter",
    "run_treegen",
]
