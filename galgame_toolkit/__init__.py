"""Python Galgame 剧情工具库。

面向 AI 生成剧情节点、分支选择、变量好感度、存档读档与资源演出调用。
"""

from .common.config import GameConfig
from .common.errors import GalgameError
from .core.dialogue import DialoguePresenter
from .core.history import HistoryViewer
from .core.router import BranchRouter
from .core.state import GameState
from .core.story import StoryNode, StoryScript
from .core.typewriter import TypewriterController
from .core.variable_dict import VariableDefinition, VariableDictionary
from .engine import Frame, GalGameEngine
from .script_tools import ScriptAnalyzer, ScriptValidator, VariableUsageAnalyzer, ConditionAnalyzer
from .toolbox import (
    adapt_novel,
    analyze_script,
    build_render_scene,
    create_render_loop,
    export_adapted_script,
    load_resources,
    load_script,
    parse_novel_file,
    parse_novel_text,
    probe_resources,
    validate_script,
)
from .ui.settings import SettingsState

__version__ = "0.15.5"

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
