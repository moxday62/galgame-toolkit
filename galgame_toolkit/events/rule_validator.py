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
            target = rule.target_node
            if target is None:
                # 无跳转目标：纯效果规则，合法占位，不记缺失。
                continue
            if not target or target not in script.nodes:
                report.missing_targets.append(target if target else "(空目标节点)")
        return report
