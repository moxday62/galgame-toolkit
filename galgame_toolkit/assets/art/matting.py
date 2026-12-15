"""角色抠图 / 背景分割后端接口。

当前层不直接下载或绑定具体分割模型。后端按统一接口返回前景、蒙版、置信度和风险报告；
具体实现可以是本地 ComfyUI、rembg、BiRefNet、SAM、在线 API 或人工蒙版导入。
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urljoin
from urllib.request import urlopen

from .border_policy import BorderPolicy, BorderReport
from .comfy_probe import ComfyUIProbe
from .spec import CharacterArtSpec


@dataclass(frozen=True)
class MattingResult:
    """单次抠图结果。"""

    source_path: str | Path | None
    foreground_path: str | Path | None = None
    mask_path: str | Path | None = None
    confidence: float | None = None
    backend_key: str = "null"
    report: BorderReport = field(default_factory=lambda: BorderReport())
    warnings: list[str] = field(default_factory=list)
    needs_review: bool = False
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_path": str(self.source_path) if self.source_path else None,
            "foreground_path": str(self.foreground_path) if self.foreground_path else None,
            "mask_path": str(self.mask_path) if self.mask_path else None,
            "confidence": self.confidence,
            "backend_key": self.backend_key,
            "report": self.report.to_dict(),
            "warnings": self.warnings,
            "needs_review": self.needs_review,
            "meta": self.meta,
        }


class MattingBackend(ABC):
    """抠图后端抽象。

    外部自写适配器时继承本类并实现 :meth:`segment`；:meth:`ping` 可选覆盖。
    输入素材路径与 :class:`CharacterArtSpec` 规格，返回 :class:`MattingResult`
    （前景/蒙版/置信度/风险报告）；不可用时返回带复查标记的结果，不伪装完成。
    """

    key: str = "abstract"

    @abstractmethod
    def segment(self, image_path: str | Path, spec: CharacterArtSpec) -> MattingResult:
        """把输入素材分割为前景与蒙版；具体后端负责像素处理。"""

        raise NotImplementedError

    def ping(self) -> bool:
        """探测后端是否可用。默认不访问外部服务。"""

        return False


class LargeModelMattingBackend(MattingBackend):
    """大模型自主抠图后端抽象。

    这里的“大模型”指调用方提供的视觉模型/多模态接口，由模型自己判断主体并返回前景或蒙版；
    不绑定本地小模型、人工蒙版或某一家在线服务。真实请求实现由子类完成。
    """

    key = "large_model"

    def __init__(self, endpoint: str | None = None, model: str | None = None, timeout: float = 10.0) -> None:
        self.endpoint = endpoint
        self.model = model
        self.timeout = timeout

    def ping(self) -> bool:
        return bool(self.endpoint)

    def segment(self, image_path: str | Path, spec: CharacterArtSpec) -> MattingResult:
        report = BorderPolicy().evaluate(spec)
        if not self.endpoint:
            return MattingResult(
                source_path=image_path,
                backend_key=self.key,
                report=report,
                warnings=["大模型抠图接口未配置 endpoint；请接入视觉模型服务或调用方标注接口"],
                needs_review=True,
                meta={"reachable": False, "pixel_processed": False, "model": self.model},
            )

        return MattingResult(
            source_path=image_path,
            backend_key=self.key,
            report=report,
            warnings=["大模型接口已配置，但真实请求与蒙版落盘尚未接入"],
            needs_review=bool(report.body_risk_regions),
            meta={"reachable": True, "pixel_processed": False, "model": self.model, "endpoint": self.endpoint},
        )


class NullMattingBackend(MattingBackend):
    """空后端：不处理像素，只返回规格与风险报告。"""

    key = "null"

    def segment(self, image_path: str | Path, spec: CharacterArtSpec) -> MattingResult:
        report = BorderPolicy().evaluate(spec)
        return MattingResult(
            source_path=image_path,
            backend_key=self.key,
            report=report,
            warnings=["当前未接入真实抠图后端，仅生成边框/主体风险报告"],
            needs_review=bool(report.body_risk_regions),
            meta={"pixel_processed": False},
        )

    def ping(self) -> bool:
        return True


class RembgBackend(MattingBackend):
    """本地 rembg Python 后端接口。

    依赖 rembg 和对应模型可选安装；当前先做依赖探测和明确降级，不把模型下载强绑到核心包。
    真实像素处理留待接入 rembg 会话时补充。
    """

    key = "rembg"

    def __init__(self, model_name: str = "u2net") -> None:
        self.model_name = model_name

    def ping(self) -> bool:
        import importlib.util

        return importlib.util.find_spec("rembg") is not None

    def segment(self, image_path: str | Path, spec: CharacterArtSpec) -> MattingResult:
        report = BorderPolicy().evaluate(spec)
        if not self.ping():
            return MattingResult(
                source_path=image_path,
                backend_key=self.key,
                report=report,
                warnings=["rembg 未安装；可通过可选依赖 `matting` 安装后再使用本地小模型"],
                needs_review=True,
                meta={"reachable": False, "pixel_processed": False, "model_name": self.model_name},
            )

        try:
            from rembg import new_session, remove

            source_path = Path(image_path)
            if not source_path.exists():
                return MattingResult(
                    source_path=image_path,
                    backend_key=self.key,
                    report=report,
                    warnings=[f"输入图片不存在：{source_path}"],
                    needs_review=True,
                    meta={"reachable": True, "pixel_processed": False, "model_name": self.model_name},
                )

            output_path = source_path.with_name(f"{source_path.stem}.cutout.png")
            session = new_session(self.model_name)
            with source_path.open("rb") as input_file:
                result_bytes = remove(input_file.read(), session=session)
            output_path.write_bytes(result_bytes)

            return MattingResult(
                source_path=image_path,
                foreground_path=output_path,
                backend_key=self.key,
                report=report,
                warnings=["rembg 已完成本地分割；发丝、裙边和身体关键区域仍需人工复查"],
                needs_review=bool(report.body_risk_regions),
                meta={"reachable": True, "pixel_processed": True, "model_name": self.model_name},
            )
        except Exception as exc:  # rembg/onnx 模型下载或运行失败时不伪装成功
            return MattingResult(
                source_path=image_path,
                backend_key=self.key,
                report=report,
                warnings=[f"rembg 分割失败：{exc}"],
                needs_review=True,
                meta={"reachable": True, "pixel_processed": False, "model_name": self.model_name},
            )


class ComfyUIBackend(MattingBackend):
    """本机 ComfyUI HTTP 后端。

    支持服务探测、上传图片、提交本地背景移除工作流、轮询历史并下载输出。
    工作流节点结构与本地模型清单由 `ComfyUIProbe` 校验；服务未启动时返回不可达与复查标记。
    """

    key = "comfyui"

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8188",
        timeout: float = 3.0,
        model_name: str | None = None,
        output_dir: str | Path | None = None,
        poll_timeout: float = 120.0,
        poll_interval: float = 1.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.model_name = model_name
        self.output_dir = Path(output_dir) if output_dir else None
        self.poll_timeout = poll_timeout
        self.poll_interval = poll_interval
        self.probe = ComfyUIProbe(base_url=base_url, timeout=timeout)

    def _system_url(self) -> str:
        return urljoin(self.base_url + "/", "system_stats")

    def ping(self) -> bool:
        return self.probe.ping()

    def segment(self, image_path: str | Path, spec: CharacterArtSpec) -> MattingResult:
        report = BorderPolicy().evaluate(spec)
        if not self.ping():
            return MattingResult(
                source_path=image_path,
                backend_key=self.key,
                report=report,
                warnings=[f"ComfyUI 服务未响应：{self.base_url}"],
                needs_review=True,
                meta={"reachable": False, "pixel_processed": False},
            )

        capability = self.probe.probe()
        warnings = list(capability.warnings)
        if not capability.local_removal_node:
            warnings.append("ComfyUI 缺少本地背景移除节点，不能提交本地分割工作流")
            return MattingResult(
                source_path=image_path,
                backend_key=self.key,
                report=report,
                warnings=warnings,
                needs_review=True,
                meta={"reachable": True, "pixel_processed": False, "capability": capability.to_dict()},
            )

        model_name = self.model_name or (capability.local_removal_models[0] if capability.local_removal_models else None)
        if not model_name:
            warnings.append("本地背景移除模型未下载；请先把 BiRefNet/RMBG/u2net 类模型放入 background_removal 目录")
            return MattingResult(
                source_path=image_path,
                backend_key=self.key,
                report=report,
                warnings=warnings,
                needs_review=True,
                meta={"reachable": True, "pixel_processed": False, "capability": capability.to_dict()},
            )

        source = Path(image_path)
        if not source.exists():
            return MattingResult(
                source_path=image_path,
                backend_key=self.key,
                report=report,
                warnings=[f"输入图片不存在：{source}"],
                needs_review=True,
                meta={"reachable": True, "pixel_processed": False, "model_name": model_name},
            )

        try:
            uploaded = self.probe.upload_image(source)
            workflow = self.probe.build_removal_workflow(uploaded, model_name)
            workflow_errors = self.probe.validate_workflow(workflow)
            if workflow_errors:
                return MattingResult(
                    source_path=image_path,
                    backend_key=self.key,
                    report=report,
                    warnings=workflow_errors,
                    needs_review=True,
                    meta={"reachable": True, "pixel_processed": False, "model_name": model_name},
                )

            queue_result = self.probe.queue_prompt(workflow)
            prompt_id = queue_result.get("prompt_id")
            if not prompt_id:
                return MattingResult(
                    source_path=image_path,
                    backend_key=self.key,
                    report=report,
                    warnings=["ComfyUI 未返回 prompt_id"],
                    needs_review=True,
                    meta={"reachable": True, "pixel_processed": False, "model_name": model_name, "queue_result": queue_result},
                )

            history = self._wait_history(prompt_id)
            output_dir = self.output_dir or source.parent / "comfyui_output"
            saved = self.probe.download_output(history, output_dir)
            foreground_path = next(iter(saved.values()), None)
            mask_path = foreground_path

            if foreground_path is None:
                return MattingResult(
                    source_path=image_path,
                    backend_key=self.key,
                    report=report,
                    warnings=["ComfyUI 工作流完成，但未找到输出图片"],
                    needs_review=True,
                    meta={"reachable": True, "pixel_processed": False, "model_name": model_name, "prompt_id": prompt_id},
                )

            return MattingResult(
                source_path=image_path,
                foreground_path=foreground_path,
                mask_path=mask_path,
                backend_key=self.key,
                report=report,
                warnings=warnings + ["ComfyUI 已输出主体蒙版；透明前景合成、发丝/裙边复查仍需后续处理"],
                needs_review=bool(report.body_risk_regions),
                meta={
                    "reachable": True,
                    "pixel_processed": True,
                    "model_name": model_name,
                    "prompt_id": prompt_id,
                    "output_files": {key: str(value) for key, value in saved.items()},
                },
            )
        except Exception as exc:  # 上传/队列/历史/下载失败时不伪装成功
            return MattingResult(
                source_path=image_path,
                backend_key=self.key,
                report=report,
                warnings=[f"ComfyUI 分割失败：{exc}"],
                needs_review=True,
                meta={"reachable": True, "pixel_processed": False, "model_name": self.model_name},
            )

    def _wait_history(self, prompt_id: str) -> dict[str, Any]:
        deadline = time.monotonic() + self.poll_timeout
        while time.monotonic() < deadline:
            history = self.probe.fetch_history(prompt_id)
            entry = history.get(prompt_id)
            if entry and entry.get("outputs"):
                return entry
            time.sleep(self.poll_interval)
        raise TimeoutError(f"等待 ComfyUI 输出超时：{prompt_id}")
