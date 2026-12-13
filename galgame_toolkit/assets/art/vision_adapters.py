"""视觉模型 / 视觉插件适配目录。

这里的目标不是替模型内置分割能力，而是记录：
- 哪些运行时本身带视觉理解能力；
- 哪些需要下载对应视觉插件、节点包或模型权重；
- 接入本工具库时应走哪一个抠图后端；
- 下载来源、目录和许可核对要点。

剧情层只接收统一 `MattingResult`，不绑定具体模型厂商。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class VisionAdapterProfile:
    """单个视觉模型/插件的适配说明。"""

    adapter_key: str
    display_name: str
    capability: str
    source_type: str
    runtime_requirement: str
    plugin_or_model: str
    install_dir: str
    download_url: str | None
    matting_backend: str
    unattended: bool
    maturity: str
    notes: str
    risks: list[str] = field(default_factory=list)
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
            "matting_backend": self.matting_backend,
            "unattended": self.unattended,
            "maturity": self.maturity,
            "notes": self.notes,
            "risks": self.risks,
            "license_note": self.license_note,
            "meta": self.meta,
        }


VISION_ADAPTER_PROFILES: list[VisionAdapterProfile] = [
    VisionAdapterProfile(
        adapter_key="native_vision_runtime",
        display_name="自带视觉理解能力的模型/运行时",
        capability="由多模态模型直接判断主体、边缘和背景，返回前景或蒙版",
        source_type="native_vision",
        runtime_requirement="运行时提供视觉输入通道；本工具库只适配其请求/响应格式",
        plugin_or_model="无需额外分割插件；使用模型本体自带的视觉能力",
        install_dir="随运行时安装，不写入 ComfyUI 模型目录",
        download_url=None,
        matting_backend="large_model",
        unattended=True,
        maturity="interface-ready",
        notes="适配重点是图片编码、主体描述、蒙版/透明 PNG 返回格式和错误处理；不要把这类模型当本地小模型下载。",
        risks=[
            "不同视觉模型的输出格式差异大，需要按模型子类适配",
            "模型可能保留压在人物身上的水印或 Logo，需要人工复查",
        ],
    ),
    VisionAdapterProfile(
        adapter_key="comfyui_vision_plugin",
        display_name="ComfyUI 视觉分割插件/节点包",
        capability="在 ComfyUI 工作流内调用视觉分割模型或节点完成背景移除",
        source_type="local_plugin",
        runtime_requirement="本机 ComfyUI 在线，节点包安装到对应 custom_nodes 目录",
        plugin_or_model="按插件说明安装节点包；分割权重放入 models/background_removal 或插件指定目录",
        install_dir="<ComfyUI 安装目录>/custom_nodes",
        download_url="https://docs.comfy.org/",
        matting_backend="comfyui",
        unattended=True,
        maturity="interface-ready",
        notes="先探测节点和本地模型，再提交 API 工作流；模型未下载时后端应返回缺失模型警告，而不是假装完成抠图。",
        risks=[
            "节点包版本和 ComfyUI 版本可能不兼容",
            "分割模型权重、插件授权和素材许可需要分别核对",
            "当前尚未实现工作流提交、上传图片和输出落盘闭环",
        ],
    ),
    VisionAdapterProfile(
        adapter_key="local_onnx_segment",
        display_name="本地 ONNX 分割小模型（rembg）",
        capability="本地 ONNX 模型输出主体蒙版，不依赖远程视觉大模型",
        source_type="local_model",
        runtime_requirement="安装 rembg 与 onnxruntime；模型缓存在用户 rembg 目录",
        plugin_or_model="u2net、isnet-anime 等 ONNX 模型；按需下载，不用可删",
        install_dir="~/.rembg/models",
        download_url="https://github.com/danielgatis/rembg",
        matting_backend="rembg",
        unattended=True,
        maturity="tested",
        notes="适合低显存、离线批量处理；发丝、裙边、暗部残留需要深底/浅底复查。",
        risks=[
            "对复杂背景、人物暗部和压边水印的判断不稳定",
            "模型许可以对应仓库为准，不能随工具库打包分发",
        ],
    ),
    VisionAdapterProfile(
        adapter_key="remote_vision_api",
        display_name="远程视觉模型/分割 API",
        capability="调用远程多模态模型或在线分割服务，返回蒙版或透明背景图",
        source_type="remote_api",
        runtime_requirement="可访问远程 endpoint；凭证和服务条款由调用方管理",
        plugin_or_model="无需本地插件；按服务 API 上传图片并解析返回结果",
        install_dir="无本地插件目录",
        download_url=None,
        matting_backend="online_api",
        unattended=True,
        maturity="placeholder",
        notes="当前仅保留接口和状态探测；真实请求、图片上传、响应解析、重试和落盘需要后续接入。",
        risks=[
            "素材外传前必须核对授权和隐私要求",
            "服务稳定性、限流和计费不由本工具库控制",
        ],
    ),
    VisionAdapterProfile(
        adapter_key="manual_mask_review",
        display_name="人工蒙版与局部修补",
        capability="人工提供或修正蒙版，处理自动途径不可信的区域",
        source_type="attended",
        runtime_requirement="人工或外部图像工具产出蒙版 PNG；本工具库后续负责对齐和验收标记",
        plugin_or_model="不调用自动模型；必要时配合外部 Inpaint/擦除工具",
        install_dir="无固定插件目录",
        download_url=None,
        matting_backend="manual_mask",
        unattended=False,
        maturity="placeholder",
        notes="用于复杂背景、水印贴在头发/白裙/丝袜附近、发丝裙边和身体关键区域风险高的素材。",
        risks=["当前尚未读取人工蒙版文件，也未实现局部修补闭环"],
    ),
]


def list_vision_adapters() -> list[VisionAdapterProfile]:
    """返回视觉模型/插件适配表。"""

    return list(VISION_ADAPTER_PROFILES)


def get_vision_adapter(adapter_key: str) -> VisionAdapterProfile | None:
    """按 key 获取单个适配说明。"""

    for profile in VISION_ADAPTER_PROFILES:
        if profile.adapter_key == adapter_key:
            return profile
    return None


def vision_adapter_summary() -> dict[str, list[dict[str, Any]]]:
    """按来源类型汇总适配项。"""

    grouped: dict[str, list[dict[str, Any]]] = {}
    for profile in VISION_ADAPTER_PROFILES:
        grouped.setdefault(profile.source_type, []).append(profile.to_dict())
    return grouped
