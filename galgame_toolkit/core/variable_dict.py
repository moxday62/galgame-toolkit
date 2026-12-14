from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .state import GameState


VALID_VAR_TYPES = {"int", "float", "string", "bool", "list"}

_TYPE_LABEL = {
    "int": "整数",
    "float": "数值",
    "string": "字符串",
    "bool": "布尔值",
    "list": "列表",
}


def _matches_type(type_name: str, value: Any) -> bool:
    """判断值是否符合声明类型；int/float 拒收 bool。"""

    if type_name == "int":
        return not isinstance(value, bool) and isinstance(value, int)
    if type_name == "float":
        return not isinstance(value, bool) and isinstance(value, (int, float))
    if type_name == "string":
        return isinstance(value, str)
    if type_name == "bool":
        return isinstance(value, bool)
    if type_name == "list":
        return isinstance(value, list)
    return False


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
            if definition.type not in VALID_VAR_TYPES:
                errors.append(f"变量 {key} 类型未识别: {definition.type}")
                continue
            label = _TYPE_LABEL[definition.type]
            value = state.get_var(key)
            if not _matches_type(definition.type, value):
                errors.append(f"变量 {key} 应为{label}")
            if definition.default is not None and not _matches_type(definition.type, definition.default):
                errors.append(f"变量 {key} 默认值应为{label}")
            if definition.choices and value not in definition.choices:
                errors.append(f"变量 {key} 取值不在允许列表: {value}")
        return errors
