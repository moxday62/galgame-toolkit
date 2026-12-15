"""AI 绘图后端抽象与生成结果。

这一层负责「从提示词到出图」，与抠图（matting）链路分开：
- 后端只暴露统一的 generate / ping 接口；
- 真实实现可以是本机 ComfyUI、本地扩散模型进程、在线文生图 API 或占位后端；
- 不随包携带任何 checkpoint、LoRA 或生成图片。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VALID_CONTROLNET_MODES = {"balanced", "prompt", "negative"}
# 模型族：sdxl 走单文件 checkpoint；flux 走分离式 UNet + 双 CLIP；diffusers 走目录整包加载。
VALID_MODEL_FAMILIES = {"sdxl", "flux", "diffusers"}
# 严格限制在 0~1 的强度/重绘系数。
_CLAMPED_01_FIELDS = ("image_strength", "controlnet_strength", "hires_denoise")
# 必须为正数的比例/尺寸/步数字段。
_POSITIVE_FIELDS = ("width", "height", "steps", "upscale_scale", "hires_scale_by", "frame_count")
# AnimateDiff 运动模块要求的最少帧数（低于该帧数无时序上下文，本机实测会出噪点/条纹）。
MIN_ANIMATEDIFF_FRAMES = 16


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
    # 模型族：sdxl 单文件 checkpoint；flux 分离 UNet + 双 CLIP；diffusers 目录整包。
    model_family: str = "sdxl"
    # FLUX 分离式加载：UNet/扩散模型名、双文本编码器名（clip_l、t5xxl）、guidance、是否 GGUF 加载器。
    unet_name: str | None = None
    clip_name1: str | None = None
    clip_name2: str | None = None
    flux_guidance: float = 3.5
    flux_gguf: bool = False
    # diffusers 目录整包：models/diffusers 下含 model_index.json 的子目录相对路径。
    diffusers_path: str | None = None
    # AnimateDiff 动画帧链：运动模块文件名（models/animatediff_models），空=静态图链路。
    animatediff_model: str | None = None
    # 动画帧数；启用运动模块时作为空潜空间 batch_size，须 ≥16。
    frame_count: int = 1
    # 可选运动 LoRA 文件名；缺省由节点 autoselect，当前链路不单独挂接。
    motion_lora: str | None = None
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
            "model_family": self.model_family,
            "unet_name": self.unet_name,
            "clip_name1": self.clip_name1,
            "clip_name2": self.clip_name2,
            "flux_guidance": self.flux_guidance,
            "flux_gguf": self.flux_gguf,
            "diffusers_path": self.diffusers_path,
            "animatediff_model": self.animatediff_model,
            "frame_count": self.frame_count,
            "motion_lora": self.motion_lora,
            "meta": dict(self.meta),
        }

    def validate(self) -> list[str]:
        """校验请求字段范围与枚举；返回错误列表，空列表表示合法。"""

        errors: list[str] = []
        if not str(self.prompt or "").strip():
            errors.append("绘图提示词不能为空")

        for name in _POSITIVE_FIELDS:
            if getattr(self, name) <= 0:
                errors.append(f"参数 {name} 必须为正数")

        if self.hires_enabled and self.hires_steps < 1:
            errors.append("二段细化步数不能小于 1")
        if self.animatediff_model and self.frame_count < MIN_ANIMATEDIFF_FRAMES:
            errors.append(
                f"AnimateDiff 帧数不能小于 {MIN_ANIMATEDIFF_FRAMES}（当前 {self.frame_count}）"
            )
        if self.cfg < 0:
            errors.append("CFG 权重不能为负")
        if self.lora_strength_model < 0 or self.lora_strength_clip < 0:
            errors.append("LoRA 强度不能为负")
        if self.inpaint_grow_mask < 0:
            errors.append("蒙版膨胀像素不能为负")

        for name in _CLAMPED_01_FIELDS:
            value = getattr(self, name)
            if not (0.0 <= float(value) <= 1.0):
                errors.append(f"参数 {name} 须在 0~1 之间，当前 {value}")

        mode = str(self.controlnet_mode or "").strip().lower()
        if mode not in VALID_CONTROLNET_MODES:
            errors.append(f"未知 ControlNet 模式: {self.controlnet_mode}")

        family = str(self.model_family or "sdxl").strip().lower()
        if family not in VALID_MODEL_FAMILIES:
            errors.append(f"未知模型族: {self.model_family}")
        if family == "flux":
            if not (self.unet_name and self.clip_name1 and self.clip_name2):
                errors.append("FLUX 链路需同时提供 unet_name、clip_name1、clip_name2")
            if not self.vae_name:
                errors.append("FLUX 链路需提供独立 VAE（ae.safetensors）")
            if not (0.0 <= self.flux_guidance <= 100.0):
                errors.append("FLUX guidance 须在 0~100 之间")
        if family == "diffusers" and not self.diffusers_path:
            errors.append("diffusers 链路需提供 diffusers_path（含 model_index.json 的目录）")

        # 成对依赖：可选节点两侧必须同时提供，单边配置属于矛盾。
        if bool(self.controlnet_name) != bool(self.controlnet_image):
            if not self.controlnet_name:
                errors.append("ControlNet 缺少模型名（已给控制参考图）")
            else:
                errors.append("ControlNet 缺少控制参考图（已给模型名）")

        if self.ipadapter_refs and (not self.ipadapter_model or not self.clip_vision):
            errors.append("IPAdapter 参考缺少模型权重或 CLIP Vision 权重")

        if self.mask_image and not self.reference_images:
            errors.append("Inpaint 蒙版缺少底图参考图")

        return errors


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


class ImageGeneratorBackend(ABC):
    """绘图后端抽象。

    外部自写适配器时继承本类并实现 :meth:`generate`；:meth:`ping` 可选覆盖。
    输入为 :class:`GenerateRequest`（纯数据请求契约），返回 :class:`GenerateResult`。
    后端不可用、缺模型、超时或下载失败时，返回 ``success=False`` 与明确警告，
    不伪装出图。
    """

    key: str = "abstract"

    @abstractmethod
    def generate(self, request: GenerateRequest, output_dir: str | Path) -> GenerateResult:
        """按请求生成图片并落到 output_dir；具体后端负责采样与解码。"""

        raise NotImplementedError

    def ping(self) -> bool:
        """探测后端是否可用。默认不访问外部服务。"""

        return False

    def _validation_failure(self, request: GenerateRequest, errors: list[str]) -> GenerateResult:
        """构造校验未通过的结果；非法请求不提交到任何后端。"""

        return GenerateResult(
            output_path=None,
            backend_key=self.key,
            success=False,
            prompt=request.prompt,
            warnings=errors,
            meta={"reachable": False, "pixel_generated": False, "reason": "validation_errors"},
        )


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
