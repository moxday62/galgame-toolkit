"""通用配置、异常与基础类型。"""

from .config import GameConfig
from .plugin import EnginePlugin
from .errors import (
    AssetError,
    AssetNotFoundError,
    ChoiceError,
    ConditionError,
    DuplicateNodeError,
    EngineStateError,
    GalgameError,
    NodeNotFoundError,
    SaveError,
    ScriptError,
)

__all__ = [
    "GameConfig",
    "EnginePlugin",
    "AssetError",
    "AssetNotFoundError",
    "ChoiceError",
    "ConditionError",
    "DuplicateNodeError",
    "EngineStateError",
    "GalgameError",
    "NodeNotFoundError",
    "SaveError",
    "ScriptError",
]
