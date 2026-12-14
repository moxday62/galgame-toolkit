"""后端原始事件到统一 `InputEvent` 的归一化映射。

环境做宽：输入既可以是后端无关的 `dict`，也可以是带属性的事件对象（如 pygame
event）；本模块不导入任何窗口框架，也不会把未知事件抛成异常。无法识别的事件
返回 `None`，由调用方忽略。

按键名约定：后端传入字符串键名（如 ``"enter"``、``"up"``、``"2"``）并归一化为
小写；若后端给的是框架整数键码（pygame ``event.key``），需先经框架自身的
``key.name`` 转成字符串再传入，避免不同框架键码互不通用。
"""

from __future__ import annotations

from typing import Any

from .input_event import InputEvent

_MOUSE_KINDS = {
    "mouse",
    "mouse_click",
    "mouse_press",
    "mousedown",
    "mousebuttondown",
    "click",
}
_KEY_KINDS = {
    "key",
    "key_press",
    "keydown",
    "keyboard",
    "press",
}
_QUIT_KINDS = {
    "quit",
    "close",
    "windowclose",
    "window_closed",
    "windowcloseevent",
    "terminate",
    "exit",
}

# pygame 鼠标按键常量（1 左 / 2 中 / 3 右）-> InputEvent.button（左 0 / 中 1 / 右 2）
_PYGAME_BUTTON = {1: 0, 2: 1, 3: 2}


def _get(raw: Any, key: str, default: Any = None) -> Any:
    if isinstance(raw, dict):
        return raw.get(key, default)
    return getattr(raw, key, default)


def _as_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _normalize_kind(raw: Any) -> str | None:
    kind = _get(raw, "type")
    if kind is None:
        kind = _get(raw, "kind")
    if kind is None:
        return None
    kind = str(kind).strip().lower()
    if kind in _QUIT_KINDS:
        return "quit"
    if kind in _MOUSE_KINDS:
        return "mouse_click"
    if kind in _KEY_KINDS:
        return "key_press"
    return None


def _normalize_button(value: Any) -> int | None:
    button = _as_int(value)
    if button is None:
        return None
    return _PYGAME_BUTTON.get(button, button)


def _normalize_key(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, int):
        # 未绑定框架时无法把 K_ 常量转名；原样转字符串透传，由后端补键名。
        return str(value)
    return str(value).strip().lower()


def map_raw_event(raw: Any) -> InputEvent | None:
    """把后端原始事件归一化成 `InputEvent`；识别不了返回 `None`。

    鼠标事件读取 ``button`` 与 ``x``/``y``（或 ``pos`` 元组）；按键事件读取
    ``key``。坐标缺失时不伪造点击位置。
    """
    if raw is None:
        return None

    kind = _normalize_kind(raw)
    if kind is None:
        return None

    if kind == "quit":
        return InputEvent(kind="quit")

    if kind == "mouse_click":
        button = _normalize_button(_get(raw, "button"))
        x = _as_int(_get(raw, "x"))
        y = _as_int(_get(raw, "y"))
        if x is None or y is None:
            pos = _get(raw, "pos")
            if pos is not None:
                x, y = _as_int(pos[0]), _as_int(pos[1])
        return InputEvent(kind="mouse_click", x=x, y=y, button=button)

    key = _normalize_key(_get(raw, "key"))
    if key is None:
        return None
    return InputEvent(kind="key_press", key=key)
