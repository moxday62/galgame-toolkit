"""ComfyUI 服务与工作流探测。

只读取服务端节点信息和模型清单，不强制下载分割模型。真实抠图工作流提交时，
本地后端优先使用 `LoadBackgroundRemovalModel` + `RemoveBackground`；不可用时，
注册表降级到在线 API、人工蒙版或空后端。
"""

from __future__ import annotations

import json
import mimetypes
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.error import URLError, HTTPError
from urllib.parse import urljoin, urlencode
from urllib.request import Request, urlopen

REMOVAL_LOADER_NODE = "LoadBackgroundRemovalModel"
REMOVE_NODE = "RemoveBackground"
REMOTE_REMOVAL_NODES = {
    "BriaRemoveImageBackground",
    "RecraftRemoveBackgroundNode",
}
ANIMATEDIFF_LOADER_NODE = "ADE_AnimateDiffLoaderGen1"


@dataclass(frozen=True)
class ComfyUICapability:
    """ComfyUI 当前可用的抠图能力。"""

    reachable: bool
    version: str | None = None
    local_removal_models: list[str] = field(default_factory=list)
    local_removal_node: bool = False
    remote_removal_nodes: list[str] = field(default_factory=list)
    animatediff_node: bool = False
    endpoint: str = "http://127.0.0.1:8188"
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "reachable": self.reachable,
            "version": self.version,
            "endpoint": self.endpoint,
            "local_removal_models": self.local_removal_models,
            "local_removal_node": self.local_removal_node,
            "remote_removal_nodes": self.remote_removal_nodes,
            "animatediff_node": self.animatediff_node,
            "warnings": self.warnings,
        }


