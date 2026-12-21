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
        adapter_key="kokoro_onnx",
        backend_kind="local_offline",
        display_name="本地离线 TTS：Kokoro 82M（kokoro-onnx）",
        capability="把台词文本按语种、音色档、语速 / 音调与情绪标签离线合成为语音片段，落盘 WAV；StyleTTS2 架构 ONNX 推理，CPU 可跑，预置多音色，支持普通话",
        source_type="local_lib",
        runtime_requirement="可选依赖 kokoro-onnx 与 onnxruntime；离线推理另需下载对应语种音色权重（中文模型约数百 MB），工具库不随包携带；无需 GPU，CPU 约数 GB 内存",
        optional_dependency="kokoro-onnx",
        artifact_format="wav / ogg",
        maturity="placeholder",
        notes="开源权重里离线自然度靠前的候选之一；Apache-2.0。无声音克隆、无显式情绪控制，音色由预置 voice embedding 决定。当前只登记适配位，真实文本 -> 语音合成、音色选择、采样率转换与多句拼接尚未接入；导入名 kokoro_onnx 与 pip 包名 kokoro-onnx 不同，可装性以实测环境为准。",
        risks=[
            "音色权重 / voice pack 许可需单独核对，不能随工具库打包",
            "CPU 推理内存与耗时受模型大小限制，长台词需分批合成",
            "无可调情绪曲线，情感表现依赖预置音色与文本停顿",
            "可选依赖未安装时后端降级为不可用，不伪装产出语音",
        ],
        meta={"license": "Apache-2.0", "module_name": "kokoro_onnx", "priority": "local-offline"},
    ),
    SpeechAdapterProfile(
        adapter_key="piper_tts",
        backend_kind="local_offline",
        display_name="本地离线 TTS：Piper（VITS→ONNX）",
        capability="把台词文本按语种、音色档与语速离线合成为语音片段，落盘 WAV / OGG；30+ 语种、100+ 音色包，CPU 推理快，适合受限硬件兜底",
        source_type="local_lib",
        runtime_requirement="可选依赖 piper-tts；离线推理另需下载对应语种音色包（16 kHz / 22.05 kHz 档），工具库不随包携带；无需 GPU",
        optional_dependency="piper-tts",
        artifact_format="wav / ogg",
        maturity="placeholder",
        notes="轻量 ONNX 引擎、低功耗友好；中文音色覆盖与情感起伏通常有限，角色音色档映射需后续结合实测补表。当前只登记适配位，真实合成、音色选择、采样率转换与多句拼接尚未接入；导入名 piper 与 pip 包名 piper-tts 不同。",
        risks=[
            "2025 年起重授权 GPLv3（旧版 MIT），且每个音色包许可需单独核对，不能随工具库打包",
            "离线引擎的自然度、情感起伏与断句人性化程度依赖具体库与音色",
            "可选依赖未安装时后端降级为不可用，不伪装产出语音",
        ],
        meta={"license": "GPLv3-or-later（音色包另核）", "module_name": "piper", "priority": "local-offline"},
    ),
    SpeechAdapterProfile(
        adapter_key="kitten_nano",
        backend_kind="local_offline",
        display_name="本地离线 TTS：Kitten TTS Nano（INT8 低内存档）",
        capability="INT8 量化小模型离线合成语音片段，峰值内存占用低，适合极低内存 / 非实时批量配音场景",
        source_type="local_lib",
        runtime_requirement="可选依赖对应 Kitten TTS 运行库；离线推理另需下载量化模型权重，工具库不随包携带；非实时批量合成，无流式输出",
        optional_dependency="kitten_tts",
        artifact_format="wav",
        maturity="placeholder",
        notes="内存最省的一档离线候选，模型约数十 MB；合成延迟较高（需整句合成完再播放），音色与自然度以实测为准。当前只登记适配位，真实合成未接入；包名 / 导入名待实测环境核对。",
        risks=[
            "模型权重许可需单独核对，不能随工具库打包",
            "非实时、无流式，不适合边出边播的实时对话场景",
            "量化小模型的自然度与音色丰富度弱于中档离线模型",
        ],
        meta={"license": "Apache-2.0", "priority": "local-offline-low-memory"},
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
        notes="端点未配置或未提供文本时后端返回不可达与未产出警告；当前不发起网络调用，真实请求、响应解析与语音落盘后续接入。凭证不回显、不进产物元数据。克隆路线（如 XTTS v2 / F5-TTS 一类）通常模型重、需 GPU、且多为非商业许可，受限硬件与开源交付前需单独核对；在线引擎（如 edge-tts 一类）文本需外传，离线优先场景不作为默认途径。",
        risks=[
            "台词与音色样本外传前必须核对授权、隐私与服务条款",
            "声音克隆的肖像 / 声音权归属需单独确认；克隆模型许可可能限非商业",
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
# 本地离线候选当前共用占位后端（只做依赖探测与降级，不真实合成），按导入名区分。
_BACKEND_FACTORIES: dict[str, Any] = {
    "kokoro_onnx": lambda: LocalOfflineTtsBackend(module_name="kokoro_onnx", label="kokoro"),
    "piper_tts": lambda: LocalOfflineTtsBackend(module_name="piper", label="piper"),
    "kitten_nano": lambda: LocalOfflineTtsBackend(module_name="kitten_tts", label="kitten nano"),
    "remote_voice_clone": RemoteVoiceCloneBackend,
    "null": NullSpeechBackend,
}


def create_speech_backend(adapter_key: str) -> SpeechBackend:
    """按适配 key 构造对应后端；未知 key 回退空后端。"""

    factory = _BACKEND_FACTORIES.get(adapter_key)
    if factory is None:
        return NullSpeechBackend()
    return factory()
