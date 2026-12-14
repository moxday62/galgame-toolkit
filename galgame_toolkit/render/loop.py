"""渲染调度器：从引擎取场景，交给具体渲染器。"""

from __future__ import annotations

import time
from typing import Any

from ..assets.resolver import ResourceResolver
from ..engine import GalGameEngine
from ..rig.repository import RigProjectRepository
from ..ui.input_event import InputEvent
from .adapter import SceneAdapter
from .backend_registry import CharacterBackendRegistry
from .character_backend import Rig2DBackend
from .renderer import NullRenderer, Renderer
from .scene import RenderScene
from ..ui.event_mapper import map_raw_event


class RenderLoop:
    """轻量渲染调度器。

    这个类不负责事件循环；只在需要绘制时从引擎收集当前场景，按角色格式
    选择后端、同步状态、推进动作时钟，并把 2D 骨骼部件姿态回写到场景
    供渲染器分层绘制。接 pygame/Web 时，事件处理可以放在后端自己的循环里。
    """

    DEFAULT_FRAME_DELTA = 1.0 / 60.0

    def __init__(
        self,
        engine: GalGameEngine,
        renderer: Renderer | None = None,
        backends: CharacterBackendRegistry | None = None,
    ):
        self.engine = engine
        self.renderer = renderer or NullRenderer()
        self.adapter = SceneAdapter()
        self._resolver = ResourceResolver(engine.resources) if engine.resources else None
        self.registry = backends or CharacterBackendRegistry(resolver=self._resolver)
        self._loaded: set[str] = set()
        self._repo = RigProjectRepository()
        self._last_time: float | None = None

    def render_current(self) -> RenderScene:
        scene = self.adapter.build_scene(self.engine)
        self._synchronize_backends(scene)
        self.renderer.render(scene)
        return scene

    def setup(self) -> None:
        scene = self.adapter.build_scene(self.engine)
        self._synchronize_backends(scene)
        self.renderer.setup(scene)

    def teardown(self) -> None:
        self.renderer.teardown()

    def process_event(self, event: InputEvent) -> RenderScene:
        """分发事件给引擎，再收集新场景。"""

        self.engine.handle_input(event)
        return self.render_current()

    def process_raw_event(self, raw: Any) -> RenderScene | None:
        """把后端原始事件归一化后分发；识别不了的事件忽略，返回 None。"""

        event = map_raw_event(raw)
        if event is None:
            return None
        return self.process_event(event)

    def _synchronize_backends(self, scene: RenderScene) -> None:
        delta = self._frame_delta()
        for character in scene.characters:
            backend = self.registry.backend_for_format(character.rig_format)
            if character.character_id not in self._loaded:
                if character.rig_path:
                    backend.load_model(character.character_id, self._load_rig(character))
                self._loaded.add(character.character_id)
            backend.apply_state(character)
            if hasattr(backend, "tick"):
                backend.tick(delta)
            if isinstance(backend, Rig2DBackend):
                character.extra["poses"] = backend.poses(character.character_id)

    def _frame_delta(self) -> float:
        now = time.monotonic()
        if self._last_time is None:
            self._last_time = now
            return self.DEFAULT_FRAME_DELTA
        delta = now - self._last_time
        self._last_time = now
        return max(0.0, min(delta, 0.1))

    def _load_rig(self, character: Any) -> Any:
        rig_path = character.rig_path
        if self._resolver is not None:
            resolved = self._resolver.rig_path(character.character_id)
            if resolved is not None:
                rig_path = str(resolved)
        return self._repo.load(rig_path)
