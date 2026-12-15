"""对话框文本排版（纯 Python，不绑定具体渲染后端）。

只负责把台词按可用宽度折行、计算行高与总高度，并给出对齐/内边距/裁剪等
排版建议；字体度量、着色、富文本样式分段由具体渲染后端在拿到行列表后处理。
当前折行以“字符数”为宽度代理，中文按字符断开；西文长词也会在超长时逐字符
断开，避免单行溢出。
"""

from __future__ import annotations

from dataclasses import dataclass, field

# 文本对齐方式。
ALIGNMENTS = {"left", "center", "right", "justify"}
DEFAULT_ALIGN = "left"
DEFAULT_ELLIPSIS = "…"


@dataclass(frozen=True)
class TextBox:
    """文本框几何与排版参数。

    x / y: 文本框左上原点；width / height: 框尺寸（0 表示不限制）。
    padding: 内边距，可为单个数值或 ``(left, top, right, bottom)`` 四元组。
    align: 对齐方式；max_lines: 最多可见行数，``None`` 不限。
    """

    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0
    padding: int | tuple[int, int, int, int] = 0
    align: str = DEFAULT_ALIGN
    max_lines: int | None = None

    def normalized_padding(self) -> tuple[int, int, int, int]:
        """返回规范化的 ``(left, top, right, bottom)`` 内边距。"""

        if isinstance(self.padding, int):
            return (self.padding, self.padding, self.padding, self.padding)
        if len(self.padding) == 2:
            return (self.padding[0], self.padding[1], self.padding[0], self.padding[1])
        return tuple(self.padding)  # type: ignore[return-value]

    def content_box(self) -> tuple[int, int, int, int]:
        """去掉内边距后的可用区域 ``(x, y, width, height)``。"""

        left, top, right, bottom = self.normalized_padding()
        width = max(0, self.width - left - right)
        height = max(0, self.height - top - bottom)
        return self.x + left, self.y + top, width, height


@dataclass
class DialogueLayout:
    """一段台词折行后的排版结果。"""

    lines: list[str]
    font_size: int
    line_height: int
    total_height: int
    align: str = DEFAULT_ALIGN
    padding: tuple[int, int, int, int] = (0, 0, 0, 0)
    truncated: bool = False
    visible_lines: list[str] = field(default_factory=list)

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


def _validate_align(align: str) -> str:
    if align not in ALIGNMENTS:
        raise ValueError(f"非法对齐方式: {align!r}（可选 {sorted(ALIGNMENTS)}）")
    return align


def _apply_max_lines(
    lines: list[str],
    max_lines: int | None,
    ellipsis: str,
) -> tuple[list[str], bool]:
    """按最大可见行数裁剪；超限时最后一行补省略号。返回 ``(可见行, 是否截断)``。"""

    if max_lines is None or max_lines <= 0 or len(lines) <= max_lines:
        return list(lines), False

    visible = list(lines[:max_lines])
    last = visible[-1]
    if ellipsis and not last.endswith(ellipsis):
        visible[-1] = last + ellipsis
    return visible, True


def layout_dialogue(
    text: str | None,
    font_size: int = 24,
    line_height: int | None = None,
    max_chars: int = 28,
    align: str = DEFAULT_ALIGN,
    padding: int | tuple[int, int, int, int] = 0,
    max_lines: int | None = None,
    ellipsis: str = DEFAULT_ELLIPSIS,
) -> DialogueLayout:
    """折行并计算行高与总高度，可选对齐、内边距与行数裁剪。

    ``line_height`` 缺省时按 ``font_size * 1.4`` 取整；空文本总高度为 0。
    ``align`` 为 ``left/center/right/justify``；``padding`` 为单值或四元组内边距；
    ``max_lines`` 限制可见行数，超出标记 ``truncated`` 并在末行补省略号。
    """

    size = max(1, int(font_size))
    if line_height is None:
        line_height = max(1, round(size * 1.4))
    _validate_align(align)

    if isinstance(padding, int):
        pad = (padding, padding, padding, padding)
    elif len(padding) == 2:
        pad = (padding[0], padding[1], padding[0], padding[1])
    else:
        pad = tuple(padding)  # type: ignore[assignment]

    # 内边距按字符宽度近似收窄可用单行长度（宽度代理仍是字符数）。
    inner_chars = max(1, max_chars - pad[0] - pad[2]) if max_chars > 0 else max_chars
    lines = wrap_text(text, inner_chars)
    visible, truncated = _apply_max_lines(lines, max_lines, ellipsis)
    total_height = len(visible) * line_height
    return DialogueLayout(
        lines=lines,
        font_size=size,
        line_height=line_height,
        total_height=total_height,
        align=align,
        padding=pad,
        truncated=truncated,
        visible_lines=visible,
    )


def layout_text(text: str | None, box: TextBox, font_size: int = 24, line_height: int | None = None, max_chars: int = 28) -> DialogueLayout:
    """在给定 ``TextBox`` 内排版文本；对齐、内边距、行数裁剪从框配置读取。"""

    return layout_dialogue(
        text,
        font_size=font_size,
        line_height=line_height,
        max_chars=max_chars,
        align=box.align,
        padding=box.padding,
        max_lines=box.max_lines,
    )
