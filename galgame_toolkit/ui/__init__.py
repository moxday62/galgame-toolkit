"""选项与菜单 UI 数据结构。"""

from .choice import ChoiceMenu
from .choice_layout import ChoiceButton, ChoiceLayout, ChoiceLayoutConfig
from .event_mapper import map_raw_event
from .input_event import InputEvent
from .menu import MainMenu
from .settings import SettingsState

__all__ = [
    "ChoiceMenu",
    "ChoiceButton",
    "ChoiceLayout",
    "ChoiceLayoutConfig",
    "InputEvent",
    "MainMenu",
    "SettingsState",
    "map_raw_event",
]
