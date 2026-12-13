"""事件规则与剧情节点的引用检查。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core.story import StoryScript
from ..events.conditions import EventRule


@dataclass
class RuleReferenceReport:
    rules: list[dict[str, Any]] = field(default_factory=list)
    missing_targets: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rules": self.rules,
            "missing_targets": self.missing_targets,
        }


class RuleReferenceValidator:
    """检查事件规则跳转目标是否存在。"""

    def validate(self, rules: list[EventRule], script: StoryScript) -> RuleReferenceReport:
        report = RuleReferenceReport()
        for rule in rules:
            report.rules.append(
                {
                    "event_name": rule.event_name,
                    "target_node": rule.target_node,
                    "conditions": rule.conditions,
                    "effects": rule.effects or {},
                }
            )
            if rule.target_node and rule.target_node not in script.nodes:
                report.missing_targets.append(rule.target_node)
        return report
