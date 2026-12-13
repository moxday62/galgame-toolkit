"""AI 绘图后端抽象与生成结果。

这一层负责「从提示词到出图」，与抠图（matting）链路分开：
- 后端只暴露统一的 generate / ping 接口；
- 真实实现可以是本机 ComfyUI、本地扩散模型进程、在线文生图 API 或占位后端；
- 不随包携带任何 checkpoint、LoRA 或生成图片。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class GenerateRequest:
    """一次绘图请求（文生图 / 图生图）。

    prompt: 正向提示词；
    negative_prompt: 负向提示词；
    seed: 随机种子，None 时由后端自取；
    width / height: 画布尺寸；
    steps: 采样步数；
    cfg: CFG 权重；
    sampler: 采样器名称；
    checkpoint: 模型/checkpoint 名称；
    lora: LoRA 名称（可选）；
    reference_images: 参考图本地路径列表（图生图/角色一致性用；后端负责上传或读取字节）；
    image_strength: 参考图重绘强度 / denoise，0~1；越大越偏离参考图；
    meta: 后端扩展参数。
    """

    prompt: str
    negative_prompt: str = ""
    seed: int | None = None
    width: int = 1024
    height: int = 1536
    steps: int = 25
    cfg: float = 7.0
    sampler: str = "euler"
    scheduler: str = "normal"
    checkpoint: str | None = None
    lora: str | None = None
    lora_strength_model: float = 1.0
    lora_strength_clip: float = 1.0
    controlnet_name: str | None = None
    controlnet_image: str | None = None
    controlnet_strength: float = 1.0
    controlnet_mode: str = "balanced"
    mask_image: str | None = None
    inpaint_grow_mask: int = 4
    upscale_model: str | None = None
    upscale_scale: float = 2.0
    reference_images: tuple[str, ...] = field(default_factory=tuple)
    image_strength: float = 0.7
    # 可选独立 VAE 覆盖（models/vae 下文件名）；缺省取 checkpoint 自带 VAE。
    vae_name: str | None = None
    # IPAdapter 视觉参考：角色/服装/质感三路分别注入 attention，与参考图重绘通道独立。
    # 每项结构：{"role": "char"|"outfit"|"style", "path": str, "weight": float,
    #           "weight_type": "linear"|"style transfer", "end_at": float}
    ipadapter_refs: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    ipadapter_model: str | None = None
    clip_vision: str | None = None
    # Hires 二次采样（潜空间细化）：一段全噪采样 → LatentUpscaleBy → 二段低 denoise 细化。
    hires_enabled: bool = False
    hires_steps: int = 20
    hires_denoise: float = 0.5
    hires_scale_by: float = 1.5
    hires_method: str = "nearest-exact"
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "prompt": self.prompt,
            "negative_prompt": self.negative_prompt,
            "seed": self.seed,
            "width": self.width,
            "height": self.height,
            "steps": self.steps,
            "cfg": self.cfg,
            "sampler": self.sampler,
            "scheduler": self.scheduler,
            "checkpoint": self.checkpoint,
            "lora": self.lora,
            "lora_strength_model": self.lora_strength_model,
            "lora_strength_clip": self.lora_strength_clip,
            "controlnet_name": self.controlnet_name,
            "controlnet_image": self.controlnet_image,
            "controlnet_strength": self.controlnet_strength,
            "controlnet_mode": self.controlnet_mode,
            "mask_image": self.mask_image,
            "inpaint_grow_mask": self.inpaint_grow_mask,
            "upscale_model": self.upscale_model,
            "upscale_scale": self.upscale_scale,
            "reference_images": list(self.reference_images),
            "image_strength": self.image_strength,
            "vae_name": self.vae_name,
            "ipadapter_refs": [dict(ref) for ref in self.ipadapter_refs],
            "ipadapter_model": self.ipadapter_model,
            "clip_vision": self.clip_vision,
            "hires_enabled": self.hires_enabled,
            "hires_steps": self.hires_steps,
            "hires_denoise": self.hires_denoise,
            "hires_scale_by": self.hires_scale_by,
            "hires_method": self.hires_method,
            "meta": dict(self.meta),
        }


@dataclass(frozen=True)
class GenerateResult:
    """单次绘图结果。"""

    output_path: str | Path | None
    backend_key: str = "null"
    success: bool = False
    prompt_id: str | None = None
    prompt: str = ""
    warnings: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "output_path": str(self.output_path) if self.output_path else None,
            "backend_key": self.backend_key,
            "success": self.success,
            "prompt_id": self.prompt_id,
            "prompt": self.prompt,
            "warnings": self.warnings,
            "meta": self.meta,
        }


class ImageGeneratorBackend:
    """绘图后端抽象。"""

    key: str = "abstract"

    def generate(self, request: GenerateRequest, output_dir: str | Path) -> GenerateResult:
        """按请求生成图片并落到 output_dir；具体后端负责采样与解码。"""

        raise NotImplementedError

    def ping(self) -> bool:
        """探测后端是否可用。默认不访问外部服务。"""

        return False


class NullImageGeneratorBackend(ImageGeneratorBackend):
    """占位后端：不真正采样，只返回未生成结果。"""

    key = "null"

    def ping(self) -> bool:
        return True

    def generate(self, request: GenerateRequest, output_dir: str | Path) -> GenerateResult:
        return GenerateResult(
            output_path=None,
            backend_key=self.key,
            success=False,
            prompt=request.prompt,
            warnings=["未接入真实绘图后端，仅生成请求规格；未产出图片"],
            meta={"pixel_generated": False},
        )
