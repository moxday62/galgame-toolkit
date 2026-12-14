"""剧情脚本静态校验。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..common.errors import DuplicateNodeError, NodeNotFoundError
from ..core.expression import (
    VALID_CONDITION_OPERATORS,
    evaluate_expression,
    extract_variable_keys,
)
from ..core.router import BranchRouter
from ..core.story import StoryNode, StoryScript


@dataclass
class ValidationReport:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add_error(self, message: str) -> None:
        self.errors.append(message)
        self.ok = False

    def add_warning(self, message: str) -> None:
        self.warnings.append(message)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "errors": self.errors,
            "warnings": self.warnings,
        }


class ScriptValidator:
    """检查节点 ID、跳转目标、选项结构与条件字段。"""

    REQUIRED_NODE_FIELDS = {"id"}
    CHOICE_FIELDS = {"text", "next"}
    VALUELESS_CONDITION_TYPES = {"exists", "empty", "not_empty"}

    def validate(self, script: StoryScript) -> ValidationReport:
        report = ValidationReport(ok=True)
        self._initial_variables = dict(script.initial_variables)
        seen: set[str] = set()

        if not script.nodes:
            report.add_error("脚本没有任何节点")
            return report

        for node_id, node in script.nodes.items():
            self._validate_node(node, report)

            if node_id in seen:
                report.add_error(str(DuplicateNodeError(node_id)))
            seen.add(node_id)

            self._validate_references(node, script, report)

        self._detect_cycles(script, report)

        return report

    def _detect_cycles(self, script: StoryScript, report: ValidationReport) -> None:
        """DFS 三色标记，发现指向栈内节点的回边即记为循环跳转。"""

        white, gray, black = 0, 1, 2
        color: dict[str, int] = {node_id: white for node_id in script.nodes}
        adjacency: dict[str, list[str]] = {}

        for node_id, node in script.nodes.items():
            targets: list[str] = []
            if node.next:
                targets.append(node.next)
            if node.next_fallback:
                targets.append(node.next_fallback)
            for choice in node.choices:
                if choice.get("next"):
                    targets.append(choice["next"])
            adjacency[node_id] = targets

        def visit(node_id: str) -> None:
            color[node_id] = gray
            for target in adjacency[node_id]:
                if target not in color:
                    continue
                if color[target] == gray:
                    report.add_warning(
                        f"节点 {node_id} 与节点 {target} 之间存在循环跳转"
                    )
                elif color[target] == white:
                    visit(target)
            color[node_id] = black

        for node_id in script.nodes:
            if color[node_id] == white:
                visit(node_id)

    def _validate_node(self, node: StoryNode, report: ValidationReport) -> None:
        if not node.id:
            report.add_error("节点缺少 id")

        if not node.choices and not node.next and not node.ending:
            report.add_warning(f"节点 {node.id} 既无后续也无结局标记")

        if node.ending and (node.next or node.choices):
            report.add_warning(f"节点 {node.id} 标记结局但仍包含后续或选项")

        self._validate_variable_references(node, report)

        for choice_index, choice in enumerate(node.choices):
            missing = self.CHOICE_FIELDS - choice.keys()
            if missing:
                report.add_error(
                    f"节点 {node.id} 选项 {choice_index} 缺少字段: {sorted(missing)}"
                )

            next_node = choice.get("next")
            if next_node == node.id:
                report.add_warning(f"节点 {node.id} 选项 {choice_index} 跳回自身")

    def _validate_variable_references(self, node: StoryNode, report: ValidationReport) -> None:
        referenced_variables: set[str] = set()
        for text in [node.speaker, node.text]:
            referenced_variables.update(self._extract_template_keys(text))

        for condition in node.conditions:
            referenced_variables.update(extract_variable_keys(condition))

        for choice in node.choices:
            referenced_variables.update(self._extract_template_keys(choice.get("text", "")))
            effects = choice.get("effects", {})
            referenced_variables.update(effects.keys())

        declared_variables = self._collect_declared_variables(node)
        special = BranchRouter.SPECIAL_EFFECT_KEYS
        for key in sorted(referenced_variables):
            if key in special:
                continue
            if key not in declared_variables and key not in self._script_initialized:
                report.add_warning(f"节点 {node.id} 引用变量 {key} 但未在 effects 或条件中初始化")

    @property
    def _script_initialized(self) -> set[str]:
        return set(getattr(self, "_initial_variables", {}))

    @staticmethod
    def _extract_template_keys(text: str) -> set[str]:
        if not text or "{{" not in text:
            return set()
        keys: set[str] = set()
        parts = text.split("{{")[1:]
        for part in parts:
            key = part.split("}}", 1)[0].strip()
            if key:
                keys.add(key)
        return keys

    @staticmethod
    def _collect_declared_variables(node: StoryNode) -> set[str]:
        declared: set[str] = set()
        special = BranchRouter.SPECIAL_EFFECT_KEYS
        for effects in [node.effects_before, node.effects, node.effects_after]:
            declared.update(key for key in effects if key not in special)
        for condition in node.conditions:
            declared.update(extract_variable_keys(condition))
        for choice in node.choices:
            declared.update(
                key for key in choice.get("effects", {}) if key not in special
            )
        return declared

    def _validate_references(
        self,
        node: StoryNode,
        script: StoryScript,
        report: ValidationReport,
    ) -> None:
        targets: list[str] = []

        if node.next:
            targets.append(node.next)
        if node.next_fallback:
            targets.append(node.next_fallback)

        for choice in node.choices:
            if "next" in choice:
                targets.append(choice["next"])

        for target in targets:
            if target not in script.nodes:
                report.add_error(str(NodeNotFoundError(target)))

        for condition in node.conditions:
            self._validate_condition(node.id, condition, report)

        for choice in node.choices:
            for condition in choice.get("conditions", []):
                self._validate_condition(node.id, condition, report)

    def _validate_condition(
        self,
        node_id: str,
        condition: dict[str, Any],
        report: ValidationReport,
    ) -> None:
        kind = condition.get("type")
        if kind == "flag":
            if not condition.get("flag"):
                report.add_error(f"节点 {node_id} 的 flag 条件缺少 flag 字段")
            return

        if kind == "variable":
            if not condition.get("key"):
                report.add_error(f"节点 {node_id} 的变量条件缺少 key 字段")
            if "value" not in condition:
                report.add_error(f"节点 {node_id} 的变量条件缺少 value 字段")
            operator = condition.get("operator", "==")
            if operator not in VALID_CONDITION_OPERATORS:
                report.add_error(f"节点 {node_id} 的变量条件比较符不合法: {operator}")
            return

        if kind in self.VALUELESS_CONDITION_TYPES:
            if not condition.get("key"):
                report.add_error(f"节点 {node_id} 的 {kind} 条件缺少 key 字段")
            return

        if kind == "group":
            logic = condition.get("logic", "and")
            if logic not in {"and", "or", "not"}:
                report.add_error(f"节点 {node_id} 的条件组逻辑不合法: {logic}")
            children = condition.get("conditions", [])
            if not children:
                report.add_error(f"节点 {node_id} 的条件组缺少子条件")
            for child in children:
                self._validate_condition(node_id, child, report)
            return

        if kind == "expression":
            if not condition.get("expression"):
                report.add_error(f"节点 {node_id} 的 expression 条件缺少 expression 字段")
            return

        report.add_error(f"节点 {node_id} 存在未知条件类型: {kind}")
