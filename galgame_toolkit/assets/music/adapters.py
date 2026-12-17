"""音频 / 音乐外部工具适配目录。

这里的目标不是替模型内置作曲能力，而是记录：
- 哪些外部工具可接（本地 MIDI 库、远程音乐模型 / 素材 API、采样库 / DAW / 中间件）；
- 接入本工具库时走哪一类后端、需要什么可选依赖或端点；
- 可交换的产物格式、成熟度、风险与许可核对要点。

剧情 / 编排层只接收统一 :class:`MusicRequest` / :class:`MusicResult`，
不绑定具体 MIDI 库、音乐模型厂商或 DAW。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .backends import (
    MidiExportBackend,
    MusicBackend,
    NullMusicBackend,
    RemoteMusicModelBackend,
    SampleExchangeBackend,
)


@dataclass(frozen=True)
class MusicAdapterProfile:
    """单个音频 / 音乐外部工具的适配说明。"""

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
    license_note: str = "下载前核对模型、采样库与素材许可；工具库不随包携带第三方权重、采样或音频文件。"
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


MUSIC_ADAPTER_PROFILES: list[MusicAdapterProfile] = [
    MusicAdapterProfile(
        adapter_key="mido_midi",
        backend_kind="midi_export",
        display_name="本地 MIDI 库（mido）导出",
        capability="把内部乐谱序列化为标准 MIDI 文件，供外部 DAW / 采样库播放或再编排",
        source_type="local_lib",
        runtime_requirement="可选依赖 mido；无需联网，不携带采样库",
        optional_dependency="mido",
        artifact_format="midi",
        maturity="placeholder",
        notes="当前自有乐谱流水线尚未落地，后端只做依赖探测与占位降级；音符序列 -> MIDI 文件的导出后续接入。外部云主机离线实测链路：mido 写多轨 MIDI，pretty_midi 读回校验，tinysoundfont + 开源 SoundFont 渲染 WAV（实测报告链接见 README 音频适配段）。",
        risks=[
            "mido 只处理 MIDI 事件，不负责音色；播放音色需另接软音源或采样库",
            "可选依赖未安装时后端降级为不可用，不伪装产出 MIDI",
        ],
        meta={"external_test": "cloud-host-offline-2026-12-17"},
    ),
    MusicAdapterProfile(
        adapter_key="pretty_midi",
        backend_kind="midi_export",
        display_name="pretty_midi 轨 / 钢琴卷操作",
        capability="按轨与钢琴卷读取、操作 MIDI 数据，可接 fluidsynth 做离线合成",
        source_type="local_lib",
        runtime_requirement="可选依赖 pretty_midi；离线渲染另需 fluidsynth（或其 Python 薄封装 tinysoundfont）与开源 SoundFont 音色库",
        optional_dependency="pretty_midi",
        artifact_format="midi",
        maturity="placeholder",
        notes="偏研究与分析侧的 MIDI 操作库；当前仅登记适配位，真实读写与合成未接入。云主机实测可由 tinysoundfont + GeneralUser-GS.sf2 离线渲染；fluidsynth 命令行未装上，由 tinysoundfont 代替。",
        risks=[
            "fluidsynth / tinysoundfont 与音色库许可需单独核对，不能随工具库打包",
            "对复调、力度控制的支持程度依赖具体库版本",
        ],
        meta={"external_test": "cloud-host-offline-2026-12-17"},
    ),
    MusicAdapterProfile(
        adapter_key="remote_music_model",
        backend_kind="remote_model",
        display_name="远程音乐生成模型 / 素材 API",
        capability="由外部音乐模型按 prompt 产出 loop、stem、变体或片段素材",
        source_type="remote_api",
        runtime_requirement="可访问远程 endpoint；模型名与凭证由调用方管理，缺省回退环境变量",
        optional_dependency=None,
        artifact_format="wav / ogg / stem / loop",
        maturity="placeholder",
        notes="端点未配置或未提供 prompt 时后端返回不可达与未产出警告；当前不发起网络调用，真实请求与素材落盘后续接入。凭证不回显、不进产物元数据。",
        risks=[
            "素材外传前必须核对授权、隐私与服务条款",
            "服务稳定性、限流与计费不由本工具库控制",
            "生成素材的循环点、电平与许可需离线复查",
        ],
    ),
    MusicAdapterProfile(
        adapter_key="sample_daw_exchange",
        backend_kind="sample_exchange",
        display_name="采样库 / DAW / 游戏音频中间件交换",
        capability="产物落盘后交外部 DAW、Wwise、FMOD 或采样库重新编排、分层与自适应混音",
        source_type="sample_exchange",
        runtime_requirement="无 Python 包依赖；走文件交换，由外部工具导入",
        optional_dependency=None,
        artifact_format="wav / ogg / midi / stem",
        maturity="placeholder",
        notes="约定文件契约与落盘路径；分层 stem、循环点与状态挂接由外部中间件完成，本工具库不替代 Wwise / FMOD。",
        risks=[
            "外部工程导入后的对齐、同步与混音需人工复查",
            "中间件授权与采样许可以对应产品为准",
        ],
    ),
    MusicAdapterProfile(
        adapter_key="null",
        backend_kind="null",
        display_name="空后端",
        capability="不调用任何外部工具，只保留请求规格与未产出报告",
        source_type="null",
        runtime_requirement="无",
        optional_dependency=None,
        artifact_format="",
        maturity="ready",
        notes="所有外部后端不可用时的兜底降级；不伪装产出音频或 MIDI。",
        risks=[],
    ),
]


def list_music_adapters() -> list[MusicAdapterProfile]:
    """返回音频 / 音乐外部工具适配表。"""

    return list(MUSIC_ADAPTER_PROFILES)


def get_music_adapter(adapter_key: str) -> MusicAdapterProfile | None:
    """按 key 获取单个适配说明。"""

    for profile in MUSIC_ADAPTER_PROFILES:
        if profile.adapter_key == adapter_key:
            return profile
    return None


def music_adapter_summary() -> dict[str, list[dict[str, Any]]]:
    """按来源类型汇总适配项。"""

    grouped: dict[str, list[dict[str, Any]]] = {}
    for profile in MUSIC_ADAPTER_PROFILES:
        grouped.setdefault(profile.source_type, []).append(profile.to_dict())
    return grouped


# 后端 key -> 后端工厂；便于装配门面按 key 取后端，缺省回退空后端。
_BACKEND_FACTORIES: dict[str, type[MusicBackend]] = {
    "mido_midi": MidiExportBackend,
    "remote_music_model": RemoteMusicModelBackend,
    "sample_daw_exchange": SampleExchangeBackend,
    "null": NullMusicBackend,
}


def create_music_backend(adapter_key: str) -> MusicBackend:
    """按适配 key 构造对应后端；未知 key 回退空后端。"""

    factory = _BACKEND_FACTORIES.get(adapter_key)
    if factory is None:
        return NullMusicBackend()
    return factory()
