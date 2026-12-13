from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class DialogueLine:
    speaker: str
    text: str
    voice: str | None = None
    style: dict[str, Any] = field(default_factory=dict)


class DialoguePresenter:
    """对话展示层。

    当前版本只负责整理台词、打字机文本与历史记录；
    后续可接入 pygame、Web 前端或其他 GUI。
    """

    def __init__(self, type_speed: float = 0.03):
        self.type_speed = type_speed
        self.visible_lines: list[DialogueLine] = []

    def show_line(self, speaker: str, text: str, voice: str | None = None, **style: Any) -> DialogueLine:
        line = DialogueLine(speaker=speaker, text=text, voice=voice, style=style)
        self.visible_lines.append(line)
        return line

    @staticmethod
    def typewriter(text: str, index: int) -> str:
        if index < 0:
            raise ValueError("打字机索引不能为负")
        return text[:index]

    def clear(self) -> None:
        self.visible_lines.clear()
