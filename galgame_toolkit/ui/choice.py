from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ChoiceItem:
    text: str
    next: str
    effects: dict[str, Any]
    enabled: bool = True
    hint: str | None = None


class ChoiceMenu:
    def __init__(self, choices: list[dict[str, Any]]):
        self.items = [
            ChoiceItem(
                text=choice["text"],
                next=choice["next"],
                effects=choice.get("effects", {}),
                enabled=choice.get("enabled", True),
                hint=choice.get("hint"),
            )
            for choice in choices
        ]
        self.selected_index = 0

    def visible_items(self) -> list[ChoiceItem]:
        return [item for item in self.items if item.enabled]

    def get(self, index: int) -> ChoiceItem:
        if index < 0 or index >= len(self.items):
            raise IndexError(f"选项编号越界: {index}")
        return self.items[index]

    def move_up(self) -> ChoiceItem:
        self.selected_index = (self.selected_index - 1) % len(self.items)
        return self.get(self.selected_index)

    def move_down(self) -> ChoiceItem:
        self.selected_index = (self.selected_index + 1) % len(self.items)
        return self.get(self.selected_index)

    def selected(self) -> ChoiceItem:
        return self.get(self.selected_index)

    def to_dict(self) -> dict[str, Any]:
        return {
            "items": [item.__dict__ for item in self.items],
            "selected_index": self.selected_index,
        }
