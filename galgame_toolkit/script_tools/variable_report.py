"""变量读写与条件静态报告。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core.expression import extract_variable_keys
from ..core.router import BranchRouter
from ..core.story import StoryNode, StoryScript


@dataclass
class VariableUsage:
    """单个变量在脚本中的静态读写状态。"""

    key: str
    read_in_conditions: bool = False
    rendered_in_text: bool = False
    written_in_effects: bool = False
    condition_nodes: list[str] = field(default_factory=list)
    text_nodes: list[str] = field(default_factory=list)
    write_nodes: list[str] = field(default_factory=list)
    value_types: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "read_in_conditions": self.read_in_conditions,
            "rendered_in_text": self.rendered_in_text,
            "written_in_effects": self.written_in_effects,
            "condition_nodes": self.condition_nodes,
            "text_nodes": self.text_nodes,
            "write_nodes": self.write_nodes,
            "value_types": self.value_types,
        }


@dataclass
class VariableReport:
    variables: dict[str, VariableUsage]
    read_only: list[str]
    write_only: list[str]
    unresolved_text: list[str]
    type_conflicts: list[str]
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "variables": {key: item.to_dict() for key, item in self.variables.items()},
            "read_only": self.read_only,
            "write_only": self.write_only,
            "unresolved_text": self.unresolved_text,
            "type_conflicts": self.type_conflicts,
            "warnings": self.warnings,
        }


class VariableUsageAnalyzer:
    """扫描脚本变量初始化、条件读取和文本插值。"""

    def analyze(self, script: StoryScript) -> VariableReport:
        variables: dict[str, VariableUsage] = {}

        for node in script.nodes.values():
            self._collect_effect_writes(node, variables)
            self._record_conditions(node, variables)
            self._record_text(node, variables)

        for key, value in script.initial_variables.items():
            usage = variables.setdefault(key, VariableUsage(key=key))
            usage.written_in_effects = True
            VariableUsageAnalyzer._track_type(usage, value)

        read_only: list[str] = []
        write_only: list[str] = []
        unresolved_text: list[str] = []
        type_conflicts: list[str] = []
        warnings: list[str] = []

        for key, usage in sorted(variables.items()):
            if usage.written_in_effects and not usage.read_in_conditions and not usage.rendered_in_text:
                write_only.append(key)
                warnings.append(f"变量 {key} 只被写入，未在条件或文本中读取")
            if usage.read_in_conditions and not usage.written_in_effects:
                read_only.append(key)
                warnings.append(f"变量 {key} 在条件中读取，但未在 effects 中初始化")
            if usage.rendered_in_text and not usage.written_in_effects:
                unresolved_text.append(key)
                warnings.append(f"变量 {key} 用于文本插值，但未在 effects 中初始化")
            distinct_types = {item for item in usage.value_types if item != "unknown"}
            if len(distinct_types) > 1:
                type_conflicts.append(key)
                warnings.append(f"变量 {key} 出现类型混用: {sorted(distinct_types)}")

        return VariableReport(
            variables=variables,
            read_only=sorted(read_only),
            write_only=sorted(write_only),
            unresolved_text=sorted(unresolved_text),
            type_conflicts=sorted(type_conflicts),
            warnings=sorted(warnings),
        )

    @staticmethod
    def _collect_effect_writes(node: StoryNode, variables: dict[str, VariableUsage]) -> None:
        for effects in [node.effects_before, node.effects, node.effects_after]:
            for key, value in effects.items():
                if key in BranchRouter.SPECIAL_EFFECT_KEYS:
                    continue
                usage = variables.setdefault(key, VariableUsage(key=key))
                usage.written_in_effects = True
                VariableUsageAnalyzer._track_type(usage, value)
                if node.id not in usage.write_nodes:
                    usage.write_nodes.append(node.id)

        for choice in node.choices:
            for key, value in choice.get("effects", {}).items():
                if key in BranchRouter.SPECIAL_EFFECT_KEYS:
                    continue
                usage = variables.setdefault(key, VariableUsage(key=key))
                usage.written_in_effects = True
                VariableUsageAnalyzer._track_type(usage, value)
                if node.id not in usage.write_nodes:
                    usage.write_nodes.append(node.id)

    @staticmethod
    def _track_type(usage: VariableUsage, value: Any) -> None:
        value_type = VariableUsageAnalyzer._type_name(value)
        if value_type not in usage.value_types:
            usage.value_types.append(value_type)

    @staticmethod
    def _type_name(value: Any) -> str:
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "bool"
        if isinstance(value, int):
            return "int"
        if isinstance(value, float):
            return "float"
        if isinstance(value, str):
            return "string"
        if isinstance(value, list):
            return "list"
        if isinstance(value, dict):
            return "dict"
        return "unknown"

    @staticmethod
    def _record_conditions(node: StoryNode, variables: dict[str, VariableUsage]) -> None:
        for condition in node.conditions:
            for key in extract_variable_keys(condition):
                usage = variables.setdefault(key, VariableUsage(key=key))
                usage.read_in_conditions = True
                if node.id not in usage.condition_nodes:
                    usage.condition_nodes.append(node.id)

        for choice in node.choices:
            for condition in choice.get("conditions", []):
                for key in extract_variable_keys(condition):
                    usage = variables.setdefault(key, VariableUsage(key=key))
                    usage.read_in_conditions = True
                    if node.id not in usage.condition_nodes:
                        usage.condition_nodes.append(node.id)

    @staticmethod
    def _record_text(node: StoryNode, variables: dict[str, VariableUsage]) -> None:
        texts = [node.speaker, node.text]
        texts.extend(choice.get("text", "") for choice in node.choices)
        for text in texts:
            for key in VariableUsageAnalyzer._template_keys(text):
                usage = variables.setdefault(key, VariableUsage(key=key))
                usage.rendered_in_text = True
                if node.id not in usage.text_nodes:
                    usage.text_nodes.append(node.id)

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
