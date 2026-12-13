"""核心状态、剧情、路由、对话、回滚与历史模块。"""

from .dialogue import DialoguePresenter
from .history import HistoryRecord, HistoryViewer
from .router import BranchRouter
from .rollback import RollbackEntry, RollbackManager
from .state import GameState, StateSnapshot
from .story import StoryNode, StoryScript
from .variable_dict import VariableDefinition, VariableDictionary

__all__ = [
    "GameState",
    "StateSnapshot",
    "StoryNode",
    "StoryScript",
    "BranchRouter",
    "DialoguePresenter",
    "HistoryViewer",
    "HistoryRecord",
    "RollbackManager",
    "RollbackEntry",
    "VariableDefinition",
    "VariableDictionary",
]
