"""LLM 适配器接口与默认占位实现。

真实 LLM 接入时，继承这个接口即可；当前库不内置任何厂商 SDK，也不把模型调用写进引擎循环。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from .outline import StoryOutline


class StoryAdapter(ABC):
    """大纲到剧情脚本的适配器接口。"""

    @abstractmethod
    def adapt(self, outline: StoryOutline) -> dict[str, Any]:
        """返回可导出的脚本数据结构。"""
        raise NotImplementedError


class PlaceholderStoryAdapter(StoryAdapter):
    """默认占位适配器：只保留大纲结构，不做模型扩写。"""

    def adapt(self, outline: StoryOutline) -> dict[str, Any]:
        return {
            "outline": outline.to_dict(),
            "nodes": [],
            "asset_manifest": {
                "characters": {},
                "backgrounds": {},
                "audio": {},
            },
            "adapter": "placeholder",
        }
