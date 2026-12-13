from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ActiveEffect:
    name: str
    duration: float = 0.0
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class CameraState:
    position: tuple[int, int] = (0, 0)
    zoom: float = 1.0
    rotation: float = 0.0
    shake_strength: int = 0


class EffectManager:
    """演出效果队列。

    这里先记录效果名与参数；引擎层可将其映射为淡入淡出、震动、闪光、黑屏等实际表现。
    """

    def __init__(self):
        self.queue: list[ActiveEffect] = []
        self.camera = CameraState()

    def add(self, name: str, duration: float = 0.0, **params: Any) -> ActiveEffect:
        effect = ActiveEffect(name=name, duration=duration, params=params)
        self.queue.append(effect)
        return effect

    def fade_in(self, duration: float = 0.5) -> ActiveEffect:
        return self.add("fade_in", duration)

    def fade_out(self, duration: float = 0.5) -> ActiveEffect:
        return self.add("fade_out", duration)

    def shake(self, duration: float = 0.3, strength: int = 5) -> ActiveEffect:
        self.camera.shake_strength = strength
        return self.add("shake", duration, strength=strength)

    def flash(self, color: str = "white", duration: float = 0.2) -> ActiveEffect:
        return self.add("flash", duration, color=color)

    def move_camera(self, x: int, y: int, zoom: float = 1.0, rotation: float = 0.0) -> None:
        self.camera.position = (x, y)
        self.camera.zoom = zoom
        self.camera.rotation = rotation

    def apply_node_effects(self, effects: list[dict[str, Any]]) -> None:
        for effect in effects:
            name = effect["name"]
            duration = effect.get("duration", 0.0)
            params = effect.get("params", {})
            self.add(name, duration, **params)

    def clear(self) -> None:
        self.queue.clear()
        self.camera = CameraState()
