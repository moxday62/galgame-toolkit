"""对话框文本排版（纯 Python，不绑定具体渲染后端）。

只负责把台词按可用宽度折行、计算行高与总高度；字体度量、着色、富文本样式
分段由具体渲染后端在拿到行列表后处理。当前折行以“字符数”为宽度代理，
中文按字符断开；西文长词也会在超长时逐字符断开，避免单行溢出。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DialogueLayout:
    """一段台词折行后的排版结果。"""

    lines: list[str]
    font_size: int
    line_height: int
    total_height: int

    @property
    def line_count(self) -> int:
        return len(self.lines)


def wrap_text(text: str | None, max_chars: int) -> list[str]:
    """把文本按 ``max_chars`` 个字符折行。

    - 空文本或 None 返回空列表；
    - 显式换行 ``\\n`` 强制断行；
    - 每行去掉首尾空白，保留内部空格；
    - ``max_chars`` 小于等于 0 时不限制单行长度，整段一行。
    """
    if not text:
        return []
    if max_chars <= 0:
        return [segment.strip() for segment in str(text).split("\n") if segment.strip()]

    lines: list[str] = []
    for segment in str(text).split("\n"):
        segment = segment.strip()
        if not segment:
            continue
        current = ""
        for char in segment:
            if len(current) >= max_chars:
                lines.append(current.strip())
                current = ""
            current += char
        if current.strip():
            lines.append(current.strip())
    return lines


def layout_dialogue(
    text: str | None,
    font_size: int = 24,
    line_height: int | None = None,
    max_chars: int = 28,
) -> DialogueLayout:
    """折行并计算行高与总高度。

    ``line_height`` 缺省时按 ``font_size * 1.4`` 取整；空文本总高度为 0。
    """
    size = max(1, int(font_size))
    if line_height is None:
        line_height = max(1, round(size * 1.4))
    lines = wrap_text(text, max_chars)
    total_height = len(lines) * line_height
    return DialogueLayout(
        lines=lines,
        font_size=size,
        line_height=line_height,
        total_height=total_height,
    )
