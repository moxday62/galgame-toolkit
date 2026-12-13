from __future__ import annotations

import copy
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..common.errors import SaveError


@dataclass
class StateSnapshot:
    """可回滚的状态快照。"""

    variables: dict[str, Any]
    flags: set[str]
    history: list[dict[str, Any]]
    current_node: str | None
    route: str | None
    play_time: float


@dataclass
class GameState:
    """游戏运行时状态。

    variables: 数值或普通变量，例如好感度、计数。
    flags: 事件标签，用于条件分支与结局判定。
    history: 已展示对话记录，可用于回滚、回顾或调试。
    """

    variables: dict[str, Any] = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)
    history: list[dict[str, Any]] = field(default_factory=list)
    current_node: str | None = None
    route: str | None = None
    play_time: float = 0.0

    def set_var(self, key: str, value: Any) -> None:
        self.variables[key] = value

    def get_var(self, key: str, default: Any = None) -> Any:
        return self.variables.get(key, default)

    def add_var(self, key: str, delta: int | float) -> None:
        current = self.get_var(key, 0)
        if not isinstance(current, (int, float)):
            raise SaveError(f"变量 {key} 不是数值，无法累加")
        self.set_var(key, current + delta)

    def add_flag(self, flag: str) -> None:
        self.flags.add(flag)

    def remove_flag(self, flag: str) -> None:
        self.flags.discard(flag)

    def has_flag(self, flag: str) -> bool:
        return flag in self.flags

    def append_history(self, speaker: str, text: str, **extra: Any) -> None:
        record: dict[str, Any] = {"speaker": speaker, "text": text}
        record.update(extra)
        self.history.append(record)

    def snapshot(self) -> StateSnapshot:
        return StateSnapshot(
            variables=copy.deepcopy(self.variables),
            flags=set(self.flags),
            history=copy.deepcopy(self.history),
            current_node=self.current_node,
            route=self.route,
            play_time=self.play_time,
        )

    def restore(self, snapshot: StateSnapshot) -> None:
        self.variables = copy.deepcopy(snapshot.variables)
        self.flags = set(snapshot.flags)
        self.history = copy.deepcopy(snapshot.history)
        self.current_node = snapshot.current_node
        self.route = snapshot.route
        self.play_time = snapshot.play_time

    def to_dict(self) -> dict[str, Any]:
        return {
            "variables": copy.deepcopy(self.variables),
            "flags": sorted(self.flags),
            "history": copy.deepcopy(self.history),
            "current_node": self.current_node,
            "route": self.route,
            "play_time": self.play_time,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GameState":
        return cls(
            variables=copy.deepcopy(data.get("variables", {})),
            flags=set(data.get("flags", [])),
            history=copy.deepcopy(data.get("history", [])),
            current_node=data.get("current_node"),
            route=data.get("route"),
            play_time=data.get("play_time", 0.0),
        )

    def save(self, path: str | Path) -> None:
        data = self.to_dict()
        data["saved_at"] = time.time()
        try:
            Path(path).write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError as exc:
            raise SaveError(f"存档写入失败: {path}") from exc

    def load(self, path: str | Path) -> None:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SaveError(f"存档读取失败: {path}") from exc
        restored = self.from_dict(data)
        self.variables = restored.variables
        self.flags = restored.flags
        self.history = restored.history
        self.current_node = restored.current_node
        self.route = restored.route
        self.play_time = restored.play_time
