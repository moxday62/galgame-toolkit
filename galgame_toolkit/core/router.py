from __future__ import annotations

from typing import Any

from ..common.errors import ChoiceError
from .state import GameState


class BranchRouter:
    """处理选项效果、变量变化、标签写入与结局判定。"""

    SPECIAL_EFFECT_KEYS = {"flag", "remove_flag", "variables", "add_variables"}

    def __init__(self, state: GameState):
        self.state = state

    def apply_effects(self, effects: dict[str, Any]) -> None:
        affection = effects.get("affection")
        if affection is not None:
            self.state.add_var("affection", affection)

        flag = effects.get("flag")
        if flag:
            self.state.add_flag(flag)

        remove_flag = effects.get("remove_flag")
        if remove_flag:
            self.state.remove_flag(remove_flag)

        for key, value in effects.get("variables", {}).items():
            self.state.set_var(key, value)

        for key, delta in effects.get("add_variables", {}).items():
            self.state.add_var(key, delta)

    def choose(self, choice: dict[str, Any]) -> str:
        self.apply_effects(choice.get("effects", {}))
        if "next" not in choice:
            raise ChoiceError("选项必须包含 next 节点 ID")
        return choice["next"]

    def resolve_default_next(self, node_next: str | None, effects: dict[str, Any]) -> str | None:
        self.apply_effects(effects)
        return node_next

    def evaluate_ending(self, thresholds: dict[str, int] | None = None) -> str:
        thresholds = thresholds or {
            "good": 8,
            "bad": -3,
        }
        affection = self.state.get_var("affection", 0)
        if affection >= thresholds["good"]:
            return "good_ending"
        if affection <= thresholds["bad"]:
            return "bad_ending"
        return "normal_ending"
