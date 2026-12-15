"""集中可调参数的适配窗口。

这里把"难解耦、需要按环境或项目调参"的旋钮收拢到一个数据对象：后端选择、
ComfyUI 端点、在线/人工降级开关、默认采样参数、视觉 QA 色板预算、程序化引擎
适配位，以及一个自由 ``extra`` 扩展位。

- 调用方可以构造一个 ``ToolkitSettings`` 传给后端工厂/流水线，不必改库内代码；
- 既有工厂函数仍保留显式参数，显式参数优先、缺省回落到 settings；
- 本对象只承载配置，不直接拉起任何后端进程。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..visual.checks import PALETTE_COLORS_MAX


@dataclass
class ToolkitSettings:
    """工具库适配窗口配置。

    default_backend: 默认绘图后端 key（null / comfyui / nano_banana / procedural）。
    comfyui_base_url: 本机 ComfyUI 服务端点。
    allow_online / allow_manual: 是否允许在线后端与人工蒙版途径（降级开关）。
    width / height / steps / cfg / sampler / scheduler: 绘图默认采样参数。
    palette_budget: 视觉 QA 调色板色数预算上限。
    engine_endpoint / engine_kind: 程序化/Web 引擎适配位（procedural 后端用）。
    extra: 第三方扩展旋钮挂载位，键值自由存放。
    """

    default_backend: str = "null"
    comfyui_base_url: str = "http://127.0.0.1:8188"
    allow_online: bool = True
    allow_manual: bool = True

    width: int = 1024
    height: int = 1536
    steps: int = 25
    cfg: float = 7.0
    sampler: str = "euler"
    scheduler: str = "normal"

    palette_budget: int = PALETTE_COLORS_MAX

    engine_endpoint: str | None = None
    engine_kind: str = "generic"

    extra: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        """校验取值范围；返回错误列表，空列表表示合法。"""

        errors: list[str] = []
        if self.width <= 0 or self.height <= 0:
            errors.append("画幅宽高必须为正整数")
        if self.steps <= 0:
            errors.append("采样步数必须为正整数")
        if self.cfg < 0:
            errors.append("CFG 不能为负")
        if self.palette_budget <= 0:
            errors.append("色板预算必须为正整数")
        if self.default_backend not in {
            "null",
            "comfyui",
            "nano_banana",
            "procedural",
        }:
            errors.append(f"未知默认绘图后端: {self.default_backend!r}")
        return errors

    def get(self, key: str, default: Any = None) -> Any:
        """读取扩展位配置；主字段优先，其次 ``extra``。"""

        if hasattr(self, key):
            return getattr(self, key)
        return self.extra.get(key, default)

    def to_dict(self) -> dict[str, Any]:
        return {
            "default_backend": self.default_backend,
            "comfyui_base_url": self.comfyui_base_url,
            "allow_online": self.allow_online,
            "allow_manual": self.allow_manual,
            "width": self.width,
            "height": self.height,
            "steps": self.steps,
            "cfg": self.cfg,
            "sampler": self.sampler,
            "scheduler": self.scheduler,
            "palette_budget": self.palette_budget,
            "engine_endpoint": self.engine_endpoint,
            "engine_kind": self.engine_kind,
            "extra": dict(self.extra),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ToolkitSettings":
        """从字典构造；已知键入主字段，未知键收进 ``extra``，避免破坏扩展。"""

        known = {
            "default_backend",
            "comfyui_base_url",
            "allow_online",
            "allow_manual",
            "width",
            "height",
            "steps",
            "cfg",
            "sampler",
            "scheduler",
            "palette_budget",
            "engine_endpoint",
            "engine_kind",
        }
        payload = dict(data)
        extra = dict(payload.pop("extra", {}) or {})
        for key in list(payload):
            if key not in known:
                extra[key] = payload.pop(key)
        payload["extra"] = extra
        return cls(**payload)
