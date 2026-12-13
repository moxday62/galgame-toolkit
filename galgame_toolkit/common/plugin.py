"""引擎扩展插件基类。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from ..engine import GalGameEngine


class EnginePlugin(ABC):
    """可挂载到引擎的扩展模块。

    典型实现：自动存档、成就系统、埋点统计、剧情变量检查、外部桥接。
    """

    name: str = "engine_plugin"

    def attach(self, engine: "GalGameEngine") -> None:
        self.engine = engine

    def before_jump(self, node_id: str) -> None:
        """跳转节点前触发。"""

    def after_jump(self, frame: Any) -> None:
        """跳转节点后触发。"""

    def on_choice(self, choice_index: int, choice: dict[str, Any]) -> None:
        """玩家选择选项时触发。"""

    def on_save(self, path: str) -> None:
        """存档时触发。"""

    def on_load(self, path: str) -> None:
        """读档时触发。"""

    @abstractmethod
    def teardown(self) -> None:
        """释放插件资源。"""
