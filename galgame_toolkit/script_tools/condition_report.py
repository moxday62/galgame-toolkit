"""条件静态规则检查。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core.expression import (
    evaluate_expression,
    collect_condition_types,
    extract_variable_keys,
)
from ..core.story import StoryNode, StoryScript


@dataclass
class ConditionReport:
    """条件与变量静态报告。"""

    variables_used: list[str]
    condition_types: list[str]
    constant_true: list[str]
    constant_false: list[str]
    impossible_comparisons: list[str]
    unresolved_choices: list[str]
    semantic_conditions: list[dict[str, str]]
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "variables_used": self.variables_used,
            "condition_types": self.condition_types,
            "constant_true": self.constant_true,
            "constant_false": self.constant_false,
            "impossible_comparisons": self.impossible_comparisons,
            "unresolved_choices": self.unresolved_choices,
            "semantic_conditions": self.semantic_conditions,
            "warnings": self.warnings,
        }


SEMANTIC_CONDITION_MAP = {
    "route": "route",
    "chapter": "chapter",
    "item": "item",
    "clue": "clue",
    "achievement": "achievement",
    "ending": "ending",
}


class ConditionAnalyzer:
    """扫描条件类型、变量引用、恒真恒假和明显不可能分支。"""

    def analyze(self, script: StoryScript) -> ConditionReport:
        variables_used: set[str] = set()
        condition_types: set[str] = set()
        constant_true: list[str] = []
        constant_false: list[str] = []
        impossible_comparisons: list[str] = []
        unresolved_choices: list[str] = []
        semantic_conditions: list[dict[str, str]] = []
        warnings: list[str] = []

        for node in script.nodes.values():
            for condition in node.conditions:
                condition_types.update(collect_condition_types(condition))
                variables_used.update(extract_variable_keys(condition))
                self._analyze_condition(
                    node.id,
                    condition,
                    constant_true,
                    constant_false,
                    impossible_comparisons,
                    unresolved_choices,
                    semantic_conditions,
                )

            for choice in node.choices:
                for condition in choice.get("conditions", []):
                    condition_types.update(collect_condition_types(condition))
                    variables_used.update(extract_variable_keys(condition))
                    self._analyze_condition(
                        node.id,
                        condition,
                        constant_true,
                        constant_false,
                        impossible_comparisons,
                        unresolved_choices,
                        semantic_conditions,
                    )

        unresolved = sorted(
            variables_used - self._collect_declared(script)
        )
        for key in unresolved:
            warnings.append(f"条件引用变量 {key}，但未在 effects 中声明或初始化")

        return ConditionReport(
            variables_used=sorted(variables_used),
            condition_types=sorted(condition_types),
            constant_true=constant_true,
            constant_false=constant_false,
            impossible_comparisons=impossible_comparisons,
            unresolved_choices=unresolved_choices,
            semantic_conditions=semantic_conditions,
            warnings=sorted(warnings),
        )

    @staticmethod
    def _collect_declared(script: StoryScript) -> set[str]:
        declared: set[str] = set(script.initial_variables)
        for node in script.nodes.values():
            for effects in [node.effects_before, node.effects, node.effects_after]:
                declared.update(effects.keys())
            for choice in node.choices:
                declared.update(choice.get("effects", {}).keys())
        return declared

    def _analyze_condition(
        self,
        node_id: str,
        condition: dict[str, Any],
        constant_true: list[str],
        constant_false: list[str],
        impossible_comparisons: list[str],
        unresolved_choices: list[str],
        semantic_conditions: list[dict[str, str]],
    ) -> None:
        kind = condition.get("type")
        if kind == "group":
            for child in condition.get("conditions", []):
                self._analyze_condition(
                    node_id,
                    child,
                    constant_true,
                    constant_false,
                    impossible_comparisons,
                    unresolved_choices,
                    semantic_conditions,
                )
            return

        if kind == "flag":
            self._check_flag(node_id, condition, constant_true, constant_false)
            return

        if kind in {"variable", "expression"}:
            self._check_variable_condition(
                node_id,
                condition,
                impossible_comparisons,
                unresolved_choices,
            )
            self._record_semantic(condition, semantic_conditions)

        if kind == "expression":
            self._check_constant_expression(node_id, condition, constant_true, constant_false)

    def _check_constant_expression(
        self,
        node_id: str,
        condition: dict[str, Any],
        constant_true: list[str],
        constant_false: list[str],
    ) -> None:
        expression = str(condition.get("expression", ""))
        if not expression:
            return
        known = {"true": True, "false": False, "null": None}
        try:
            result = evaluate_expression(expression, known, set())
        except Exception:
            return
        if result is True:
            constant_true.append(f"{node_id}:expression:{expression}")
        elif result is False:
            constant_false.append(f"{node_id}:expression:{expression}")

    def _check_flag(
        self,
        node_id: str,
        condition: dict[str, Any],
        constant_true: list[str],
        constant_false: list[str],
    ) -> None:
        flag = condition.get("flag")
        negate = bool(condition.get("negate", False))
        if flag == "true":
            constant_true.append(f"{node_id}:flag:{flag}")
        if flag == "false":
            constant_false.append(f"{node_id}:flag:{flag}")
        if negate and flag in {"true", "false"}:
            constant_false.append(f"{node_id}:flag:{flag}:negate")

    def _check_variable_condition(
        self,
        node_id: str,
        condition: dict[str, Any],
        impossible_comparisons: list[str],
        unresolved_choices: list[str],
    ) -> None:
        key = condition.get("key")
        operator = condition.get("operator", "==")
        value = condition.get("value")
        if not key:
            return

        if operator in {"==", "!="} and isinstance(value, str):
            if value == "true" and operator == "==":
                constant_true.append(f"{node_id}:{key} == true")
            if value == "false" and operator == "==":
                constant_false.append(f"{node_id}:{key} == false")

        if operator in {"is_int", "is_float", "is_number", "is_string", "is_bool", "is_list", "is_dict"}:
            unresolved_choices.append(f"{node_id}:{key}:{operator}")

        if operator == "between" and isinstance(value, (list, tuple)) and len(value) == 2:
            lower, upper = value
            if lower is not None and upper is not None and lower > upper:
                impossible_comparisons.append(f"{node_id}:{key} between {lower},{upper}")

    @staticmethod
    def _record_semantic(condition: dict[str, Any], semantic_conditions: list[dict[str, str]]) -> None:
        key = str(condition.get("key") or condition.get("expression") or "")
        for prefix, category in SEMANTIC_CONDITION_MAP.items():
            if key.startswith(prefix):
                semantic_conditions.append({"node_condition": key, "category": category})
                return
