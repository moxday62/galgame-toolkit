from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..core.expression import evaluate_condition


@dataclass
class EventRule:
    event_name: str
    conditions: list[dict[str, Any]]
    target_node: str | None = None
    effects: dict[str, Any] | None = None


class EventRuleEngine:
    """按事件名匹配条件规则。"""

    def __init__(self, rules: list[EventRule] | None = None):
        self.rules = rules or []

    def add(self, rule: EventRule) -> None:
        self.rules.append(rule)

    def match(self, event_name: str, variables: dict[str, Any], flags: set[str]) -> list[EventRule]:
        matched: list[EventRule] = []
        for rule in self.rules:
            if rule.event_name != event_name:
                continue
            if all(evaluate_condition(condition, variables, flags) for condition in rule.conditions):
                matched.append(rule)
        return matched
