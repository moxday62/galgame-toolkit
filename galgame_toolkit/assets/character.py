from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CharacterState:
    character_id: str
    position: str = "center"
    expression: str = "default"
    outfit: str | None = None
    pose: str | None = None
    transparency: int = 100
    visible: bool = True
    extra: dict[str, Any] = field(default_factory=dict)


class CharacterLayer:
    """管理屏幕上的角色立绘。

    支持多角色同时站位；position 可由引擎层映射为左、中、右等坐标。
    """

    def __init__(self):
        self.characters: dict[str, CharacterState] = {}

    def show(
        self,
        character_id: str,
        position: str = "center",
        expression: str = "default",
        outfit: str | None = None,
        pose: str | None = None,
        transparency: int = 100,
        **extra: Any,
    ) -> CharacterState:
        state = CharacterState(
            character_id=character_id,
            position=position,
            expression=expression,
            outfit=outfit,
            pose=pose,
            transparency=max(0, min(100, transparency)),
            extra=extra,
        )
        self.characters[character_id] = state
        return state

    def hide(self, character_id: str) -> None:
        self.characters.pop(character_id, None)

    def change_expression(self, character_id: str, expression: str) -> None:
        if character_id not in self.characters:
            raise KeyError(f"角色未显示: {character_id}")
        self.characters[character_id].expression = expression

    def set_transparency(self, character_id: str, transparency: int) -> None:
        if character_id not in self.characters:
            raise KeyError(f"角色未显示: {character_id}")
        self.characters[character_id].transparency = max(0, min(100, transparency))

    def clear(self) -> None:
        self.characters.clear()
