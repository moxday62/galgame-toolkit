"""脚本结构概览工具。

在不执行剧情的前提下，汇总节点、结局、变量、条件和资源引用，方便 AI 或人工做接入前检查。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core.expression import extract_variable_keys
from ..core.router import BranchRouter
from ..core.story import StoryScript
from .analyzer import ScriptAnalyzer
from .condition_report import ConditionAnalyzer
from .resource_report import ScriptResourceCollector
from .validator import ScriptValidator
from .variable_report import VariableUsageAnalyzer


@dataclass
class ScriptOverview:
    """脚本静态概览结果。"""

    total_nodes: int
    end_nodes: list[str]
    reachable_nodes: list[str]
    unreachable_nodes: list[str]
    variables_used: list[str]
    variables_initialized: list[str]
    conditions: list[dict[str, Any]]
    referenced_characters: list[dict[str, Any]]
    referenced_backgrounds: list[str]
    referenced_cg: list[str]
    referenced_audio: list[str]
    referenced_ui: list[str]
    type_conflicts: list[str] = field(default_factory=list)
    constant_true: list[str] = field(default_factory=list)
    constant_false: list[str] = field(default_factory=list)
    impossible_comparisons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_nodes": self.total_nodes,
            "end_nodes": self.end_nodes,
            "reachable_nodes": self.reachable_nodes,
            "unreachable_nodes": self.unreachable_nodes,
            "variables_used": self.variables_used,
            "variables_initialized": self.variables_initialized,
            "conditions": self.conditions,
            "referenced_characters": self.referenced_characters,
            "referenced_backgrounds": self.referenced_backgrounds,
            "referenced_cg": self.referenced_cg,
            "referenced_audio": self.referenced_audio,
            "referenced_ui": self.referenced_ui,
            "type_conflicts": self.type_conflicts,
            "constant_true": self.constant_true,
            "constant_false": self.constant_false,
            "impossible_comparisons": self.impossible_comparisons,
            "warnings": self.warnings,
        }


class ScriptOverviewBuilder:
    """汇总脚本结构、变量、条件和资源引用。"""

    def build(self, script: StoryScript, start_node: str | None = None) -> ScriptOverview:
        analysis = ScriptAnalyzer().analyze(script, start_node)
        resource_report = ScriptResourceCollector().collect(script)
        validation = ScriptValidator().validate(script)
        variable_report = VariableUsageAnalyzer().analyze(script)
        condition_report = ConditionAnalyzer().analyze(script)

        variables_used: set[str] = set()
        variables_initialized = set(script.initial_variables)
        conditions: list[dict[str, Any]] = []

        for node in script.nodes.values():
            special = BranchRouter.SPECIAL_EFFECT_KEYS
            variables_initialized.update(
                key for key in node.effects_before if key not in special
            )
            variables_initialized.update(
                key for key in node.effects if key not in special
            )
            variables_initialized.update(
                key for key in node.effects_after if key not in special
            )

            for condition in node.conditions:
                conditions.append({"node_id": node.id, **condition})
                variables_used.update(extract_variable_keys(condition))

            for text in [node.speaker, node.text]:
                variables_used.update(self._template_keys(text))

            for choice in node.choices:
                for condition in choice.get("conditions", []):
                    conditions.append({"node_id": node.id, "choice_text": choice.get("text", ""), **condition})
                    variables_used.update(extract_variable_keys(condition))
                variables_used.update(self._template_keys(choice.get("text", "")))
                variables_initialized.update(
                    key for key in choice.get("effects", {}) if key not in special
                )

        return ScriptOverview(
            total_nodes=analysis.total_nodes,
            end_nodes=analysis.end_nodes,
            reachable_nodes=sorted(
                node_id for node_id in script.nodes if node_id not in analysis.unreachable_nodes
            ),
            unreachable_nodes=analysis.unreachable_nodes,
            variables_used=sorted(variables_used),
            variables_initialized=sorted(variables_initialized),
            conditions=conditions,
            referenced_characters=resource_report.characters,
            referenced_backgrounds=resource_report.backgrounds,
            referenced_cg=resource_report.cg,
            referenced_audio=resource_report.audio,
            referenced_ui=resource_report.ui_references,
            type_conflicts=variable_report.type_conflicts,
            constant_true=condition_report.constant_true,
            constant_false=condition_report.constant_false,
            impossible_comparisons=condition_report.impossible_comparisons,
            warnings=validation.warnings,
        )

    @staticmethod
    def _template_keys(text: str | None) -> set[str]:
        if not text or "{{" not in text:
            return set()
        keys: set[str] = set()
        for part in text.split("{{")[1:]:
            key = part.split("}}", 1)[0].strip()
            if key:
                keys.add(key)
        return keys
