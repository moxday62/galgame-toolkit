"""输入事件抽象与快捷键分类。

后端把键盘/鼠标/触摸统一转换成 `InputEvent`；引擎按事件类型做导航、
确认、补全文本或回退。这里只做事件分类，不绑定具体窗口框架。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# 确认键：回车、空格、小回车
CONFIRM_KEYS = {"enter", "space", "return", "kp_enter"}
# 导航上移
NAV_UP_KEYS = {"up", "arrow_up", "w"}
# 导航下移
NAV_DOWN_KEYS = {"down", "arrow_down", "s"}
# 回退键：Esc、鼠标右键
ROLLBACK_KEYS = {"escape", "esc", "right_click"}


@dataclass
class InputEvent:
    """统一输入事件，后端把键盘/鼠标/触摸转换成这个结构。

    kind: `mouse_click`、`key_press` 或 `quit`；
    x/y: 鼠标坐标；button: 鼠标键（0 左键 / 2 右键）；
    key: 按键名；target/target_index: 命中目标；
    payload: 后端附带的扩展信息。
    """

    kind: str
    x: int | None = None
    y: int | None = None
    button: int | None = None
    key: str | None = None
    target: str | None = None
    target_index: int | None = None
    payload: dict[str, Any] = field(default_factory=dict)

    @property
    def is_quit(self) -> bool:
        return self.kind == "quit"

    @property
    def is_mouse_click(self) -> bool:
        return self.kind == "mouse_click"

    @property
    def is_mouse_left(self) -> bool:
        return self.is_mouse_click and self.button in (0, None)

    @property
    def is_mouse_right(self) -> bool:
        return self.is_mouse_click and self.button == 2

    @property
    def is_key_press(self) -> bool:
        return self.kind == "key_press"

    @property
    def is_confirm_key(self) -> bool:
        return self.is_key_press and self.key in CONFIRM_KEYS

    @property
    def is_nav_up(self) -> bool:
        return self.is_key_press and self.key in NAV_UP_KEYS

    @property
    def is_nav_down(self) -> bool:
        return self.is_key_press and self.key in NAV_DOWN_KEYS

    @property
    def is_rollback_key(self) -> bool:
        if self.is_mouse_right:
            return True
        return self.is_key_press and self.key in ROLLBACK_KEYS

    @property
    def number_index(self) -> int | None:
        """数字键 1..9 转换为选项索引 0..8；非数字键返回 None。"""

        if not self.is_key_press or self.key is None:
            return None
        if len(self.key) == 1 and "1" <= self.key <= "9":
            return int(self.key) - 1
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "x": self.x,
            "y": self.y,
            "button": self.button,
            "key": self.key,
            "target": self.target,
            "target_index": self.target_index,
            "payload": self.payload,
        }
