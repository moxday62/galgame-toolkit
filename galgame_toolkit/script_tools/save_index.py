"""存档索引管理。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..common.errors import SaveError


@dataclass
class SaveSlot:
    slot_id: str
    file_path: str
    node_id: str | None = None
    title: str = ""
    created_at: float | None = None
    updated_at: float | None = None
    meta: dict[str, Any] = field(default_factory=dict)


class SaveIndex:
    """维护多个存档槽位的索引信息。

    实际存档内容仍由 GameState 写入；索引只记录槽位摘要。
    """

    def __init__(self, slots: dict[str, SaveSlot] | None = None):
        self.slots = slots or {}

    def add_slot(self, slot: SaveSlot) -> None:
        self.slots[slot.slot_id] = slot

    def get_slot(self, slot_id: str) -> SaveSlot:
        if slot_id not in self.slots:
            raise SaveError(f"存档槽位不存在: {slot_id}")
        return self.slots[slot_id]

    def remove_slot(self, slot_id: str) -> None:
        self.slots.pop(slot_id, None)

    def save(self, path: str | Path) -> None:
        data = {
            "slots": {
                slot_id: slot.__dict__
                for slot_id, slot in self.slots.items()
            }
        }
        Path(path).write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: str | Path) -> "SaveIndex":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        slots = {
            slot_id: SaveSlot(**slot_data)
            for slot_id, slot_data in data.get("slots", {}).items()
        }
        return cls(slots)
