"""本机 ComfyUI 文生图后端。

复用 `ComfyUIProbe` 的服务探测、工作流构造、队列提交、历史轮询和下载能力；
与抠图后端（`ComfyUIBackend`）分开，避免把分割和采样链路混在一起。
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from .comfy_probe import ComfyUIProbe
from .generator import (
    GenerateRequest,
    GenerateResult,
    ImageGeneratorBackend,
)


class ComfyUIGeneratorBackend(ImageGeneratorBackend):
    """本机 ComfyUI HTTP 文生图后端。

    服务未启动、缺少采样节点或模型不可用时，返回明确的失败结果与警告，
    不伪装成已出图；真实采样结果由服务端工作流决定。
    """

    key = "comfyui"

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8188",
        timeout: float = 3.0,
        checkpoint: str | None = None,
        output_dir: str | Path | None = None,
        poll_timeout: float = 180.0,
        poll_interval: float = 1.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.checkpoint = checkpoint
        self.output_dir = Path(output_dir) if output_dir else None
        self.poll_timeout = poll_timeout
        self.poll_interval = poll_interval
        self.probe = ComfyUIProbe(base_url=base_url, timeout=timeout)

    def ping(self) -> bool:
        return self.probe.ping()

    def generate(self, request: GenerateRequest, output_dir: str | Path) -> GenerateResult:
        warnings: list[str] = []
        errors = request.validate()
        if errors:
            return self._validation_failure(request, errors)
        if not self.ping():
            return GenerateResult(
                output_path=None,
                backend_key=self.key,
                success=False,
                prompt=request.prompt,
                warnings=[f"ComfyUI 服务未响应：{self.base_url}"],
                meta={"reachable": False, "pixel_generated": False},
            )

        capability = self.probe.probe()
        warnings.extend(capability.warnings)
        if request.animatediff_model and not capability.animatediff_node:
            warnings.append("未检测到 AnimateDiff 节点（ADE_AnimateDiffLoaderGen1），运动模块可能不被服务端识别")
        family = str(request.model_family or "sdxl").lower()
        if family == "flux":
            if request.ipadapter_refs or request.controlnet_name:
                warnings.append("FLUX 段暂不挂 IPAdapter / ControlNet（缺 FLUX 专用权重与控制模型），相关字段被忽略；LoRA 与 Hires 已支持；采样 CFG 固定 1.0")
        if family == "diffusers":
            warnings.append("diffusers 链路经原生 DiffusersLoader 加载（节点已标记 DEPRECATED），整包目录需含 model_index.json")

        payload = request.to_dict()
        payload["checkpoint"] = request.checkpoint or self.checkpoint

        reference_path = self._first_existing_reference(request.reference_images)
        uploaded_mask = self._upload_existing(request.mask_image)
        controlnet_uploaded = self._upload_existing(request.controlnet_image)
        if controlnet_uploaded is not None:
            payload["controlnet_image_uploaded"] = controlnet_uploaded
        elif request.controlnet_name:
            warnings.append("ControlNet 控制参考图本地路径不存在，未接入 ControlNet 条件")

        # IPAdapter 视觉参考：逐路上传到 input 目录，按 refs 顺序配对；
        # 路径不存在的路跳过并告警，不影响其余链路。
        ipadapter_uploaded: list[dict[str, str]] = []
        for ref in request.ipadapter_refs:
            ref_path = ref.get("path") if isinstance(ref, dict) else None
            uploaded = self._upload_existing(ref_path)
            if uploaded is not None:
                ipadapter_uploaded.append(uploaded)
            elif ref_path:
                warnings.append(f"IPAdapter 参考图本地路径不存在，跳过：{Path(ref_path).name}")
        if ipadapter_uploaded:
            payload["ipadapter_uploaded"] = ipadapter_uploaded
            payload["ipadapter_refs"] = [dict(ref) for ref in request.ipadapter_refs]

        if reference_path is not None:
            uploaded = self.probe.upload_image(reference_path)
            workflow = self.probe.build_img2img_workflow(
                payload, uploaded, uploaded_mask=uploaded_mask
            )
            workflow_errors = self.probe.validate_img2img_workflow(workflow)
            warnings.append(f"图生图：参考图 {Path(reference_path).name}，重绘强度 {request.image_strength}")
            if uploaded_mask is not None:
                warnings.append(f"Inpaint 蒙版：{Path(request.mask_image).name}，蒙版膨胀 {request.inpaint_grow_mask}px")
            if controlnet_uploaded is not None:
                warnings.append(f"ControlNet：{Path(request.controlnet_image).name}，强度 {request.controlnet_strength}")
            if request.upscale_model:
                warnings.append(f"放大模型：{request.upscale_model}，倍数 {request.upscale_scale}")
        else:
            workflow = self.probe.build_txt2img_workflow(payload)
            workflow_errors = self.probe.validate_txt2img_workflow(workflow)
            if request.reference_images:
                warnings.append("参考图本地路径不存在，已降级为文生图")
            if request.mask_image:
                warnings.append("Inpaint 蒙版路径不存在，未接入局部重绘")
            if controlnet_uploaded is not None:
                warnings.append(f"ControlNet：{Path(request.controlnet_image).name}，强度 {request.controlnet_strength}")
            if request.upscale_model:
                warnings.append(f"放大模型：{request.upscale_model}，倍数 {request.upscale_scale}")
        if workflow_errors:
            return GenerateResult(
                output_path=None,
                backend_key=self.key,
                success=False,
                prompt=request.prompt,
                warnings=workflow_errors,
                meta={"reachable": True, "pixel_generated": False, "capability": capability.to_dict()},
            )

        try:
            queue_result = self.probe.queue_prompt(workflow)
            prompt_id = queue_result.get("prompt_id")
            if not prompt_id:
                return GenerateResult(
                    output_path=None,
                    backend_key=self.key,
                    success=False,
                    prompt=request.prompt,
                    warnings=["ComfyUI 未返回 prompt_id"],
                    meta={"reachable": True, "pixel_generated": False, "queue_result": queue_result},
                )

            history = self._wait_history(prompt_id)
            target_dir = Path(output_dir)
            saved = self.probe.download_output(history, target_dir)
            output_path = next(iter(saved.values()), None)

            if output_path is None:
                return GenerateResult(
                    output_path=None,
                    backend_key=self.key,
                    success=False,
                    prompt=request.prompt,
                    warnings=["ComfyUI 工作流完成，但未找到输出图片"],
                    meta={"reachable": True, "pixel_generated": False, "prompt_id": prompt_id},
                )

            return GenerateResult(
                output_path=output_path,
                backend_key=self.key,
                success=True,
                prompt_id=prompt_id,
                prompt=request.prompt,
                warnings=warnings + ["图片由本机 ComfyUI 采样生成；角色服装与授权需人工核对"],
                meta={
                    "reachable": True,
                    "pixel_generated": True,
                    "mode": "img2img" if reference_path is not None else "txt2img",
                    "checkpoint": payload["checkpoint"],
                    "lora": request.lora,
                    "controlnet": request.controlnet_name,
                    "inpaint": request.mask_image is not None,
                    "upscale": request.upscale_model,
                    "animatediff": request.animatediff_model,
                    "frame_count": request.frame_count,
                    "model_family": request.model_family,
                    "unet": request.unet_name,
                    "diffusers_path": request.diffusers_path,
                    "output_files": {key: str(value) for key, value in saved.items()},
                },
            )
        except Exception as exc:  # 提交/轮询/下载失败时不伪装成功
            return GenerateResult(
                output_path=None,
                backend_key=self.key,
                success=False,
                prompt=request.prompt,
                warnings=[f"ComfyUI 文生图失败：{exc}"],
                meta={"reachable": True, "pixel_generated": False, "checkpoint": self.checkpoint},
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

    @staticmethod
    def _first_existing_reference(references: tuple[str, ...]) -> str | None:
        """返回第一张本地存在的参考图路径；都不存在返回 None。"""

        for path in references:
            if path and Path(path).exists():
                return path
        return None

    def _upload_existing(self, path: str | None) -> dict[str, str] | None:
        """路径存在则上传到 ComfyUI input 目录并返回文件名 dict；否则返回 None。"""

        if not path or not Path(path).exists():
            return None
        return self.probe.upload_image(path)
