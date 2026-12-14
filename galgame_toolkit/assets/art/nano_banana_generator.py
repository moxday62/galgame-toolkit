"""Nano Banana（Gemini 图像生成）在线绘图后端。

本后端对应在线文生图途径：由多模态图像模型（Nano Banana / Gemini 2.5 Flash Image）
按提示词出图，与本机 ComfyUI 后端、本地抠图链路分开。

接入口径（供编排模型遵循）：
- 需要立绘、表情/服装差分、背景、CG、皮套部件图时，应调用绘图后端产出真实 PNG 并落盘，
  不要用文字描述、纯色块或占位 SVG 代替素材；
- 后端选择顺序：本机 ComfyUI → Nano Banana 在线 → 空后端；任一不可用时返回 `success=False`
  与明确警告，不伪装成已出图；
- 凭证只从环境变量或构造参数读取，**不写进代码、清单、日志或产物元数据**；
- 素材是否允许外传、角色形象与版权授权，由调用方人工复查，工具库不随包携带模型权重。

注意：在线端点报文格式以官方文档为准；当前未在内网实测真实采样，HTTP 请求/解析链路
保留为可替换实现，缺凭证或不可达时走诚实降级。
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .generator import GenerateRequest, GenerateResult, ImageGeneratorBackend

#: 默认端点；可被构造参数 ``endpoint`` 或环境变量 ``NANO_BANANA_ENDPOINT`` 覆盖。
DEFAULT_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta"

#: 凭证环境变量优先级：NANO_BANANA_API_KEY → GEMINI_API_KEY。
_CREDENTIAL_ENV = ("NANO_BANANA_API_KEY", "GEMINI_API_KEY")

#: 图像模型标识；不同接入方可能使用别名，保留为可配置项。
DEFAULT_MODEL = "gemini-2.5-flash-image"


@dataclass(frozen=True)
class NanoBananaProfile:
    """Nano Banana 在线绘图后端的接入画像。"""

    adapter_key: str = "nano_banana"
    display_name: str = "Nano Banana 在线图像生成（Gemini Flash Image）"
    capability: str = "按提示词生成立绘、差分、背景、CG 等位图；可携带参考图做多模态图生图/角色一致性（字段以官方接口为准）"
    source_type: str = "remote_api"
    runtime_requirement: str = "可访问在线图像生成端点；API 凭证由调用方通过环境变量提供"
    plugin_or_model: str = "无需本地插件或权重；调用在线 Gemini 图像模型，模型标识见 model 配置"
    install_dir: str = "无本地模型目录；凭证不写入工程文件"
    download_url: str | None = "https://ai.google.dev/gemini-api/docs"
    generator_backend: str = "nano_banana"
    unattended: bool = True
    maturity: str = "placeholder"
    notes: str = (
        "编排模型需要位图素材时优先调用本后端落盘 PNG；提示词需写清角色外貌、服装、表情、"
        "视角、画风与画幅；差分图层要与脸底保持一致。未配置凭证时后端直接返回失败，不生成占位图。"
    )
    risks: list[str] = field(
        default_factory=lambda: [
            "素材外传前必须核对授权、隐私与服务条款",
            "在线服务稳定性、限流和计费不由本工具库控制",
            "生成角色形象、服装细节与授权需要人工复查",
            "当前未在内网实测真实采样；端点报文以官方文档为准",
        ]
    )
    license_note: str = "下载前核对模型、插件和素材许可；工具库不随包携带第三方权重。"
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapter_key": self.adapter_key,
            "display_name": self.display_name,
            "capability": self.capability,
            "source_type": self.source_type,
            "runtime_requirement": self.runtime_requirement,
            "plugin_or_model": self.plugin_or_model,
            "install_dir": self.install_dir,
            "download_url": self.download_url,
            "generator_backend": self.generator_backend,
            "unattended": self.unattended,
            "maturity": self.maturity,
            "notes": self.notes,
            "risks": list(self.risks),
            "license_note": self.license_note,
            "meta": dict(self.meta),
        }


NANO_BANANA_PROFILE = NanoBananaProfile()


def get_nano_banana_profile() -> NanoBananaProfile:
    """返回 Nano Banana 后端接入画像。"""

    return NANO_BANANA_PROFILE


class NanoBananaGeneratorBackend(ImageGeneratorBackend):
    """Nano Banana 在线文生图后端。

    缺少凭证、端点不可达或返回图片为空时，返回明确的失败结果与警告，
    不伪装成已出图；真实采样结果由在线模型决定。
    """

    key = "nano_banana"

    def __init__(
        self,
        endpoint: str | None = None,
        api_key: str | None = None,
        model: str = DEFAULT_MODEL,
        timeout: float = 30.0,
    ) -> None:
        self.endpoint = (
            endpoint or os.environ.get("NANO_BANANA_ENDPOINT") or DEFAULT_ENDPOINT
        ).rstrip("/")
        self.model = model
        self.timeout = timeout
        # 凭证优先显式参数，其次环境变量；不在 meta/警告中回显。
        self._api_key = api_key or next(
            (os.environ.get(name) for name in _CREDENTIAL_ENV if os.environ.get(name)),
            None,
        )

    # ---------- 探测与请求 ----------

    def _has_credentials(self) -> bool:
        return bool(self._api_key)

    def ping(self) -> bool:
        """是否具备调用条件：以凭证是否配置为准，不主动探活在线服务。"""

        return self._has_credentials()

    def generate(self, request: GenerateRequest, output_dir: str | Path) -> GenerateResult:
        errors = request.validate()
        if errors:
            return self._validation_failure(request, errors)
        reference_files = [str(Path(p)) for p in request.reference_images if Path(p).exists()]
        missing = [str(Path(p)) for p in request.reference_images if not Path(p).exists()]

        if not self._has_credentials():
            return GenerateResult(
                output_path=None,
                backend_key=self.key,
                success=False,
                prompt=request.prompt,
                warnings=[
                    "未配置 Nano Banana/Gemini 凭证（环境变量 NANO_BANANA_API_KEY 或 GEMINI_API_KEY），未产出图片"
                ],
                meta={"reachable": False, "pixel_generated": False, "reason": "missing_credentials"},
            )

        try:
            image_bytes, prompt_id = self._request_image_bytes(request, reference_files)
        except Exception as exc:  # 网络/解析失败时不伪装成功
            return GenerateResult(
                output_path=None,
                backend_key=self.key,
                success=False,
                prompt=request.prompt,
                warnings=[f"Nano Banana 文生图请求失败：{exc}"],
                meta={"reachable": True, "pixel_generated": False, "reason": "request_failed"},
            )

        if not image_bytes:
            return GenerateResult(
                output_path=None,
                backend_key=self.key,
                success=False,
                prompt=request.prompt,
                warnings=["Nano Banana 返回空图片，未产出 PNG"],
                meta={"reachable": True, "pixel_generated": False, "reason": "empty_result"},
            )

        target_dir = Path(output_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        seed_tag = request.seed if request.seed is not None else "auto"
        mode = "img2img" if reference_files else "txt2img"
        output_path = target_dir / f"nano_banana_{seed_tag}.png"
        output_path.write_bytes(image_bytes)

        warnings = ["图片由 Nano Banana 在线模型生成；角色形象、服装与授权需人工复查"]
        if missing:
            warnings.append(f"参考图本地路径不存在，已忽略：{', '.join(Path(p).name for p in missing)}")

        return GenerateResult(
            output_path=output_path,
            backend_key=self.key,
            success=True,
            prompt_id=prompt_id,
            prompt=request.prompt,
            warnings=warnings,
            meta={
                "reachable": True,
                "pixel_generated": True,
                "mode": mode,
                "model": self.model,
                "image_strength": request.image_strength,
                "reference_images": [Path(p).name for p in reference_files],
                "output_file": str(output_path),
            },
        )

    # ---------- 标准库 HTTP 实现 ----------

    def _build_payload(self, request: GenerateRequest, reference_files: list[str]) -> dict[str, Any]:
        """构造图像生成请求体；字段以官方文档为准，尺寸/种子/参考图透传进配置。"""

        parts: list[dict[str, Any]] = [{"text": request.prompt}]
        for ref in reference_files:
            image_path = Path(ref)
            mime = mimetypes.guess_type(image_path.name)[0] or "image/png"
            encoded = base64.b64encode(image_path.read_bytes()).decode("utf-8")
            parts.append({"inlineData": {"mimeType": mime, "data": encoded}})

        return {
            "model": self.model,
            "contents": [{"parts": parts}],
            "generationConfig": {
                "width": request.width,
                "height": request.height,
                "seed": request.seed,
                "negativePrompt": request.negative_prompt,
            },
        }

    def _request_image_bytes(self, request: GenerateRequest, reference_files: list[str]) -> tuple[bytes, str | None]:
        endpoint = f"{self.endpoint}/models/{self.model}:generateContent"
        body = json.dumps(self._build_payload(request, reference_files)).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }
        req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")

        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read()
        data = json.loads(raw.decode("utf-8"))

        prompt_id = data.get("promptId") or data.get("id")
        # 兼容返回中嵌套的 inlineData / inline_data 图片字节。
        for candidate in data.get("candidates", []) or []:
            parts = candidate.get("content", {}).get("parts", []) or []
            for part in parts:
                inline = part.get("inlineData") or part.get("inline_data") or {}
                if inline.get("data"):
                    return base64.b64decode(inline["data"]), prompt_id
        return b"", prompt_id
