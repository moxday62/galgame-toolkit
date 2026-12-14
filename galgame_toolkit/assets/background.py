from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class BackgroundState:
    path: str
    overlay_color: str | None = None
    transparency: int = 100
    extra: dict[str, Any] = field(default_factory=dict)


class BackgroundLayer:
    def __init__(self):
        self.current: BackgroundState | None = None

    def set(
        self,
        path: str,
        overlay_color: str | None = None,
        transparency: int = 100,
        **extra: Any,
    ) -> BackgroundState:
        self.current = BackgroundState(
            path=path,
            overlay_color=overlay_color,
            transparency=max(0, min(100, transparency)),
            extra=extra,
        )
        return self.current

    def clear(self) -> None:
        self.current = None
