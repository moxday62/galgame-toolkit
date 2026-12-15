"""选项布局、命中检测与键盘选中状态。

布局参数集中在 :class:`ChoiceLayoutConfig`；默认值复现原有竖排、底部起排几何，
既有调用 ``ChoiceLayout(width=..., height=...)`` 与按钮命中行为保持兼容。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .input_event import InputEvent

ORIENTATIONS = {"vertical", "grid"}
ALIGNS = {"left", "center", "right"}
POSITIONS = {"top", "center", "bottom"}


@dataclass(frozen=True)
class ChoiceLayoutConfig:
    """选项按钮布局配置。

    orientation: ``vertical`` 单列竖排或 ``grid`` 多列网格。
    align: 按钮水平对齐；position: 整组按钮在画面的竖向位置。
    margin_x: 左右边距；button_height / gap: 按钮高与间距；columns: 网格列数。
    button_width: 按钮定宽，``None`` 按可用宽度自适应；top_offset: 顶部起排偏移。
    """

    orientation: str = "vertical"
    align: str = "left"
    position: str = "bottom"
    margin_x: int = 80
    button_height: int = 56
    gap: int = 16
    columns: int = 1
    button_width: int | None = None
    top_offset: int = 120

    def __post_init__(self) -> None:
        if self.orientation not in ORIENTATIONS:
            raise ValueError(f"非法布局方向: {self.orientation!r}")
        if self.align not in ALIGNS:
            raise ValueError(f"非法对齐: {self.align!r}")
        if self.position not in POSITIONS:
            raise ValueError(f"非法位置: {self.position!r}")
        if self.columns < 1:
            raise ValueError("网格列数必须 ≥ 1")


@dataclass
class ChoiceButton:
    index: int
    text: str
    x: int
    y: int
    width: int
    height: int
    selected: bool = False
    payload: dict[str, Any] = field(default_factory=dict)

    def contains(self, x: int, y: int) -> bool:
        return self.x <= x <= self.x + self.width and self.y <= y <= self.y + self.height


class ChoiceLayout:
    """把当前节点选项排成可命中按钮，并维护当前高亮项。"""

    def __init__(
        self,
        width: int = 1280,
        height: int = 720,
        config: ChoiceLayoutConfig | None = None,
    ):
        self.width = width
        self.height = height
        self.config = config or ChoiceLayoutConfig()
        self.selected_index = 0
        self._buttons: list[ChoiceButton] = []

    def _horizontal_geometry(self, available_w: int) -> tuple[int, int]:
        """按对齐方式返回单个按钮的 ``(x, width)``。"""

        cfg = self.config
        if cfg.button_width is not None:
            width = min(cfg.button_width, available_w)
        else:
            width = available_w
        if cfg.align == "center":
            x = (self.width - width) // 2
        elif cfg.align == "right":
            x = self.width - cfg.margin_x - width
        else:
            x = cfg.margin_x
        return x, width

    def _start_y(self, count: int) -> int:
        cfg = self.config
        block = count * cfg.button_height + max(0, count - 1) * cfg.gap
        if cfg.position == "top":
            return cfg.top_offset
        if cfg.position == "center":
            return max(0, (self.height - block) // 2)
        # bottom：保留原有底部起排基准（距底 300）。
        return self.height - 300

    def build(self, choices: list[dict[str, Any]]) -> list[ChoiceButton]:
        cfg = self.config
        buttons: list[ChoiceButton] = []
        available_w = self.width - 2 * cfg.margin_x
        start_y = self._start_y(len(choices))

        for index, choice in enumerate(choices):
            if cfg.orientation == "grid" and cfg.columns > 1:
                col_w = (available_w - cfg.gap * (cfg.columns - 1)) // cfg.columns
                row, col = divmod(index, cfg.columns)
                x = cfg.margin_x + col * (col_w + cfg.gap)
                y = start_y + row * (cfg.button_height + cfg.gap)
                width = col_w
            else:
                x, width = self._horizontal_geometry(available_w)
                y = start_y + index * (cfg.button_height + cfg.gap)
            buttons.append(
                ChoiceButton(
                    index=index,
                    text=choice.get("text", ""),
                    x=x,
                    y=y,
                    width=width,
                    height=cfg.button_height,
                    selected=index == self.selected_index,
                    payload=choice,
                )
            )
        if self.selected_index >= len(buttons):
            self.selected_index = max(0, len(buttons) - 1)
        self._buttons = buttons
        self._mark_selected()
        return buttons

    def move_up(self) -> int:
        count = len(self._buttons)
        if count == 0:
            return 0
        self.selected_index = (self.selected_index - 1) % count
        self._mark_selected()
        return self.selected_index

    def move_down(self) -> int:
        count = len(self._buttons)
        if count == 0:
            return 0
        self.selected_index = (self.selected_index + 1) % count
        self._mark_selected()
        return self.selected_index

    def select(self, index: int) -> bool:
        count = len(self._buttons)
        if count == 0 or index < 0 or index >= count:
            return False
        self.selected_index = index
        self._mark_selected()
        return True

    @property
    def buttons(self) -> list[ChoiceButton]:
        return list(self._buttons)

    def selected_button(self) -> ChoiceButton | None:
        if not self._buttons:
            return None
        return self._buttons[min(self.selected_index, len(self._buttons) - 1)]

    def hit_test(self, event: InputEvent, buttons: list[ChoiceButton]) -> ChoiceButton | None:
        if not event.is_mouse_left or event.x is None or event.y is None:
            return None
        for button in buttons:
            if button.contains(event.x, event.y):
                self.selected_index = button.index
                self._mark_selected(buttons)
                return button
        return None

    def _mark_selected(self, buttons: list[ChoiceButton] | None = None) -> None:
        targets = buttons if buttons is not None else self._buttons
        for button in targets:
            button.selected = button.index == self.selected_index
