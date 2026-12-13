"""台词打字机状态机。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TypewriterState:
    """单条台词的打字机展示状态。"""

    text: str = ""
    index: int = 0
    complete: bool = False

    @property
    def visible_text(self) -> str:
        return self.text[: self.index]

    def reset(self, text: str) -> None:
        self.text = text
        self.index = 0
        self.complete = False

    def advance(self, count: int = 1) -> None:
        if count < 0:
            raise ValueError("打字机推进数量不能为负")
        self.index = min(len(self.text), self.index + count)
        self.complete = self.index >= len(self.text)

    def complete_now(self) -> None:
        self.index = len(self.text)
        self.complete = True


class TypewriterController:
    """管理当前台词的打字机节奏。"""

    def __init__(self, type_speed: float = 0.03):
        self.type_speed = type_speed
        self.state = TypewriterState()

    def show(self, text: str) -> TypewriterState:
        self.state.reset(text)
        return self.state

    def advance(self, count: int = 1) -> TypewriterState:
        self.state.advance(count)
        return self.state

    def complete(self) -> TypewriterState:
        self.state.complete_now()
        return self.state

    def visible_text(self) -> str:
        return self.state.visible_text

    @classmethod
    def from_dict(cls, data: dict[str, object] | None = None) -> "TypewriterController":
        data = data or {}
        controller = cls(type_speed=float(data.get("type_speed", 0.03)))
        controller.state = TypewriterState(
            text=str(data.get("text", "")),
            index=int(data.get("index", 0)),
            complete=bool(data.get("complete", False)),
        )
        return controller

    def to_dict(self) -> dict[str, object]:
        return {
            "text": self.state.text,
            "index": self.state.index,
            "visible_text": self.visible_text(),
            "complete": self.state.complete,
            "type_speed": self.type_speed,
        }
