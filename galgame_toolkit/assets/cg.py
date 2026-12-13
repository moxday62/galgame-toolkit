from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CGState:
    """屏幕上的单个 CG 状态。"""

    cg_id: str
    path: str | None = None
    layer: str = "cg"
    scale: float = 1.0
    visible: bool = True
    extra: dict[str, Any] = field(default_factory=dict)


class CGLayer:
    """管理剧情节点插入的整幅 CG。

    CG 与背景、角色立绘分层；同一时刻只保留一个当前 CG 节点状态，
    后续可扩展多 CG 叠加和图层排序。
    """

    def __init__(self) -> None:
        self.current: CGState | None = None

    def show(
        self,
        cg_id: str,
        path: str | None = None,
        layer: str = "cg",
        scale: float = 1.0,
        visible: bool = True,
        **extra: Any,
    ) -> CGState:
        state = CGState(
            cg_id=cg_id,
            path=path,
            layer=layer,
            scale=scale,
            visible=visible,
            extra=extra,
        )
        self.current = state
        return state

    def hide(self) -> None:
        self.current = None

    def set_visible(self, visible: bool) -> None:
        if self.current is not None:
            self.current.visible = visible

    def clear(self) -> None:
        self.current = None
