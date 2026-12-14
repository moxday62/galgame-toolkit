"""Python Galgame 剧情工具库。

面向 AI 生成剧情节点、分支选择、变量好感度、存档读档与资源演出调用。

分层说明：L0/L1 的纯类型与分析工具在进包时直接导入；引擎装配层（`engine`）
与服务门面（`toolbox`）属于 L2 装配层，改为首次访问时惰性加载，避免只用到
脚本校验/分析等小工具时被迫拉起整条装配链。既有 `from galgame_toolkit import ...`
导入路径保持不变。
"""

from __future__ import annotations

import importlib
from typing import Any

from .common.config import GameConfig
from .common.errors import GalgameError
from .core.dialogue import DialoguePresenter
from .core.history import HistoryViewer
from .core.router import BranchRouter
from .core.state import GameState
from .core.story import StoryNode, StoryScript
from .core.typewriter import TypewriterController
from .core.variable_dict import VariableDefinition, VariableDictionary
from .script_tools import ScriptAnalyzer, ScriptValidator, VariableUsageAnalyzer, ConditionAnalyzer
from .ui.settings import SettingsState

__version__ = "0.15.13"

# 装配层惰性符号：名字 -> (模块路径, 属性名)。
# 首次访问时才 import 对应模块，加载后缓存进模块 globals。
_LAZY: dict[str, tuple[str, str]] = {
    "GalGameEngine": ("galgame_toolkit.engine", "GalGameEngine"),
    "Frame": ("galgame_toolkit.engine", "Frame"),
    "load_script": ("galgame_toolkit.toolbox", "load_script"),
    "load_resources": ("galgame_toolkit.toolbox", "load_resources"),
    "validate_script": ("galgame_toolkit.toolbox", "validate_script"),
    "analyze_script": ("galgame_toolkit.toolbox", "analyze_script"),
    "probe_resources": ("galgame_toolkit.toolbox", "probe_resources"),
    "parse_novel_text": ("galgame_toolkit.toolbox", "parse_novel_text"),
    "parse_novel_file": ("galgame_toolkit.toolbox", "parse_novel_file"),
    "adapt_novel": ("galgame_toolkit.toolbox", "adapt_novel"),
    "export_adapted_script": ("galgame_toolkit.toolbox", "export_adapted_script"),
    "build_render_scene": ("galgame_toolkit.toolbox", "build_render_scene"),
    "create_render_loop": ("galgame_toolkit.toolbox", "create_render_loop"),
}

__all__ = [
    "GameConfig",
    "GalgameError",
    "GameState",
    "StoryNode",
    "StoryScript",
    "TypewriterController",
    "BranchRouter",
    "DialoguePresenter",
    "HistoryViewer",
    "VariableDefinition",
    "VariableDictionary",
    "GalGameEngine",
    "Frame",
    "ScriptValidator",
    "ScriptAnalyzer",
    "VariableUsageAnalyzer",
    "ConditionAnalyzer",
    "SettingsState",
    "load_script",
    "load_resources",
    "validate_script",
    "analyze_script",
    "probe_resources",
    "parse_novel_text",
    "parse_novel_file",
    "adapt_novel",
    "export_adapted_script",
    "build_render_scene",
    "create_render_loop",
]


def __getattr__(name: str) -> Any:
    """PEP 562 惰性加载装配层符号。"""

    lazy = _LAZY.get(name)
    if lazy is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_path, attr = lazy
    value = getattr(importlib.import_module(module_path), attr)
    globals()[name] = value
    return value
