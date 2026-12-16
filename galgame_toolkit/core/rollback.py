from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .state import GameState, StateSnapshot


@dataclass
class RollbackEntry:
    snapshot: StateSnapshot
    node_id: str
    label: str = ""
    #: 进入本节点前的演出层快照（背景 / 在场角色），回滚时一并恢复。
    scene: dict[str, Any] = field(default_factory=dict)


class RollbackManager:
    """节点跳转历史与回滚栈。

    每次进入节点前保存快照；rollback() 可回到上一个节点。
    """

    def __init__(self, state: GameState, max_entries: int = 100):
        self.state = state
        self.max_entries = max_entries
        self._entries: list[RollbackEntry] = []

    def push(self, node_id: str, label: str = "", scene: dict[str, Any] | None = None) -> None:
        entry = RollbackEntry(
            snapshot=self.state.snapshot(),
            node_id=node_id,
            label=label,
            scene=scene or {},
        )
        self._entries.append(entry)
        if len(self._entries) > self.max_entries:
            self._entries.pop(0)

    def can_rollback(self) -> bool:
        return bool(self._entries)

    def rollback(self) -> RollbackEntry:
        if not self._entries:
            raise ValueError("没有可回滚的历史节点")
        entry = self._entries.pop()
        self.state.restore(entry.snapshot)
        return entry

    def clear(self) -> None:
        self._entries.clear()

    def history(self) -> list[RollbackEntry]:
        return list(self._entries)
