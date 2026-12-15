from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..common.errors import DuplicateNodeError, NodeNotFoundError, ScriptFormatError
from .expression import evaluate_condition, render_text
from .state import GameState


NODE_LIST_FIELDS = {"choices", "characters", "conditions", "tags", "lines"}
NODE_DICT_FIELDS = {"effects", "effects_before", "effects_after", "cg_state", "character", "meta"}


@dataclass
class StoryNode:
    """单个剧情节点。

    字段尽量保持与 AI 可直接生成的 JSON 结构一致。
    """

    id: str
    speaker: str = ""
    text: str = ""
    background: str | None = None
    cg: str | None = None
    cg_state: dict[str, Any] | None = None
    character: dict[str, Any] | None = None
    characters: list[dict[str, Any]] = field(default_factory=list)
    bgm: str | None = None
    se: str | None = None
    voice: str | None = None
    choices: list[dict[str, Any]] = field(default_factory=list)
    next: str | None = None
    next_fallback: str | None = None
    conditions: list[dict[str, Any]] = field(default_factory=list)
    effects: dict[str, Any] = field(default_factory=dict)
    ending: str | None = None
    effects_before: dict[str, Any] = field(default_factory=dict)
    effects_after: dict[str, Any] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    lines: list[dict[str, Any]] = field(default_factory=list)


class StoryScript:
    def __init__(
        self,
        nodes: dict[str, StoryNode],
        initial_variables: dict[str, Any] | None = None,
        initial_flags: list[str] | None = None,
    ):
        self.nodes = nodes
        self.initial_variables = initial_variables or {}
        self.initial_flags = initial_flags or []

    @classmethod
    def from_dict(cls, data: Any) -> "StoryScript":
        if isinstance(data, dict):
            raw_nodes = data.get("nodes", [])
            initial_variables = data.get("initial_variables", {})
            initial_flags = data.get("initial_flags", [])
        elif isinstance(data, list):
            raw_nodes = data
            initial_variables = {}
            initial_flags = []
        else:
            raise ScriptFormatError(
                f"脚本顶层结构应为对象或数组，实际为 {type(data).__name__}"
            )

        if not isinstance(raw_nodes, list):
            raise ScriptFormatError("nodes 字段应为数组")
        if not isinstance(initial_variables, dict):
            raise ScriptFormatError("initial_variables 字段应为对象")
        if not isinstance(initial_flags, list):
            raise ScriptFormatError("initial_flags 字段应为数组")

        nodes: dict[str, StoryNode] = {}
        for index, raw in enumerate(raw_nodes):
            node = cls._parse_node(raw, index)
            if node.id in nodes:
                raise DuplicateNodeError(node.id)
            nodes[node.id] = node
        return cls(nodes, initial_variables, initial_flags)

    @staticmethod
    def _parse_node(raw: Any, index: int) -> StoryNode:
        where = f"节点 {index}"
        if not isinstance(raw, dict):
            raise ScriptFormatError(f"{where} 应为对象")

        unknown = sorted(set(raw) - set(StoryNode.__dataclass_fields__))
        if unknown:
            raise ScriptFormatError(f"{where} 存在未知字段: {unknown}")

        node_id = raw.get("id")
        if not isinstance(node_id, str) or not node_id.strip():
            raise ScriptFormatError(f"{where} 缺少合法的 id 字符串")

        for field_name in NODE_LIST_FIELDS:
            value = raw.get(field_name)
            if value is not None and not isinstance(value, list):
                raise ScriptFormatError(f"{where} 字段 {field_name} 应为数组")
        for field_name in NODE_DICT_FIELDS:
            value = raw.get(field_name)
            if value is not None and not isinstance(value, dict):
                raise ScriptFormatError(f"{where} 字段 {field_name} 应为对象")

        for choice_index, choice in enumerate(raw.get("choices", [])):
            if not isinstance(choice, dict):
                raise ScriptFormatError(f"{where} 选项 {choice_index} 应为对象")
            if "text" not in choice or "next" not in choice:
                raise ScriptFormatError(f"{where} 选项 {choice_index} 缺少 text/next")

        try:
            return StoryNode(**raw)
        except TypeError as exc:
            raise ScriptFormatError(f"{where} 字段类型不合法: {exc}") from exc

    @classmethod
    def from_json_file(cls, path: str | Path) -> "StoryScript":
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ScriptFormatError(f"脚本 JSON 解析失败: {exc}") from exc
        return cls.from_dict(raw)

    @classmethod
    def from_json_dir(cls, directory: str | Path) -> "StoryScript":
        nodes: list[dict[str, Any]] = []
        initial_variables: dict[str, Any] = {}
        initial_flags: list[str] = []
        for file in sorted(Path(directory).glob("*.json")):
            try:
                raw = json.loads(file.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise ScriptFormatError(f"脚本 {file.name} JSON 解析失败: {exc}") from exc
            if isinstance(raw, dict) and "nodes" in raw:
                initial_variables.update(raw.get("initial_variables", {}))
                initial_flags.extend(raw.get("initial_flags", []))
                raw = raw["nodes"]
            if isinstance(raw, list):
                nodes.extend(raw)
            else:
                nodes.append(raw)
        return cls(nodes, initial_variables, initial_flags)

    def get(self, node_id: str) -> StoryNode:
        if node_id not in self.nodes:
            raise NodeNotFoundError(node_id)
        return self.nodes[node_id]

    def condition_matches(self, node: StoryNode, state: GameState) -> bool:
        return all(
            evaluate_condition(condition, state.variables, state.flags)
            for condition in node.conditions
        )

    def choice_visible(
        self, choice: dict[str, Any], state: GameState
    ) -> bool:
        """选项级条件：条件不满足时该选项隐藏，不参与选择。"""

        for condition in choice.get("conditions", []):
            if not evaluate_condition(condition, state.variables, state.flags):
                return False
        return True

    def render_node(self, node: StoryNode, state: GameState) -> dict[str, Any]:
        """渲染节点中的文本与选项文本。"""

        rendered_choices = [
            {
                **choice,
                "text": render_text(choice.get("text", ""), state.variables),
            }
            for choice in node.choices
        ]
        return {
            "id": node.id,
            "speaker": render_text(node.speaker, state.variables),
            "text": render_text(node.text, state.variables),
            "choices": rendered_choices,
        }
