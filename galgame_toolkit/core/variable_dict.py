from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .state import GameState


VALID_VAR_TYPES = {"int", "float", "string", "bool", "list"}


@dataclass
class VariableDefinition:
    key: str
    type: str
    default: Any = None
    description: str = ""
    choices: list[Any] | None = None


class VariableDictionary:
    """变量注册表与初始化工具。"""

    def __init__(self, definitions: list[VariableDefinition] | None = None):
        self.definitions: dict[str, VariableDefinition] = {}
        for definition in definitions or []:
            self.definitions[definition.key] = definition

    def register(self, definition: VariableDefinition) -> None:
        self.definitions[definition.key] = definition

    def apply_defaults(self, state: GameState) -> None:
        for key, definition in self.definitions.items():
            if key not in state.variables:
                state.set_var(key, definition.default)

    def validate(self, state: GameState) -> list[str]:
        errors: list[str] = []
        for key, definition in self.definitions.items():
            value = state.get_var(key)
            is_bool = isinstance(value, bool)
            if definition.type not in VALID_VAR_TYPES:
                errors.append(f"变量 {key} 类型未识别: {definition.type}")
                continue
            if definition.type == "int" and (is_bool or not isinstance(value, int)):
                errors.append(f"变量 {key} 应为整数")
            elif definition.type == "float" and (is_bool or not isinstance(value, (int, float))):
                errors.append(f"变量 {key} 应为数值")
            elif definition.type == "string" and not isinstance(value, str):
                errors.append(f"变量 {key} 应为字符串")
            elif definition.type == "bool" and not is_bool:
                errors.append(f"变量 {key} 应为布尔值")
            elif definition.type == "list" and not isinstance(value, list):
                errors.append(f"变量 {key} 应为列表")
            if definition.choices and value not in definition.choices:
                errors.append(f"变量 {key} 取值不在允许列表: {value}")
        return errors