class ComfyUIProbe:
    """探测本机 ComfyUI 的版本、本地分割模型和可用节点。"""

    def __init__(self, base_url: str = "http://127.0.0.1:8188", timeout: float = 5.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _get_json(self, path: str) -> Any:
        url = urljoin(self.base_url + "/", path)
        with urlopen(url, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def _post_json(self, path: str, payload: dict[str, Any]) -> Any:
        url = urljoin(self.base_url + "/", path)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = Request(url, data=body, headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def ping(self) -> bool:
        try:
            self._get_json("system_stats")
            return True
        except (URLError, OSError, TimeoutError, ValueError):
            return False

    def probe(self) -> ComfyUICapability:
        if not self.ping():
            return ComfyUICapability(
                reachable=False,
                endpoint=self.base_url,
                warnings=["ComfyUI 服务未响应"],
            )

        warnings: list[str] = []
        version = None
        local_models: list[str] = []
        local_node = False
        remote_nodes: list[str] = []
        ad_node = False

        try:
            system = self._get_json("system_stats")
            version = system.get("system", {}).get("comfyui_version")
        except (URLError, OSError, TimeoutError, ValueError) as exc:
            warnings.append(f"读取版本失败：{exc}")

        try:
            object_info = self._get_json("object_info")
            nodes = set(object_info.keys())
            local_node = REMOVAL_LOADER_NODE in nodes and REMOVE_NODE in nodes
            remote_nodes = sorted(nodes & REMOTE_REMOVAL_NODES)
            ad_node = ANIMATEDIFF_LOADER_NODE in nodes
            loader = object_info.get(REMOVAL_LOADER_NODE)
            if loader:
                combo = loader.get("input", {}).get("required", {}).get("bg_removal_name")
                if isinstance(combo, list) and len(combo) >= 2:
                    options = combo[1].get("options", [])
                    local_models = [str(item) for item in options if item]
        except (URLError, OSError, TimeoutError, ValueError) as exc:
            warnings.append(f"读取节点清单失败：{exc}")

        if local_node and not local_models:
            warnings.append("本地背景移除节点存在，但 models/background_removal 目录暂无模型")

        return ComfyUICapability(
            reachable=True,
            version=version,
            local_removal_models=local_models,
            local_removal_node=local_node,
            remote_removal_nodes=remote_nodes,
            animatediff_node=ad_node,
            endpoint=self.base_url,
            warnings=warnings,
        )

    @staticmethod
    def _ipa_default(ref: dict[str, Any]) -> tuple[float, str, float]:
        """按参考角色补全默认权重 / weight_type / end_at。

        实测口径（来自本机 ComfyUI 实验工程）：角色 0.60、服装 0.45、质感 0.30；
        角色/服装走 linear，质感走 style transfer；IPAdapter 收手步点 0.45，
        0.65 会在人物周围留一圈贴纸描边。
        """

        role = str(ref.get("role", "char")).lower()
        weight = {"char": 0.60, "outfit": 0.45, "style": 0.30}.get(role, 0.5)
        weight_type = "style transfer" if role == "style" else "linear"
        return weight, weight_type, 0.45

    def _attach_ipadapter(
        self,
        workflow: dict[str, Any],
        model_source: list[Any],
        refs: list[dict[str, Any]],
        uploaded: list[dict[str, str]],
        ipadapter_model: str | None,
        clip_vision: str | None,
    ) -> list[Any]:
        """串联 IPAdapter 视觉参考链，返回最终进采样器的 model 引用。

        refs 与 uploaded 按顺序配对；缺上传记录的路跳过。模型名/CLIP Vision 名
        缺省时回落本机常见 SDXL 口径；实际节点与权重由服务端校验，缺失会报错。
        """

        pairs = [
            (ref, uploaded[i])
            for i, ref in enumerate(refs)
            if i < len(uploaded) and isinstance(ref, dict)
        ]
        if not pairs:
            return model_source

        workflow["17"] = {
            "class_type": "IPAdapterModelLoader",
            "inputs": {
                "ipadapter_file": ipadapter_model or "ip-adapter_sdxl_vit-h.safetensors",
            },
        }
        workflow["18"] = {
            "class_type": "CLIPVisionLoader",
            "inputs": {"clip_name": clip_vision or "clip_vision_h.safetensors"},
        }

        current_model = model_source
        for i, (ref, img) in enumerate(pairs):
            load_id = str(19 + i * 2)
            adv_id = str(20 + i * 2)
            def_weight, def_type, def_end = self._ipa_default(ref)
            workflow[load_id] = {
                "class_type": "LoadImage",
                "inputs": {
                    "image": img.get("filename", ""),
                    "subfolder": img.get("subfolder", ""),
                    "type": img.get("type", "input"),
                },
            }
            workflow[adv_id] = {
                "class_type": "IPAdapterAdvanced",
                "inputs": {
                    "model": current_model,
                    "ipadapter": ["17", 0],
                    "image": [load_id, 0],
                    "clip_vision": ["18", 0],
                    "weight": float(ref.get("weight", def_weight)),
                    "weight_type": ref.get("weight_type", def_type),
                    "combine_embeds": "concat",
                    "start_at": 0.0,
                    "end_at": float(ref.get("end_at", def_end)),
                    "embeds_scaling": "V only",
                },
            }
            current_model = [adv_id, 0]
        return current_model

    def validate_workflow(self, workflow: dict[str, Any]) -> list[str]:
        """检查提交给 ComfyUI 的 API 工作流是否包含必要节点。"""

        errors: list[str] = []
        if not isinstance(workflow, dict):
            return ["工作流必须是节点字典"]

        node_classes = {node.get("class_type") for node in workflow.values() if isinstance(node, dict)}
        if REMOVE_NODE not in node_classes:
            errors.append(f"缺少 `{REMOVE_NODE}` 节点")
        if REMOVAL_LOADER_NODE not in node_classes and not (node_classes & REMOTE_REMOVAL_NODES):
            errors.append("缺少本地模型加载节点或远程背景移除节点")
        return errors

    def upload_image(self, image_path: str | Path) -> dict[str, Any]:
        """上传图片到 ComfyUI input 目录，返回服务端文件名。"""

        source = Path(image_path)
        if not source.exists():
            raise FileNotFoundError(f"输入图片不存在：{source}")

        boundary = f"----galgame-toolkit-{uuid.uuid4().hex}"
        filename = source.name
        mime = mimetypes.guess_type(source.name)[0] or "image/png"
        image_bytes = source.read_bytes()

        body = b"".join(
            [
                f"--{boundary}\r\n".encode(),
                f'Content-Disposition: form-data; name="image"; filename="{filename}"\r\n'.encode(),
                f"Content-Type: {mime}\r\n\r\n".encode(),
                image_bytes,
                b"\r\n",
                f"--{boundary}--\r\n".encode(),
            ]
        )

        url = urljoin(self.base_url + "/", "upload/image")
        request = Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urlopen(request, timeout=self.timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return {"filename": payload.get("name"), "subfolder": payload.get("subfolder", ""), "type": payload.get("type", "input")}

    def build_removal_workflow(self, uploaded: dict[str, str], model_name: str) -> dict[str, Any]:
        """构造本地 BiRefNet/背景移除 API 工作流。

        `RemoveBackground` 输出 MASK，这里接 `MaskToImage` 保存白色前景蒙版；
        透明前景合成由本地 Pillow/rembg 后端或后续 Inpaint 流程负责。
        """

        return {
            "1": {
                "class_type": REMOVAL_LOADER_NODE,
                "inputs": {"bg_removal_name": model_name},
            },
            "2": {
                "class_type": "LoadImage",
                "inputs": {"image": uploaded["filename"], "subfolder": uploaded.get("subfolder", ""), "type": uploaded.get("type", "input")},
            },
            "3": {
                "class_type": REMOVE_NODE,
                "inputs": {"bg_removal_model": ["1", 0], "image": ["2", 0]},
            },
            "5": {
                "class_type": "MaskToImage",
                "inputs": {"mask": ["3", 0]},
            },
            "4": {
                "class_type": "SaveImage",
                "inputs": {"images": ["5", 0], "filename_prefix": "galgame_mask"},
            },
        }

    def queue_prompt(self, workflow: dict[str, Any]) -> dict[str, Any]:
        """提交 API 工作流到 ComfyUI 队列。"""

        return self._post_json("prompt", {"prompt": workflow})

    def fetch_history(self, prompt_id: str) -> dict[str, Any]:
        """读取指定 prompt 的历史结果。"""

        return self._get_json(f"history/{prompt_id}")

    def build_txt2img_workflow(self, request: dict[str, Any]) -> dict[str, Any]:
        """构造标准文生图 API 工作流，按请求字段可选接入 LoRA / IPAdapter / ControlNet / Hires / Upscale。

        基础节点（sdxl）：CheckpointLoaderSimple → CLIPTextEncode(正/负) → EmptyLatentImage
        → KSampler → VAEDecode → SaveImage。
        可选节点：
        - LoraLoader 插在 checkpoint 与文本编码之间；
        - IPAdapter 串联在 model 进采样器前，注入角色/服装/质感视觉特征；
        - ControlNetApplyAdvanced 接正/负条件与控制参考图；
        - Hires：一段全噪采样 → LatentUpscaleBy → 二段低 denoise 细化；
        - ImageUpscaleWithModel 接解码结果。
        model_family=flux 时改走分离式 UNet + 双 CLIP + CLIPTextEncodeFlux 链路
        （见 `_build_flux_txt2img`）；`diffusers` 走目录整包 `DiffusersLoader` 链路
        （见 `_build_diffusers_txt2img`）。
        checkpoint/LoRA/ControlNet/放大模型未指定时，对应节点留空或不接入，
        工作流结构仍可被 `validate_txt2img_workflow` 校验。
        """

        family = str(request.get("model_family") or "sdxl").strip().lower()
        if family == "flux":
            return self._build_flux_txt2img(request)
        if family == "diffusers":
            return self._build_diffusers_txt2img(request)

        checkpoint = request.get("checkpoint") or ""
        lora_name = request.get("lora") or ""
        use_lora = bool(lora_name)
        use_controlnet = bool(request.get("controlnet_name") and request.get("controlnet_image_uploaded"))
        use_upscale = bool(request.get("upscale_model"))
        vae_name = request.get("vae_name") or ""
        use_hires = bool(request.get("hires_enabled"))
        ad_model = request.get("animatediff_model") or ""
        use_ad = bool(ad_model)
        frame_count = max(1, int(request.get("frame_count", 1) or 1))

        clip_source = "8" if use_lora else "1"

        workflow: dict[str, Any] = {
            "1": {
                "class_type": "CheckpointLoaderSimple",
                "inputs": {"ckpt_name": checkpoint},
            },
            "2": {
                "class_type": "CLIPTextEncode",
                "inputs": {"clip": [clip_source, 1], "text": request.get("prompt", "")},
            },
            "3": {
                "class_type": "CLIPTextEncode",
                "inputs": {"clip": [clip_source, 1], "text": request.get("negative_prompt", "")},
            },
            "4": {
                "class_type": "EmptyLatentImage",
                "inputs": {
                    "width": int(request.get("width", 1024)),
                    "height": int(request.get("height", 1536)),
                    "batch_size": frame_count if use_ad else 1,
                },
            },
        }

        if vae_name:
            workflow["16"] = {
                "class_type": "VAELoader",
                "inputs": {"vae_name": vae_name},
            }
        vae_ref: list[Any] = ["16", 0] if vae_name else ["1", 2]

        if use_lora:
            workflow["8"] = {
                "class_type": "LoraLoader",
                "inputs": {
                    "model": ["1", 0],
                    "clip": ["1", 1],
                    "lora_name": lora_name,
                    "strength_model": float(request.get("lora_strength_model", 1.0)),
                    "strength_clip": float(request.get("lora_strength_clip", 1.0)),
                },
            }

        model_ref: list[Any] = ["8", 0] if use_lora else ["1", 0]

        refs = request.get("ipadapter_refs") or []
        uploaded = request.get("ipadapter_uploaded") or []
        if refs:
            model_ref = self._attach_ipadapter(
                workflow,
                model_ref,
                refs,
                uploaded,
                request.get("ipadapter_model"),
                request.get("clip_vision"),
            )

        if use_ad:
            workflow["40"] = {
                "class_type": "ADE_AnimateDiffLoaderGen1",
                "inputs": {
                    "model": model_ref,
                    "model_name": ad_model,
                    "beta_schedule": "autoselect",
                },
            }
            model_ref = ["40", 0]

        positive_source = "2"
        negative_source = "3"
        if use_controlnet:
            controlnet_image = request.get("controlnet_image_uploaded") or {}
            workflow["9"] = {
                "class_type": "LoadControlNetModel",
                "inputs": {"controlnet_name": request.get("controlnet_name")},
            }
            workflow["11"] = {
                "class_type": "LoadImage",
                "inputs": {
                    "image": controlnet_image.get("filename", ""),
                    "subfolder": controlnet_image.get("subfolder", ""),
                    "type": controlnet_image.get("type", "input"),
                },
            }
            workflow["10"] = {
                "class_type": "ControlNetApplyAdvanced",
                "inputs": {
                    "positive": ["2", 0],
                    "negative": ["3", 0],
                    "control_net": ["9", 0],
                    "image": ["11", 0],
                    "strength": float(request.get("controlnet_strength", 1.0)),
                    "start_percent": 0.0,
                    "end_percent": 1.0,
                    "control_mode": request.get("controlnet_mode", "balanced"),
                },
            }
            positive_source = "10"
            negative_source = "10"

        workflow["6"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": model_ref,
                "positive": [positive_source, 0],
                "negative": [negative_source, 1],
                "latent_image": ["4", 0],
                "seed": int(request.get("seed", 0) or 0),
                "steps": int(request.get("steps", 25)),
                "cfg": float(request.get("cfg", 7.0)),
                "sampler_name": request.get("sampler", "euler"),
                "scheduler": request.get("scheduler", "normal"),
                "denoise": 1.0,
            },
        }

        latent_out = "6"
        if use_hires:
            workflow["30"] = {
                "class_type": "LatentUpscaleBy",
                "inputs": {
                    "samples": ["6", 0],
                    "scale_by": float(request.get("hires_scale_by", 1.5)),
                    "upscale_method": request.get("hires_method", "nearest-exact"),
                },
            }
            workflow["31"] = {
                "class_type": "KSampler",
                "inputs": {
                    "model": model_ref,
                    "positive": [positive_source, 0],
                    "negative": [negative_source, 1],
                    "latent_image": ["30", 0],
                    "seed": int(request.get("seed", 0) or 0),
                    "steps": int(request.get("hires_steps", 20)),
                    "cfg": float(request.get("cfg", 7.0)),
                    "sampler_name": request.get("sampler", "euler"),
                    "scheduler": request.get("scheduler", "normal"),
                    "denoise": float(request.get("hires_denoise", 0.5)),
                },
            }
            latent_out = "31"

        workflow["7"] = {
            "class_type": "VAEDecode",
            "inputs": {"samples": [latent_out, 0], "vae": vae_ref},
        }

        image_output = "7"
        if use_upscale:
            workflow["12"] = {
                "class_type": "UpscaleModelLoader",
                "inputs": {"model_name": request.get("upscale_model")},
            }
            workflow["13"] = {
                "class_type": "ImageUpscaleWithModel",
                "inputs": {
                    "upscale_model": ["12", 0],
                    "image": ["7", 0],
                    "upscale_by": float(request.get("upscale_scale", 2.0)),
                },
            }
            image_output = "13"

        workflow["15"] = {
            "class_type": "SaveImage",
            "inputs": {"images": [image_output, 0], "filename_prefix": request.get("prefix", "galgame")},
        }
        return workflow

    def _build_flux_loaders(
        self, request: dict[str, Any], workflow: dict[str, Any]
    ) -> tuple[list[Any], list[Any]]:
        """挂 FLUX UNet + 双 CLIP（可选 LoRA），返回 (model_ref, clip_ref)。"""

        unet = request.get("unet_name") or ""
        clip1 = request.get("clip_name1") or ""
        clip2 = request.get("clip_name2") or ""
        gguf = bool(request.get("flux_gguf"))
        lora_name = request.get("lora") or ""

        unet_node = "UnetLoaderGGUF" if gguf else "UNETLoader"
        unet_inputs: dict[str, Any] = {"unet_name": unet}
        if not gguf:
            unet_inputs["weight_dtype"] = "default"
        clip_node = "DualCLIPLoaderGGUF" if gguf else "DualCLIPLoader"

        workflow["50"] = {"class_type": unet_node, "inputs": unet_inputs}
        workflow["51"] = {
            "class_type": clip_node,
            "inputs": {"clip_name1": clip1, "clip_name2": clip2, "type": "flux"},
        }
        model_ref: list[Any] = ["50", 0]
        clip_ref: list[Any] = ["51", 0]

        if lora_name:
            workflow["41"] = {
                "class_type": "LoraLoader",
                "inputs": {
                    "model": model_ref,
                    "clip": clip_ref,
                    "lora_name": lora_name,
                    "strength_model": float(request.get("lora_strength_model", 1.0)),
                    "strength_clip": float(request.get("lora_strength_clip", 1.0)),
                },
            }
            model_ref = ["41", 0]
            clip_ref = ["41", 1]
        return model_ref, clip_ref

    def _build_flux_txt2img(self, request: dict[str, Any]) -> dict[str, Any]:
        """构造 FLUX dev 文生图 API 工作流（分离式 UNet + 双 CLIP + Flux 编码）。

        节点口径对照本机 ComfyUI 核心与 ComfyUI-GGUF 源码：
        - UNet：原生 `UNETLoader`，GGUF 量化走 `UnetLoaderGGUF`；
        - 双 CLIP：原生 `DualCLIPLoader`（type=flux），GGUF 走 `DualCLIPLoaderGGUF`；
        - 正向：`CLIPTextEncodeFlux`（clip_l 与 t5xxl 同句提示词 + guidance）；
        - 负向：FLUX dev 无负向条件，接空 `CLIPTextEncode` 占位；
        - 空潜空间：`EmptyFlux2LatentImage`；采样 CFG 固定 1.0。
        可选接入 LoRA 与 Hires 二段细化；IPAdapter / ControlNet 暂不挂 FLUX 段，
        解码后放大模型可选接入。
        """

        vae_name = request.get("vae_name") or ""
        guidance = float(request.get("flux_guidance", 3.5))
        prompt = request.get("prompt", "")
        seed = int(request.get("seed", 0) or 0)
        use_hires = bool(request.get("hires_enabled"))

        workflow: dict[str, Any] = {}
        model_ref, clip_ref = self._build_flux_loaders(request, workflow)

        workflow["52"] = {
            "class_type": "CLIPTextEncodeFlux",
            "inputs": {
                "clip": clip_ref,
                "clip_l": prompt,
                "t5xxl": prompt,
                "guidance": guidance,
            },
        }
        workflow["53"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": clip_ref, "text": ""}}
        workflow["54"] = {
            "class_type": "EmptyFlux2LatentImage",
            "inputs": {
                "width": int(request.get("width", 1024)),
                "height": int(request.get("height", 1024)),
                "batch_size": 1,
            },
        }
        workflow["16"] = {"class_type": "VAELoader", "inputs": {"vae_name": vae_name}}

        workflow["6"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": model_ref,
                "positive": ["52", 0],
                "negative": ["53", 0],
                "latent_image": ["54", 0],
                "seed": seed,
                "steps": int(request.get("steps", 25)),
                "cfg": 1.0,
                "sampler_name": request.get("sampler", "euler"),
                "scheduler": request.get("scheduler", "normal"),
                "denoise": 1.0,
            },
        }

        latent_out = "6"
        if use_hires:
            workflow["30"] = {
                "class_type": "LatentUpscaleBy",
                "inputs": {
                    "samples": ["6", 0],
                    "scale_by": float(request.get("hires_scale_by", 1.5)),
                    "upscale_method": request.get("hires_method", "nearest-exact"),
                },
            }
            workflow["31"] = {
                "class_type": "KSampler",
                "inputs": {
                    "model": model_ref,
                    "positive": ["52", 0],
                    "negative": ["53", 0],
                    "latent_image": ["30", 0],
                    "seed": seed,
                    "steps": int(request.get("hires_steps", 20)),
                    "cfg": 1.0,
                    "sampler_name": request.get("sampler", "euler"),
                    "scheduler": request.get("scheduler", "normal"),
                    "denoise": float(request.get("hires_denoise", 0.5)),
                },
            }
            latent_out = "31"

        workflow["7"] = {"class_type": "VAEDecode", "inputs": {"samples": [latent_out, 0], "vae": ["16", 0]}}

        image_output = "7"
        upscale_model = request.get("upscale_model")
        if upscale_model:
            workflow["12"] = {"class_type": "UpscaleModelLoader", "inputs": {"model_name": upscale_model}}
            workflow["13"] = {
                "class_type": "ImageUpscaleWithModel",
                "inputs": {
                    "upscale_model": ["12", 0],
                    "image": ["7", 0],
                    "upscale_by": float(request.get("upscale_scale", 2.0)),
                },
            }
            image_output = "13"

        workflow["15"] = {
            "class_type": "SaveImage",
            "inputs": {"images": [image_output, 0], "filename_prefix": request.get("prefix", "galgame_flux")},
        }
        return workflow

    def _build_flux_img2img(
        self, request: dict[str, Any], uploaded: dict[str, str]
    ) -> dict[str, Any]:
        """构造 FLUX 图生图：参考图 VAEEncode 后进入 FLUX 采样链。"""

        vae_name = request.get("vae_name") or ""
        prompt = request.get("prompt", "")
        seed = int(request.get("seed", 0) or 0)
        denoise = max(0.0, min(1.0, float(request.get("image_strength", 0.7))))

        workflow: dict[str, Any] = {}
        model_ref, clip_ref = self._build_flux_loaders(request, workflow)

        workflow["52"] = {
            "class_type": "CLIPTextEncodeFlux",
            "inputs": {"clip": clip_ref, "clip_l": prompt, "t5xxl": prompt, "guidance": float(request.get("flux_guidance", 3.5))},
        }
        workflow["53"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": clip_ref, "text": ""}}
        workflow["16"] = {"class_type": "VAELoader", "inputs": {"vae_name": vae_name}}
        workflow["4"] = {
            "class_type": "LoadImage",
            "inputs": {
                "image": uploaded["filename"],
                "subfolder": uploaded.get("subfolder", ""),
                "type": uploaded.get("type", "input"),
            },
        }
        workflow["5"] = {
            "class_type": "VAEEncode",
            "inputs": {"pixels": ["4", 0], "vae": ["16", 0]},
        }
        workflow["6"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": model_ref,
                "positive": ["52", 0],
                "negative": ["53", 0],
                "latent_image": ["5", 0],
                "seed": seed,
                "steps": int(request.get("steps", 25)),
                "cfg": 1.0,
                "sampler_name": request.get("sampler", "euler"),
                "scheduler": request.get("scheduler", "normal"),
                "denoise": denoise,
            },
        }
        workflow["7"] = {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["16", 0]}}
        workflow["15"] = {
            "class_type": "SaveImage",
            "inputs": {"images": ["7", 0], "filename_prefix": request.get("prefix", "galgame_flux_i2i")},
        }
        return workflow

    def _build_diffusers_txt2img(self, request: dict[str, Any]) -> dict[str, Any]:
        """构造 diffusers 目录整包文生图工作流。

        原生 `DiffusersLoader` 单节点同时输出 MODEL[0]/CLIP[1]/VAE[2]（节点已标记
        DEPRECATED，保留以兼容本机 NOVA 3DCG 整包）；其后接标准 CLIPTextEncode ±、
        EmptyLatentImage、KSampler、VAEDecode。
        """

        diffusers_path = request.get("diffusers_path") or ""
        prompt = request.get("prompt", "")
        seed = int(request.get("seed", 0) or 0)

        workflow: dict[str, Any] = {
            "50": {"class_type": "DiffusersLoader", "inputs": {"model_path": diffusers_path}},
            "52": {
                "class_type": "CLIPTextEncode",
                "inputs": {"clip": ["50", 1], "text": prompt},
            },
            "53": {
                "class_type": "CLIPTextEncode",
                "inputs": {"clip": ["50", 1], "text": request.get("negative_prompt", "")},
            },
            "54": {
                "class_type": "EmptyLatentImage",
                "inputs": {
                    "width": int(request.get("width", 1024)),
                    "height": int(request.get("height", 1536)),
                    "batch_size": 1,
                },
            },
            "6": {
                "class_type": "KSampler",
                "inputs": {
                    "model": ["50", 0],
                    "positive": ["52", 0],
                    "negative": ["53", 0],
                    "latent_image": ["54", 0],
                    "seed": seed,
                    "steps": int(request.get("steps", 25)),
                    "cfg": float(request.get("cfg", 7.0)),
                    "sampler_name": request.get("sampler", "euler"),
                    "scheduler": request.get("scheduler", "normal"),
                    "denoise": 1.0,
                },
            },
            "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["50", 2]}},
            "15": {
                "class_type": "SaveImage",
                "inputs": {"images": ["7", 0], "filename_prefix": request.get("prefix", "galgame_diffusers")},
            },
        }
        return workflow

    def validate_txt2img_workflow(self, workflow: dict[str, Any]) -> list[str]:
        """校验文生图工作流是否包含采样、加载与编码节点。"""

        errors: list[str] = []
        if not isinstance(workflow, dict):
            return ["工作流必须是节点字典"]
        node_classes = {node.get("class_type") for node in workflow.values() if isinstance(node, dict)}
        for required in {"KSampler", "VAEDecode", "SaveImage"}:
            if required not in node_classes:
                errors.append(f"缺少 `{required}` 节点")
        has_checkpoint = "CheckpointLoaderSimple" in node_classes
        has_unet = bool(node_classes & {"UNETLoader", "UnetLoaderGGUF", "DiffusersLoader"})
        if not (has_checkpoint or has_unet):
            errors.append("缺少模型加载节点（CheckpointLoaderSimple / UNetLoader / UnetLoaderGGUF / DiffusersLoader）")
        has_encoder = bool(node_classes & {"CLIPTextEncode", "CLIPTextEncodeFlux"})
        if not has_encoder:
            errors.append("缺少文本编码节点（CLIPTextEncode 或 CLIPTextEncodeFlux）")
        return errors

    def build_img2img_workflow(
        self,
        request: dict[str, Any],
        uploaded: dict[str, str],
        uploaded_mask: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """构造图生图 API 工作流，按请求字段可选接入 Inpaint 蒙版 / LoRA / IPAdapter / ControlNet / Hires / Upscale。

        参考图先经 `upload_image` 上传到 input 目录，这里只引用服务端文件名。
        提供 `mask_image` 时改用 `VAEEncodeForInpaint` 接蒙版做局部重绘；否则用
        `VAEEncode` 编码整张参考图。IPAdapter 串联在 model 进采样器前注入角色/服装/质感
        视觉特征；ControlNet 控制图、Hires 二段细化、放大模型同样按字段条件接入。
        """

        family = str(request.get("model_family") or "sdxl").strip().lower()
        if family == "flux":
            return self._build_flux_img2img(request, uploaded)

        checkpoint = request.get("checkpoint") or ""
        denoise = max(0.0, min(1.0, float(request.get("image_strength", 0.7))))
        lora_name = request.get("lora") or ""
        use_lora = bool(lora_name)
        use_controlnet = bool(request.get("controlnet_name") and request.get("controlnet_image_uploaded"))
        use_upscale = bool(request.get("upscale_model"))
        use_inpaint = bool(uploaded_mask)
        vae_name = request.get("vae_name") or ""
        use_hires = bool(request.get("hires_enabled"))
        ad_model = request.get("animatediff_model") or ""
        use_ad = bool(ad_model)

        clip_source = "8" if use_lora else "1"

        workflow: dict[str, Any] = {
            "1": {
                "class_type": "CheckpointLoaderSimple",
                "inputs": {"ckpt_name": checkpoint},
            },
            "2": {
                "class_type": "CLIPTextEncode",
                "inputs": {"clip": [clip_source, 1], "text": request.get("prompt", "")},
            },
            "3": {
                "class_type": "CLIPTextEncode",
                "inputs": {"clip": [clip_source, 1], "text": request.get("negative_prompt", "")},
            },
            "4": {
                "class_type": "LoadImage",
                "inputs": {
                    "image": uploaded["filename"],
                    "subfolder": uploaded.get("subfolder", ""),
                    "type": uploaded.get("type", "input"),
                },
            },
        }

        if vae_name:
            workflow["16"] = {
                "class_type": "VAELoader",
                "inputs": {"vae_name": vae_name},
            }
        vae_ref: list[Any] = ["16", 0] if vae_name else ["1", 2]

        if use_lora:
            workflow["8"] = {
                "class_type": "LoraLoader",
                "inputs": {
                    "model": ["1", 0],
                    "clip": ["1", 1],
                    "lora_name": lora_name,
                    "strength_model": float(request.get("lora_strength_model", 1.0)),
                    "strength_clip": float(request.get("lora_strength_clip", 1.0)),
                },
            }

        model_ref: list[Any] = ["8", 0] if use_lora else ["1", 0]

        refs = request.get("ipadapter_refs") or []
        uploaded_ipa = request.get("ipadapter_uploaded") or []
        if refs:
            model_ref = self._attach_ipadapter(
                workflow,
                model_ref,
                refs,
                uploaded_ipa,
                request.get("ipadapter_model"),
                request.get("clip_vision"),
            )

        if use_ad:
            workflow["40"] = {
                "class_type": "ADE_AnimateDiffLoaderGen1",
                "inputs": {
                    "model": model_ref,
                    "model_name": ad_model,
                    "beta_schedule": "autoselect",
                },
            }
            model_ref = ["40", 0]

        if use_inpaint:
            workflow["14"] = {
                "class_type": "LoadImage",
                "inputs": {
                    "image": uploaded_mask["filename"],
                    "subfolder": uploaded_mask.get("subfolder", ""),
                    "type": uploaded_mask.get("type", "input"),
                },
            }
            workflow["5"] = {
                "class_type": "VAEEncodeForInpaint",
                "inputs": {
                    "pixels": ["4", 0],
                    "mask": ["14", 1],
                    "vae": vae_ref,
                    "grow_mask_by": int(request.get("inpaint_grow_mask", 4)),
                },
            }
        else:
            workflow["5"] = {
                "class_type": "VAEEncode",
                "inputs": {"pixels": ["4", 0], "vae": vae_ref},
            }

        positive_source = "2"
        negative_source = "3"
        if use_controlnet:
            controlnet_image = request.get("controlnet_image_uploaded") or {}
            workflow["9"] = {
                "class_type": "LoadControlNetModel",
                "inputs": {"controlnet_name": request.get("controlnet_name")},
            }
            workflow["11"] = {
                "class_type": "LoadImage",
                "inputs": {
                    "image": controlnet_image.get("filename", ""),
                    "subfolder": controlnet_image.get("subfolder", ""),
                    "type": controlnet_image.get("type", "input"),
                },
            }
            workflow["10"] = {
                "class_type": "ControlNetApplyAdvanced",
                "inputs": {
                    "positive": ["2", 0],
                    "negative": ["3", 0],
                    "control_net": ["9", 0],
                    "image": ["11", 0],
                    "strength": float(request.get("controlnet_strength", 1.0)),
                    "start_percent": 0.0,
                    "end_percent": 1.0,
                    "control_mode": request.get("controlnet_mode", "balanced"),
                },
            }
            positive_source = "10"
            negative_source = "10"

        workflow["6"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": model_ref,
                "positive": [positive_source, 0],
                "negative": [negative_source, 1],
                "latent_image": ["5", 0],
                "seed": int(request.get("seed", 0) or 0),
                "steps": int(request.get("steps", 25)),
                "cfg": float(request.get("cfg", 7.0)),
                "sampler_name": request.get("sampler", "euler"),
                "scheduler": request.get("scheduler", "normal"),
                "denoise": denoise,
            },
        }

        latent_out = "6"
        if use_hires:
            workflow["30"] = {
                "class_type": "LatentUpscaleBy",
                "inputs": {
                    "samples": ["6", 0],
                    "scale_by": float(request.get("hires_scale_by", 1.5)),
                    "upscale_method": request.get("hires_method", "nearest-exact"),
                },
            }
            workflow["31"] = {
                "class_type": "KSampler",
                "inputs": {
                    "model": model_ref,
                    "positive": [positive_source, 0],
                    "negative": [negative_source, 1],
                    "latent_image": ["30", 0],
                    "seed": int(request.get("seed", 0) or 0),
                    "steps": int(request.get("hires_steps", 20)),
                    "cfg": float(request.get("cfg", 7.0)),
                    "sampler_name": request.get("sampler", "euler"),
                    "scheduler": request.get("scheduler", "normal"),
                    "denoise": float(request.get("hires_denoise", 0.5)),
                },
            }
            latent_out = "31"

        workflow["7"] = {
            "class_type": "VAEDecode",
            "inputs": {"samples": [latent_out, 0], "vae": vae_ref},
        }

        image_output = "7"
        if use_upscale:
            workflow["12"] = {
                "class_type": "UpscaleModelLoader",
                "inputs": {"model_name": request.get("upscale_model")},
            }
            workflow["13"] = {
                "class_type": "ImageUpscaleWithModel",
                "inputs": {
                    "upscale_model": ["12", 0],
                    "image": ["7", 0],
                    "upscale_by": float(request.get("upscale_scale", 2.0)),
                },
            }
            image_output = "13"

        workflow["15"] = {
            "class_type": "SaveImage",
            "inputs": {"images": [image_output, 0], "filename_prefix": request.get("prefix", "galgame_i2i")},
        }
        return workflow

    def validate_img2img_workflow(self, workflow: dict[str, Any]) -> list[str]:
        """校验图生图工作流是否包含参考图加载、编码与采样节点。

        编码节点允许 `VAEEncode`（整图编码）或 `VAEEncodeForInpaint`（局部重绘蒙版）。
        """

        errors: list[str] = []
        if not isinstance(workflow, dict):
            return ["工作流必须是节点字典"]
        node_classes = {node.get("class_type") for node in workflow.values() if isinstance(node, dict)}
        for required in {"LoadImage", "KSampler", "VAEDecode", "SaveImage"}:
            if required not in node_classes:
                errors.append(f"缺少 `{required}` 节点")
        if not ({"VAEEncode", "VAEEncodeForInpaint"} & node_classes):
            errors.append("缺少 `VAEEncode` 或 `VAEEncodeForInpaint` 编码节点")
        return errors

    def download_output(self, history_entry: dict[str, Any], output_dir: str | Path) -> dict[str, Path]:
        """从历史记录下载输出图片到本地目录。"""

        outputs = history_entry.get("outputs", {})
        target_dir = Path(output_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        saved: dict[str, Path] = {}

        for node_id, output in outputs.items():
            for image in output.get("images", []):
                filename = image["filename"]
                subfolder = image.get("subfolder", "")
                image_type = image.get("type", "output")
                query = urlencode({"filename": filename, "subfolder": subfolder, "type": image_type})
                url = urljoin(self.base_url + "/", f"view?{query}")
                with urlopen(url, timeout=self.timeout) as response:
                    data = response.read()
                local_path = target_dir / filename
                local_path.write_bytes(data)
                saved[f"node_{node_id}"] = local_path
        return saved
