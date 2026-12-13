"""二阶弹簧阻尼物理，用于发束、耳朵、尾巴等根梢段的滞后摆动。

数值模型与参考查看器的 ``Spring1D`` 对齐：
``加速度 = 刚度 * (目标 - 当前) - 阻尼 * 速度 + 外冲量``。
不依赖游戏引擎，可在离线动作评估或单元测试中直接步进。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Spring1D:
    """单轴弹簧阻尼振子。

    ``stiffness`` 越大回弹越快；``damping`` 越大越不易过冲振荡。
    未配置时使用一组偏稳的默认值，避免发丝类部件出现明显抖动。
    """

    stiffness: float = 120.0
    damping: float = 12.0
    x: float = 0.0
    v: float = 0.0

    def reset(self, target: float = 0.0) -> None:
        self.x = target
        self.v = 0.0

    def step(self, target: float, dt: float, impulse: float = 0.0) -> float:
        """推进一个时间步，返回当前位移。

        ``impulse`` 用于头部角速度/动作切换瞬间给尾段一个瞬时踢脚速度。
        """

        dt = max(0.0, min(dt, 0.05))
        acceleration = self.stiffness * (target - self.x) - self.damping * self.v + impulse
        self.v += acceleration * dt
        self.x += self.v * dt
        return self.x

    def to_dict(self) -> dict[str, Any]:
        return {"stiffness": self.stiffness, "damping": self.damping, "x": self.x, "v": self.v}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Spring1D":
        return cls(
            stiffness=float(data.get("stiffness", 120.0)),
            damping=float(data.get("damping", 12.0)),
            x=float(data.get("x", 0.0)),
            v=float(data.get("v", 0.0)),
        )


@dataclass
class RigSpringSet:
    """一具骨骼上可配置的弹簧集合，按部件段 ID 索引。"""

    springs: dict[str, Spring1D] = field(default_factory=dict)

    def ensure(self, key: str, stiffness: float = 120.0, damping: float = 12.0) -> Spring1D:
        if key not in self.springs:
            self.springs[key] = Spring1D(stiffness=stiffness, damping=damping)
        return self.springs[key]

    def step(self, targets: dict[str, float], dt: float, impulses: dict[str, float] | None = None) -> dict[str, float]:
        impulses = impulses or {}
        result: dict[str, float] = {}
        for key, target in targets.items():
            spring = self.ensure(key)
            result[key] = spring.step(target, dt, impulse=impulses.get(key, 0.0))
        return result

    def reset(self) -> None:
        for spring in self.springs.values():
            spring.reset(0.0)

    def to_dict(self) -> dict[str, Any]:
        return {key: spring.to_dict() for key, spring in self.springs.items()}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RigSpringSet":
        return cls(springs={key: Spring1D.from_dict(item) for key, item in data.items()})
