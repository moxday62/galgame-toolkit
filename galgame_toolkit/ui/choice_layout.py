"""选项布局、命中检测与键盘选中状态。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .input_event import InputEvent


@dataclass
class ChoiceButton:
    index: int
    text: str
    x: int
    y: int
    width: int
    height: int
    selected: bool = False
    payload: dict[str, Any] = field(default_factory=dict)

    def contains(self, x: int, y: int) -> bool:
        return self.x <= x <= self.x + self.width and self.y <= y <= self.y + self.height


class ChoiceLayout:
    """把当前节点选项排成可命中按钮，并维护当前高亮项。"""

    def __init__(self, width: int = 1280, height: int = 720):
        self.width = width
        self.height = height
        self.selected_index = 0
        self._buttons: list[ChoiceButton] = []

    def build(self, choices: list[dict[str, Any]]) -> list[ChoiceButton]:
        buttons: list[ChoiceButton] = []
        start_y = self.height - 300
        button_height = 56
        gap = 16
        for index, choice in enumerate(choices):
            y = start_y + index * (button_height + gap)
            buttons.append(
                ChoiceButton(
                    index=index,
                    text=choice.get("text", ""),
                    x=80,
                    y=y,
                    width=self.width - 160,
                    height=button_height,
                    selected=index == self.selected_index,
                    payload=choice,
                )
            )
        if self.selected_index >= len(buttons):
            self.selected_index = max(0, len(buttons) - 1)
        self._buttons = buttons
        self._mark_selected()
        return buttons

    def move_up(self) -> int:
        count = len(self._buttons)
        if count == 0:
            return 0
        self.selected_index = (self.selected_index - 1) % count
        self._mark_selected()
        return self.selected_index

    def move_down(self) -> int:
        count = len(self._buttons)
        if count == 0:
            return 0
        self.selected_index = (self.selected_index + 1) % count
        self._mark_selected()
        return self.selected_index

    def select(self, index: int) -> bool:
        count = len(self._buttons)
        if count == 0 or index < 0 or index >= count:
            return False
        self.selected_index = index
        self._mark_selected()
        return True

    @property
    def buttons(self) -> list[ChoiceButton]:
        return list(self._buttons)

    def selected_button(self) -> ChoiceButton | None:
        if not self._buttons:
            return None
        return self._buttons[min(self.selected_index, len(self._buttons) - 1)]

    def hit_test(self, event: InputEvent, buttons: list[ChoiceButton]) -> ChoiceButton | None:
        if not event.is_mouse_left or event.x is None or event.y is None:
            return None
        for button in buttons:
            if button.contains(event.x, event.y):
                self.selected_index = button.index
                self._mark_selected(buttons)
                return button
        return None

    def _mark_selected(self, buttons: list[ChoiceButton] | None = None) -> None:
        targets = buttons if buttons is not None else self._buttons
        for button in targets:
            button.selected = button.index == self.selected_index
