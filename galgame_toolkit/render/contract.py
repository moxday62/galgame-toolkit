"""渲染侧契约接口。

把渲染适配层与调度器对引擎状态的读取面收口成协议，避免直接绑定具体
引擎类：

- ``SceneSource``：渲染侧读取的引擎状态面。真实实现是
  :class:`galgame_toolkit.engine.GalGameEngine`；测试桩、回放器或外部引擎
  桥接只要提供同一组属性与 ``handle_input`` 即可被 ``SceneAdapter`` /
  ``RenderLoop`` 消费。
- ``SceneBuilder``：把状态源整理成一帧 :class:`RenderScene` 的装配器协议。

说明：适配层在拼装对话框/选项时仍会读取引擎内部的帧快照方法，这部分
属于引擎与渲染之间的内部约定，不暴露在公开协议面上；接入新状态源时
需自行补齐对应快照能力。
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from .scene import RenderScene


@runtime_checkable
class SceneSource(Protocol):
    """渲染侧消费的引擎状态源。"""

    background: Any
    cg: Any
    characters: Any
    settings: Any
    effects: Any
    audio: Any
    resources: Any
    choice_layout: Any
    current_node: Any

    def handle_input(self, event: Any) -> None:
        """把归一化后的输入事件分发回状态源。"""
        ...


@runtime_checkable
class SceneBuilder(Protocol):
    """状态源到渲染场景的装配器。"""

    def build_scene(self, source: SceneSource) -> RenderScene:
        """把当前状态源整理成一帧渲染场景。"""
        ...
