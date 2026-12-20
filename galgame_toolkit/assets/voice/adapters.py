"""角色语音 / 配音外部工具适配目录。

这里的目标不是替模型内置配音 / 克隆能力，而是记录：
- 哪些外部 TTS 工具可接（本地离线开源库、远程合成 / 克隆 API）；
- 接入本工具库时走哪一类后端、需要什么可选依赖或端点；
- 可交换的语音产物格式、成熟度、风险与许可核对要点。

剧情 / 编排层只接收统一 :class:`SpeechRequest` / :class:`SpeechResult`，
不绑定具体 TTS 库、音色厂商或克隆服务。本地离线开源 TTS 本轮只登记适配位，
不进真实合成；真实后端接入与音色档表后置。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .backends import (
    LocalOfflineTtsBackend,
    NullSpeechBackend,
    RemoteVoiceCloneBackend,
    SpeechBackend,
)


@dataclass(frozen=True)
class SpeechAdapterProfile:
    """单个语音 / 配音外部工具的适配说明。"""

    adapter_key: str
    backend_kind: str
    display_name: str
    capability: str
    source_type: str
    runtime_requirement: str
    optional_dependency: str | None
    artifact_format: str
    maturity: str
    notes: str
    risks: list[str] = field(default_factory=list)
    license_note: str = "下载前核对模型权重、音色库与采样许可；工具库不随包携带第三方权重、音色或语音样本。"
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapter_key": self.adapter_key,
            "backend_kind": self.backend_kind,
            "display_name": self.display_name,
            "capability": self.capability,
            "source_type": self.source_type,
            "runtime_requirement": self.runtime_requirement,
            "optional_dependency": self.optional_dependency,
            "artifact_format": self.artifact_format,
            "maturity": self.maturity,
            "notes": self.notes,
            "risks": self.risks,
            "license_note": self.license_note,
            "meta": self.meta,
        }


SPEECH_ADAPTER_PROFILES: list[SpeechAdapterProfile] = [
    SpeechAdapterProfile(
        adapter_key="piper_tts",
        backend_kind="local_offline",
        display_name="本地离线开源 TTS（piper 一类 ONNX 推理）",
        capability="把台词文本按语种、音色档、语速 / 音调与情绪标签离线合成为语音片段，落盘 WAV / OGG；可作受限硬件下不联网的配音途径",
        source_type="local_lib",
        runtime_requirement="可选依赖对应本地 TTS 库（如 piper-tts）；离线推理另需下载对应语种音色权重，工具库不随包携带；无需 GPU",
        optional_dependency="piper-tts",
        artifact_format="wav / ogg / mp3",
        maturity="placeholder",
        notes="本轮优先调研本地离线开源 TTS；当前只登记适配位，真实文本 -> 语音合成、音色选择、采样率转换与多句拼接尚未接入。piper 一类轻量 ONNX 引擎低功耗友好，但中文音色覆盖与情感表现通常有限，角色音色档映射需后续结合实测补表。",
        risks=[
            "音色权重 / 模型许可需单独核对，不能随工具库打包",
            "离线引擎的自然度、情感起伏与断句人性化程度依赖具体库与音色",
            "可选依赖未安装时后端降级为不可用，不伪装产出语音",
        ],
        meta={"priority": "local-offline"},
    ),
    SpeechAdapterProfile(
        adapter_key="remote_voice_clone",
        backend_kind="remote_api",
        display_name="远程语音合成 / 声音克隆 API",
        capability="由外部 TTS 或克隆服务按文本、说话人音色与情绪产出语音片段，或基于参考样本克隆角色音色",
        source_type="remote_api",
        runtime_requirement="可访问远程 endpoint；模型名与凭证由调用方管理，缺省回退环境变量",
        optional_dependency=None,
        artifact_format="wav / ogg / mp3",
        maturity="placeholder",
        notes="端点未配置或未提供文本时后端返回不可达与未产出警告；当前不发起网络调用，真实请求、响应解析与语音落盘后续接入。凭证不回显、不进产物元数据。",
        risks=[
            "台词与音色样本外传前必须核对授权、隐私与服务条款",
            "声音克隆的肖像 / 声音权归属需单独确认",
            "服务稳定性、限流与计费不由本工具库控制",
        ],
    ),
    SpeechAdapterProfile(
        adapter_key="null",
        backend_kind="null",
        display_name="空后端",
        capability="不调用任何外部工具，只保留请求规格与未产出报告",
        source_type="null",
        runtime_requirement="无",
        optional_dependency=None,
        artifact_format="",
        maturity="ready",
        notes="所有外部语音后端不可用时的兜底降级；不伪装产出语音文件。",
        risks=[],
    ),
]


def list_voice_adapters() -> list[SpeechAdapterProfile]:
    """返回语音 / 配音外部工具适配表。"""

    return list(SPEECH_ADAPTER_PROFILES)


def get_voice_adapter(adapter_key: str) -> SpeechAdapterProfile | None:
    """按 key 获取单个适配说明。"""

    for profile in SPEECH_ADAPTER_PROFILES:
        if profile.adapter_key == adapter_key:
            return profile
    return None


def voice_adapter_summary() -> dict[str, list[dict[str, Any]]]:
    """按来源类型汇总适配项。"""

    grouped: dict[str, list[dict[str, Any]]] = {}
    for profile in SPEECH_ADAPTER_PROFILES:
        grouped.setdefault(profile.source_type, []).append(profile.to_dict())
    return grouped


# 后端 key -> 后端工厂；便于装配门面按 key 取后端，缺省回退空后端。
_BACKEND_FACTORIES: dict[str, type[SpeechBackend]] = {
    "piper_tts": LocalOfflineTtsBackend,
    "remote_voice_clone": RemoteVoiceCloneBackend,
    "null": NullSpeechBackend,
}


def create_speech_backend(adapter_key: str) -> SpeechBackend:
    """按适配 key 构造对应后端；未知 key 回退空后端。"""

    factory = _BACKEND_FACTORIES.get(adapter_key)
    if factory is None:
        return NullSpeechBackend()
    return factory()
