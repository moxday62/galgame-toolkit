from __future__ import annotations

from typing import Any, Callable

from ..core.state import GameState


class EventTrigger:
    """注册并检查剧情触发器。

    示例：
        trigger = EventTrigger(state)
        trigger.on("met_luna", lambda: ...)
        trigger.check("met_luna")
    """

    def __init__(self, state: GameState):
        self.state = state
        self._handlers: dict[str, list[Callable[[], None]]] = {}

    def on(self, event_name: str, handler: Callable[[], None]) -> None:
        self._handlers.setdefault(event_name, []).append(handler)

    def fire(self, event_name: str) -> None:
        for handler in self._handlers.get(event_name, []):
            handler()

    def check_flag(self, flag: str) -> bool:
        return self.state.has_flag(flag)

    def check_variable(self, key: str, operator: str, target: Any) -> bool:
        actual = self.state.get_var(key)
        if operator == "==":
            return actual == target
        if operator == "!=":
            return actual != target
        if operator == ">=":
            return actual >= target
        if operator == "<=":
            return actual <= target
        if operator == ">":
            return actual > target
        if operator == "<":
            return actual < target
        raise ValueError(f"未知比较符: {operator}")
