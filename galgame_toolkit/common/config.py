"""全局配置与路径约定。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class GameConfig:
    """游戏基础配置。

    asset_root: 资源根目录，资源注册表会基于该目录解析相对路径。
    save_dir: 存档目录。
    dialogue: 对话展示层默认参数。
    """

    title: str = "Untitled Galgame"
    asset_root: Path = field(default_factory=lambda: Path("assets"))
    save_dir: Path = field(default_factory=lambda: Path("saves"))
    dialogue: dict[str, Any] = field(default_factory=lambda: {
        "type_speed": 0.03,
        "history_limit": 100,
    })
    endings: dict[str, int] = field(default_factory=lambda: {
        "good": 8,
        "bad": -3,
    })
    settings: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        """校验对话默认参数范围；返回错误列表，空列表表示合法。"""

        errors: list[str] = []
        dialogue = self.dialogue or {}
        type_speed = dialogue.get("type_speed")
        if type_speed is not None:
            if isinstance(type_speed, bool) or not isinstance(type_speed, (int, float)) or type_speed < 0:
                errors.append("打字速度不能为负")
        history_limit = dialogue.get("history_limit")
        if history_limit is not None:
            if isinstance(history_limit, bool) or not isinstance(history_limit, int) or history_limit < 0:
                errors.append("历史记录条数必须为非负整数")
        return errors

    def resolve_asset(self, relative_path: str | Path) -> Path:
        path = Path(relative_path)
        if path.is_absolute():
            return path
        return self.asset_root / path

    def ensure_save_dir(self) -> Path:
        self.save_dir.mkdir(parents=True, exist_ok=True)
        return self.save_dir

    @classmethod
    def default(cls, title: str = "Untitled Galgame") -> "GameConfig":
        return cls(title=title)
