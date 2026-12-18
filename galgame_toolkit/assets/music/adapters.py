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
        adapter_key="audio_as_code",
        backend_kind="local_renderer",
        display_name="audio-as-code 过程化乐谱渲染器",
        capability="结构化乐谱离线确定性渲染 WAV / 分轨 stems / type-1 MIDI / JSON 报告；validate / inspect 校验音域、复音数、同音高跨小节重叠",
        source_type="local_lib",
        runtime_requirement="pip install audio-as-code；依赖 numpy / mido / pydantic；纯本地离线，无需 GPU / 音频设备",
        optional_dependency="audio-as-code",
        artifact_format="wav / stem / midi / json",
        maturity="alpha",
        notes="云主机离线实测三首小样（慢板抒情 / 电子追击 / 悬疑氛围）；重复渲染 MD5 一致，确定性可复现；校验真能拦下同音高跨小节重叠，MIDI 不可导出。混响 / 滤波 / 延迟与尾音不进 MIDI，MIDI 音色取决于外部合成器。与 mido 直接对比存在出入：mido 仅浅层 MIDI 事件读写，本工具在排版、合成、校验侧更强，乐器采样受 SoundFont 与 GM 映射限制，不宜据本轮浅测下优劣结论。审美与创作归 Agent / Skill 层，工具层只负责稳定出声、可复现、可量化验收。",
        risks=[
            "2026 年新仓，API 未冻结；单次离线渲染上限 300 秒",
            "静态采样回放缺连奏 / 揉弦 / 人性化起伏，无混音母带与人声演唱",
            "混响 / 滤波 / 自动化包络不随 MIDI 导出，换原声后是干声",
        ],
        meta={
            "external_test": "cloud-host-offline-2026-12-17",
            "report_url": "https://www.feishu.cn/drive/file/BBCXbr4n2ol2taxFqBvcnR0Inef",
        },
    ),
    MusicAdapterProfile(
        adapter_key="cochlea",
        backend_kind="local_renderer",
        display_name="Cochlea 渲染器 + 音频数值校验器",
        capability="乐谱离线渲染 WAV / stems / MIDI；lint 静态检查，render --verify 内置真峰值 / 静音尾 / 连续性 / 速度断言；probe 回读响度 / 真峰值 / onset / 音高 / 速度，diff 确定性比对，import / export / spectro",
        source_type="local_tool",
        runtime_requirement="cargo install cochlea，需 Rust 工具链；可选 cochlea-mcp；纯本地离线，无 ffmpeg / 音频设备 / GPU",
        optional_dependency="cochlea",
        artifact_format="wav / stem / midi / png / json",
        maturity="alpha",
        notes="云主机离线实测悬疑氛围小样；重复渲染 byte-identical，断言失败非零退出并给 JSON 报告。速度 / 调性检测在本批小样误判明显，只作弱断言参考；export 把多轨挤 channel 0、部分 GM 映射错误，需手动重映射。与 mido 对比同样存在出入，本轮浅测不构成优劣定论。",
        risks=[
            "2026 年新仓，API 未冻结；Rust 工具链编译耗时（约 2–3 分钟）",
            "速度 / 调性检测误判时不能当事实，只作参考信号",
            "静态采样回放缺人性化，无混音母带与人声演唱",
        ],
        meta={
            "external_test": "cloud-host-offline-2026-12-17",
            "report_url": "https://www.feishu.cn/drive/file/BBCXbr4n2ol2taxFqBvcnR0Inef",
        },
    ),
    MusicAdapterProfile(
        adapter_key="monochord",
        backend_kind="local_renderer",
        display_name="Monochord 过程化 DAW（numpy 单依赖）",
        capability="Agent 写 song.py DSL 脚本，NumPy 逐帧合成 + 内置鼓组采样；12 合成器 / 17 效果 / 三种 groove；导出立体声 WAV、4 分轨 stems、type-1 MIDI；CLI 覆盖 init / inspect / check / render / audition / compare / stitch / suggest",
        source_type="local_lib",
        runtime_requirement="本地仓 pip install -e .；依赖仅 numpy，Python ≥3.9；离线确定性回放；交互 TUI 命令需 SDL2 / Cairo / Pango，无头环境不可跑",
        optional_dependency="monochord",
        artifact_format="wav / stem / midi",
        maturity="alpha",
        notes="云主机离线实测 C 大调轻民谣 96 BPM 8 小节（种子 42）：check --audio 通过（55 notes / 20.10 s），MIDI 读回 4 轨 119 音；连渲两次 WAV MD5 一致，确定性可复现。混音偏热（峰值 0.9998，建议压低约 −4.1 dB，无削波样本）。产物只能写项目 render/、stems/ 目录。上游 v1.0 仍有未修小 bug（notes.py 缺一行 import），本地补丁未推远端；DSL 循环变量 beat 与内置函数 beat() 冲突需改名。适合作为 Python 后端样板对照，但 CLI / DSL 自成体系，接入应包一层适配后端，不直接硬引。",
        risks=[
            "v1.0 自述 raw，上游仍有未修小 bug，接入需锁版本并打本地补丁",
            "DSL 自成体系，变量名需避让内置函数；产物路径限制在项目 render/、stems/ 下",
            "内置鼓组采样 + 过程合成，缺人性化起伏与混音母带，无真实乐器质感",
        ],
        meta={
            "external_test": "cloud-host-offline-2026-12-18",
            "report_url": "https://www.feishu.cn/drive/file/Yu2mbIgQGoiRy5x0lOecSVqLnSf",
            "source_ref": "partially-human/monochord-daw",
            "license": "MIT",
            "version": "v1.0.0",
        },
    ),
    MusicAdapterProfile(
        adapter_key="dora_ssr",
        backend_kind="engine_bundle",
        display_name="Dora SSR 引擎内置音乐 Skill（仅参考 schema）",
        capability="引擎按需 Skill：TypeScript MusicDefinition → transpile Lua → 协程调 generateMusicAsync → Rust 静态库合成 / 混音 / 编码落盘 WAV / Ogg；composition（风格预设程序化编排）与 score（单小节音符 / 踏板 / 分轨 / MIDI）双路径；SF2/SF3 采样回放（rustysynth + lewton 解码），自动归一 −14 LUFS 并回报峰值 / 削波 / LUFS",
        source_type="engine_bundle",
        runtime_requirement="需 Dora SSR 引擎宿主（AppImage 约 111.5 MB，Xvfb 无头可起）；音乐 Rust 模块嵌在引擎 workspace 静态库，无独立发布 crate；CLI 是薄 HTTP 客户端，代理本地引擎服务 127.0.0.1:8866",
        optional_dependency=None,
        artifact_format="wav / ogg / stem / midi",
        maturity="placeholder",
        notes="云主机无头实测三条闭环：composition chiptune 7.2 s（种子 20261218，MD5 一致）；score 提示音 2.0 s（种子 7，四分轨 + MIDI）；SoundFont 回放 2.5 s（种子 11，GM 长笛 + 钢琴，SF2/SF3 各跑通）。踩坑：SF 资源走引擎 Content 搜索路径，放项目 Audio/ 下报 not found，须放引擎资产根；音乐生成必须在引擎协程里调，CLI 本身不合成，脱离引擎宿主（纯 Python / 无 GUI）无可用入口。取舍：score/composition 分层、角色分轨、SF 选音色、自动响度归一这些设计可搬进工具库；引擎绑定的 Rust 合成内核不要移植进纯 Python 后端。",
        risks=[
            "与引擎运行时强绑定，拆不进纯 Python 工具库；本工具库仅参考 schema 与功能清单，不构造后端",
            "随引擎版本演进 API 可能变；Spine 运行时另需商业授权",
            "内置过程合成电子味偏重，采样音色映射 / 平衡需自调；未测 WASM / Godot 嵌入、长 BGM Ogg 编码",
        ],
        meta={
            "external_test": "cloud-host-offline-2026-12-18",
            "report_url": "https://www.feishu.cn/drive/file/Yu2mbIgQGoiRy5x0lOecSVqLnSf",
            "source_ref": "IppClub/Dora-SSR",
            "license": "MIT（Spine 运行时另需商业授权）",
            "version": "v1.10.3",
            "integration": "reference-only",
        },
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
