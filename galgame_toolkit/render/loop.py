"""渲染调度器：从引擎取场景，交给具体渲染器。"""

from __future__ import annotations

import time
from typing import Any, TYPE_CHECKING

from ..assets.resolver import ResourceResolver
from ..common.errors import EngineStateError
from ..rig.repository import RigProjectRepository
from ..ui.input_event import InputEvent
from .adapter import SceneAdapter
from .backend_registry import CharacterBackendRegistry
from .character_backend import Rig2DBackend
from .renderer import NullRenderer, Renderer
from .scene import RenderScene
from ..ui.event_mapper import map_raw_event

if TYPE_CHECKING:
    from ..engine import GalGameEngine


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
        event_source: Any = None,
    ):
        self.engine = engine
        self.renderer = renderer or NullRenderer()
        self.adapter = SceneAdapter()
        self._resolver = ResourceResolver(engine.resources) if engine.resources else None
        self.registry = backends or CharacterBackendRegistry(resolver=self._resolver)
        # 可选事件源：可调用对象，返回原始事件可迭代；缺省尝试 pygame.event.get()。
        self.event_source = event_source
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
        """把后端原始事件归一化后分发；识别不了或未进入剧情节点时忽略，返回 None。"""

        event = map_raw_event(raw)
        if event is None:
            return None
        try:
            return self.process_event(event)
        except EngineStateError:
            return None

    def poll_raw_events(self) -> list[Any]:
        """从事件源取一批原始事件；无可用窗口框架时返回空列表，不抛错。"""

        if self.event_source is not None:
            try:
                return list(self.event_source())
            except Exception:
                return []
        try:
            import pygame

            return list(pygame.event.get())
        except Exception:
            return []

    def pump_events(self) -> list[RenderScene]:
        """批量处理当前队列里的原始事件；返回各事件产生的新场景。"""

        scenes: list[RenderScene] = []
        for raw in self.poll_raw_events():
            scene = self.process_raw_event(raw)
            if scene is not None:
                scenes.append(scene)
        return scenes

    def run(self, max_frames: int | None = None, stop_on_quit: bool = True) -> int:
        """常驻主循环：setup 后每帧取事件、分发、渲染，直到退出事件或帧数上限。

        返回实际处理的帧数。无窗口框架时事件队列为空，循环按 ``max_frames``
        收敛；不传上限且没有退出事件会一直循环，调用方需自行保证停止条件。
        """

        self.setup()
        frames = 0
        try:
            while True:
                quit_seen = False
                for raw in self.poll_raw_events():
                    event = map_raw_event(raw)
                    if event is None:
                        continue
                    if stop_on_quit and event.is_quit:
                        quit_seen = True
                        continue
                    try:
                        self.process_event(event)
                    except EngineStateError:
                        continue
                self.render_current()
                frames += 1
                if quit_seen or (max_frames is not None and frames >= max_frames):
                    break
        finally:
            self.teardown()
        return frames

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
