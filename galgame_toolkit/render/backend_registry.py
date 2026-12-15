"""角色后端注册表。"""

from __future__ import annotations

from typing import Any

from .character_backend import CharacterBackend, Rig2DBackend, StaticSpriteBackend


class CharacterBackendRegistry:
    """按名称注册和获取角色后端。"""

    # 通用格式名到后端名的映射；Live2D/Spine 原生 SDK 未接入前回退到静态后端。
    FORMAT_BACKEND = {
        "static": "static_sprite",
        "static_sprite": "static_sprite",
        "live2d": "static_sprite",
        "ruic": "rig2d",
        "ruic2d": "rig2d",
        "rig2d": "rig2d",
        "spine": "static_sprite",
    }

    BACKEND_FACTORIES = {
        "static_sprite": StaticSpriteBackend,
        "rig2d": Rig2DBackend,
    }

    def __init__(self, default_backend: CharacterBackend | None = None, resolver: Any | None = None):
        self._backends: dict[str, CharacterBackend] = {}
        self._factories: dict[str, Any] = {}
        self._resolver = resolver
        self.default_backend = default_backend or StaticSpriteBackend()
        self.register("static_sprite", self.default_backend)

    def register(self, name: str, backend: CharacterBackend) -> None:
        """注册已构造的后端实例；可覆盖内置同名后端。"""

        self._backends[name] = backend

    def register_factory(self, name: str, factory: Any) -> None:
        """注册后端工厂（``factory(resolver)`` 或 ``factory()``），供外部自写后端接入。"""

        self._factories[name] = factory

    def get(self, name: str | None = None) -> CharacterBackend:
        if name is None:
            return self.default_backend
        backend_name = self.FORMAT_BACKEND.get(name, name)
        if backend_name in self._backends:
            return self._backends[backend_name]
        factory = self._factories.get(backend_name) or self.BACKEND_FACTORIES.get(backend_name)
        if factory is None:
            raise KeyError(f"角色后端不存在: {name}")
        try:
            instance = factory(self._resolver)
        except TypeError:
            instance = factory()
        self._backends[backend_name] = instance
        return instance

    def backend_for_format(self, model_format: str | None) -> CharacterBackend:
        return self.get(self.FORMAT_BACKEND.get(model_format or "static"))

    def names(self) -> list[str]:
        return sorted(self._backends.keys())
