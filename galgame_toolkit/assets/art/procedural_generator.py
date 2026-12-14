"""程序化 / Web 渲染后端契约（未接引擎的占位途径，当前不产出图片）。

对照 PixelCore 这类浏览器/程序化引擎：本工具库**不内置 WebGL2 引擎**，也不把
某一种渲染技术写死；这里只固化中立契约 —— 请求规格、通道/视图、确定性
seed/t 与降级口径。真实引擎通过 :class:`ProceduralEngineAdapter` 注入接入，
核心后端不改。

环境适配：探测只判断"是否已对接程序化引擎"（适配器或引擎端点至少其一），
不主动访问外部服务；缺引擎、适配器失败或返回空时返回 ``success=False`` 与
明确 ``reason``，不伪装出图。

边界：本机硬件 WebGL2 与跨进程浏览器对接尚未打通，本后端当前只落契约与
降级占位；接入真实引擎时，实现适配器协议并注入即可，无需改动本文件。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from .generator import GenerateRequest, GenerateResult, ImageGeneratorBackend


@runtime_checkable
class ProceduralEngineAdapter(Protocol):
    """外部程序化引擎适配器协议。

    将来对接 PixelCore 类引擎时实现本协议：把请求与规格交给引擎采样，
    返回 PNG 字节；引擎进程、浏览器与渲染细节封闭在适配器内，不外泄到核心。
    """

    def render(self, request: GenerateRequest, spec: Any) -> bytes:
        """按请求与规格渲染一帧/一张表，返回 PNG 字节；失败抛异常。"""
        ...


class ProceduralGeneratorBackend(ImageGeneratorBackend):
    """程序化 / Web 渲染后端占位实现。

    未注入适配器或未配置引擎端点时，只返回未生成结果与明确原因，不产出
    占位图；注入适配器后由适配器负责真实采样与解码。
    """

    key = "procedural"

    def __init__(
        self,
        engine_endpoint: str | None = None,
        engine_kind: str = "generic",
        adapter: ProceduralEngineAdapter | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.engine_endpoint = (
            engine_endpoint or os.environ.get("PROCEDURAL_ENGINE_ENDPOINT") or ""
        ).rstrip("/")
        self.engine_kind = engine_kind
        self.timeout = timeout
        self._adapter = adapter

    # ---------- 探测与契约 ----------

    def has_engine(self) -> bool:
        """是否已对接程序化引擎：适配器或引擎端点至少其一。"""

        return self._adapter is not None or bool(self.engine_endpoint)

    def ping(self) -> bool:
        """是否具备对接条件；不主动探活外部服务。"""

        return self.has_engine()

    @staticmethod
    def _extract_spec(request: GenerateRequest) -> Any:
        """从请求 meta 取帧规格（FrameSpec 对象或其字典），无则返回 None。"""

        return request.meta.get("frame_spec")

    def generate(self, request: GenerateRequest, output_dir: str | Path) -> GenerateResult:
        errors = request.validate()
        if errors:
            return self._validation_failure(request, errors)
        # 1. 未对接引擎：明确降级，不伪造出图。
        if not self.has_engine():
            return GenerateResult(
                output_path=None,
                backend_key=self.key,
                success=False,
                prompt=request.prompt,
                warnings=["未对接程序化/Web 渲染引擎（无适配器、无引擎端点），未产出图片"],
                meta={"reachable": False, "pixel_generated": False, "reason": "engine_unavailable"},
            )

        adapter = self._adapter
        # 2. 配了端点但尚未提供适配器：跨进程对接未接入，不臆造 HTTP 调用。
        if adapter is None:
            return GenerateResult(
                output_path=None,
                backend_key=self.key,
                success=False,
                prompt=request.prompt,
                warnings=["程序化引擎端点已配置，但未注入适配器；跨进程对接尚未接入"],
                meta={"reachable": True, "pixel_generated": False, "reason": "adapter_not_available"},
            )

        spec = self._extract_spec(request)
        views = request.meta.get("views")
        try:
            image_bytes = adapter.render(request, spec)
        except Exception as exc:  # 适配器失败不伪装成功
            return GenerateResult(
                output_path=None,
                backend_key=self.key,
                success=False,
                prompt=request.prompt,
                warnings=[f"程序化引擎适配器调用失败：{exc}"],
                meta={"reachable": True, "pixel_generated": False, "reason": "adapter_failed"},
            )

        if not image_bytes:
            return GenerateResult(
                output_path=None,
                backend_key=self.key,
                success=False,
                prompt=request.prompt,
                warnings=["程序化引擎返回空图片，未产出 PNG"],
                meta={"reachable": True, "pixel_generated": False, "reason": "empty_result"},
            )

        target_dir = Path(output_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        seed_tag = request.seed if request.seed is not None else "auto"
        output_path = target_dir / f"procedural_{self.engine_kind}_{seed_tag}.png"
        output_path.write_bytes(image_bytes)

        return GenerateResult(
            output_path=output_path,
            backend_key=self.key,
            success=True,
            prompt=request.prompt,
            warnings=["图片由程序化/Web 引擎生成；角色形象、服装与授权需人工复查"],
            meta={
                "reachable": True,
                "pixel_generated": True,
                "source": "procedural",
                "engine_kind": self.engine_kind,
                "views": list(views) if views else None,
            },
        )
