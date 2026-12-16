from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

#: 表现模式：换表情差分（同角色换 expression）/ 换整图立绘（换 portrait 差分键）。
RENDER_MODE_EXPRESSION = "expression"
RENDER_MODE_PORTRAIT = "portrait"
RENDER_MODES = (RENDER_MODE_EXPRESSION, RENDER_MODE_PORTRAIT)


@dataclass
class CharacterState:
    character_id: str
    position: str = "center"
    expression: str = "default"
    outfit: str | None = None
    pose: str | None = None
    portrait: str | None = None
    render_mode: str = RENDER_MODE_EXPRESSION
    transparency: int = 100
    visible: bool = True
    extra: dict[str, Any] = field(default_factory=dict)


class CharacterLayer:
    """管理屏幕上的角色立绘。

    支持多角色同时站位；``position`` 由上层（模型划线 / 剧本）给参数，不强制限定
    左 / 中 / 右三档。角色更新走**字段级增量叠加**：已在场角色再次 ``show`` 时，
    未显式指定的字段继承上一状态，不会被整体重建冲掉站位 / 服装 / 姿势。

    表现模式两种（可开关）：

    - ``expression``：换表情差分，同角色只切 ``expression``；
    - ``portrait``：换整图立绘，按 ``portrait`` 差分键替换整张贴图。
    """

    def __init__(self):
        self.characters: dict[str, CharacterState] = {}

    def show(
        self,
        character_id: str,
        position: str | None = None,
        expression: str | None = None,
        outfit: str | None = None,
        pose: str | None = None,
        portrait: str | None = None,
        render_mode: str | None = None,
        transparency: int | None = None,
        visible: bool = True,
        extra: dict[str, Any] | None = None,
        **extra_kwargs: Any,
    ) -> CharacterState:
        """上场 / 更新角色；已在场角色做字段级增量合并。

        未传的可选字段继承旧状态；``render_mode`` 缺省继承旧值，再缺省为
        ``expression``。``transparency`` 越界夹到 0–100。``extra`` 为角色自定义
        扩展属性；显式 ``extra`` 字典优先，其余额外关键字并入 extra。
        """

        old = self.characters.get(character_id)
        base = old or CharacterState(character_id=character_id)

        merged_extra = dict(base.extra)
        if extra:
            merged_extra.update(extra)
        if extra_kwargs:
            merged_extra.update(extra_kwargs)

        state = CharacterState(
            character_id=character_id,
            position=position if position is not None else base.position,
            expression=expression if expression is not None else base.expression,
            outfit=outfit if outfit is not None else base.outfit,
            pose=pose if pose is not None else base.pose,
            portrait=portrait if portrait is not None else base.portrait,
            render_mode=render_mode or base.render_mode or RENDER_MODE_EXPRESSION,
            transparency=(
                max(0, min(100, transparency))
                if transparency is not None
                else base.transparency
            ),
            visible=visible,
            extra=merged_extra,
        )
        self.characters[character_id] = state
        return state

    def hide(self, character_id: str) -> None:
        self.characters.pop(character_id, None)

    #: 显式退场别名，语义同 :meth:`hide`，便于剧本进退场指令直接对应。
    exit = hide

    def change_expression(self, character_id: str, expression: str) -> None:
        if character_id not in self.characters:
            raise KeyError(f"角色未显示: {character_id}")
        self.characters[character_id].expression = expression
        self.characters[character_id].render_mode = RENDER_MODE_EXPRESSION

    def show_portrait(self, character_id: str, portrait: str) -> None:
        """换整图立绘：按差分键替换贴图，切到 portrait 表现模式。"""

        if character_id not in self.characters:
            raise KeyError(f"角色未显示: {character_id}")
        self.characters[character_id].portrait = portrait
        self.characters[character_id].render_mode = RENDER_MODE_PORTRAIT

    def set_transparency(self, character_id: str, transparency: int) -> None:
        if character_id not in self.characters:
            raise KeyError(f"角色未显示: {character_id}")
        self.characters[character_id].transparency = max(0, min(100, transparency))

    def clear(self) -> None:
        self.characters.clear()
