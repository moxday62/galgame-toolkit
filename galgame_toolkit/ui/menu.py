from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .choice_layout import ChoiceButton, ChoiceLayout, ChoiceLayoutConfig
from .input_event import InputEvent


@dataclass
class MainMenu:
    title: str = "Galgame"
    entries: list[dict[str, Any]] = field(default_factory=lambda: [
        {"id": "start", "label": "开始游戏"},
        {"id": "load", "label": "读取存档"},
        {"id": "settings", "label": "设置"},
    ])
    selected_index: int = 0

    def get_entry(self, entry_id: str) -> dict[str, Any]:
        for entry in self.entries:
            if entry["id"] == entry_id:
                return entry
        raise KeyError(f"菜单项不存在: {entry_id}")

    @property
    def selected_entry(self) -> dict[str, Any]:
        return self.entries[self.selected_index]

    def move_up(self) -> dict[str, Any]:
        self.selected_index = (self.selected_index - 1) % len(self.entries)
        return self.selected_entry

    def move_down(self) -> dict[str, Any]:
        self.selected_index = (self.selected_index + 1) % len(self.entries)
        return self.selected_entry

    def select(self, index: int | None = None) -> dict[str, Any]:
        if index is not None:
            if index < 0 or index >= len(self.entries):
                raise IndexError(f"菜单项编号越界: {index}")
            self.selected_index = index
        return self.selected_entry

    def handle_event(self, event: InputEvent) -> dict[str, Any] | None:
        """统一事件分发：上下移动、数字键直选、确认返回选中条目。

        返回被确认的菜单项；仅移动高亮时返回 None。
        """

        if event.is_nav_up:
            self.move_up()
            return None
        if event.is_nav_down:
            self.move_down()
            return None

        number = event.number_index
        if number is not None and 0 <= number < len(self.entries):
            self.select(number)
            return self.selected_entry

        if event.target_index is not None and 0 <= event.target_index < len(self.entries):
            self.select(event.target_index)

        if event.is_confirm_key:
            return self.selected_entry

        return None

    def layout_buttons(
        self,
        width: int = 1280,
        height: int = 720,
        config: ChoiceLayoutConfig | None = None,
    ) -> list[ChoiceButton]:
        """按布局配置把菜单项排成可命中按钮，复用选项布局规则。"""

        layout = ChoiceLayout(width=width, height=height, config=config)
        return layout.build(
            [{"text": entry.get("label", ""), "payload": entry} for entry in self.entries]
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "entries": self.entries,
            "selected_index": self.selected_index,
            "selected_entry": self.selected_entry,
        }

    @classmethod
    def default(cls, title: str = "Galgame") -> "MainMenu":
        return cls(title=title)
