from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .state import GameState


@dataclass
class HistoryRecord:
    node_id: str
    speaker: str
    text: str
    voice: str | None
    variables: dict[str, Any]
    flags: list[str]


class HistoryViewer:
    """对话回顾工具。"""

    def __init__(self, state: GameState):
        self.state = state

    def records(self) -> list[HistoryRecord]:
        return [
            HistoryRecord(
                node_id=record.get("node_id", ""),
                speaker=record.get("speaker", ""),
                text=record.get("text", ""),
                voice=record.get("voice"),
                variables=dict(record.get("variables", {})),
                flags=list(record.get("flags", [])),
            )
            for record in self.state.history
        ]

    def latest(self, limit: int = 10) -> list[HistoryRecord]:
        return self.records()[-limit:]

    def search(self, keyword: str) -> list[HistoryRecord]:
        keyword = keyword.lower()
        return [
            record
            for record in self.records()
            if keyword in record.text.lower() or keyword in record.speaker.lower()
        ]
