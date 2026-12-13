"""渲染器抽象接口。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from .scene import RenderScene
from ..ui.input_event import InputEvent


class Renderer(ABC):
    """图形渲染后端接口。

    真实后端可以是 pygame、arcade、Web Canvas、Godot 桥接或 Unity 桥接；
    本库只负责传入场景数据，不内置游戏循环。
    """

    @abstractmethod
    def setup(self, scene: RenderScene) -> None:
        """初始化窗口、画布或后端资源。"""
        raise NotImplementedError

    @abstractmethod
    def render(self, scene: RenderScene) -> None:
        """把一帧场景绘制到目标后端。"""
        raise NotImplementedError

    @abstractmethod
    def teardown(self) -> None:
        """释放窗口、纹理或后端资源。"""
        raise NotImplementedError

    def run_frame(self, scene: RenderScene) -> None:
        self.render(scene)

    def handle_event(self, event: InputEvent) -> None:
        """后端可覆盖：把窗口事件传给引擎。"""

        return None


class NullRenderer(Renderer):
    """空渲染器：只记录场景，不产生窗口。"""

    def __init__(self) -> None:
        self.last_scene: RenderScene | None = None
        self.frames: list[dict[str, Any]] = []

    def setup(self, scene: RenderScene) -> None:
        self.last_scene = scene

    def render(self, scene: RenderScene) -> None:
        self.last_scene = scene
        self.frames.append(scene.to_dict())

    def teardown(self) -> None:
        self.last_scene = None
