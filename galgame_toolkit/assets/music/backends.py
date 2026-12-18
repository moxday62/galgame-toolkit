"""音频 / 音乐外部工具后端抽象与占位降级。

定位（先外部适配、后自有流水线）：
- 本层不内置作曲模型、不替模型拿创意决策；模型负责往规格里填内容，
  后端只负责把规格接到外部工具（MIDI 库 / 远程音乐模型 / 采样库与 DAW 交换）。
- 自有乐谱编排流水线（调性 / 声部 / 和弦 / 段落 / 动机复用与校验）后置；
  本轮只落地后端抽象、可选依赖探测和占位降级。

后端纪律（对齐绘图 / 抠图后端）：
- 后端不可用、可选依赖未安装、端点未配置或规格非法时，返回 ``success=False``
  与明确警告，**不伪装产出**；
- 凭证只从构造参数或环境变量读取，不回显、不进结果字典与产物元数据；
- 可选依赖（mido / pretty_midi 等）缺失时守卫降级为跳过，不视为失败。
"""

from __future__ import annotations

import importlib.util
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# 素材类别：BGM 持续轨道、SE 瞬发音效、角色语音、分层 stem（供自适应混音）。
MUSIC_KINDS = {"bgm", "se", "voice", "stem"}
# 后端类别：MIDI 编排 / 导出库、本地过程化乐谱渲染器、远程音乐模型或素材 API、采样库 / DAW / 中间件交换、引擎内嵌绑定（仅参考 schema，不构造后端）、空后端。
MUSIC_BACKEND_KINDS = {"midi_export", "local_renderer", "remote_model", "sample_exchange", "engine_bundle", "null"}
# 可交换产物格式。
MUSIC_FORMATS = {"midi", "wav", "ogg", "mp3", "stem"}


def _has_module(name: str) -> bool:
    """探测可选 Python 依赖是否可导入；缺失返回 False，不抛异常。"""

    return importlib.util.find_spec(name) is not None


def _env_first(param: str | None, env_key: str) -> str | None:
    """参数优先，其次环境变量；都没有返回 None。"""

    if param is not None:
        return param
    return os.environ.get(env_key)


@dataclass
class MusicRequest:
    """一次音频 / 音乐产物请求（纯数据契约）。

    kind: 素材类别（bgm / se / voice / stem）；
    prompt: 外部模型或素材检索的自然语言描述（远程后端必需，MIDI 库后端可选）；
    tempo: 速度（BPM，正数）；
    key: 调性标记（如 C / Am / D#，仅作记录，不做乐理校验）；
    duration: 时长（秒，正数）；
    seed: 随机种子，None 时由后端自取；
    output_format: 产物格式（midi / wav / ogg / mp3 / stem）；
    output_path: 指定产物路径，None 时由后端按 output_dir 命名；
    meta: 后端扩展参数。
    """

    kind: str = "bgm"
    prompt: str = ""
    tempo: float = 120.0
    key: str = "C"
    duration: float = 8.0
    seed: int | None = None
    output_format: str = "midi"
    output_path: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        """通用范围校验；返回错误列表，空列表表示合法。"""

        errors: list[str] = []
        if self.kind not in MUSIC_KINDS:
            errors.append(f"未知素材类别: {self.kind!r}（可选: {', '.join(sorted(MUSIC_KINDS))}）")
        if self.output_format not in MUSIC_FORMATS:
            errors.append(f"未知产物格式: {self.output_format!r}（可选: {', '.join(sorted(MUSIC_FORMATS))}）")
        if self.tempo <= 0:
            errors.append("速度 tempo 必须为正数")
        if self.duration <= 0:
            errors.append("时长 duration 必须为正数")
        if self.seed is not None and not isinstance(self.seed, int):
            errors.append("随机种子 seed 必须为整数")
        return errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "prompt": self.prompt,
            "tempo": self.tempo,
            "key": self.key,
            "duration": self.duration,
            "seed": self.seed,
            "output_format": self.output_format,
            "output_path": self.output_path,
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "MusicRequest":
        return cls(
            kind=str(raw.get("kind", "bgm")),
            prompt=str(raw.get("prompt", "")),
            tempo=float(raw.get("tempo", 120.0)),
            key=str(raw.get("key", "C")),
            duration=float(raw.get("duration", 8.0)),
            seed=raw.get("seed"),
            output_format=str(raw.get("output_format", "midi")),
            output_path=raw.get("output_path"),
            meta=dict(raw.get("meta", {})),
        )


@dataclass
class MusicResult:
    """单次音频 / 音乐产物结果。"""

    output_path: str | Path | None = None
    backend_key: str = "null"
    backend_kind: str = "null"
    success: bool = False
    output_format: str = ""
    warnings: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "output_path": str(self.output_path) if self.output_path else None,
            "backend_key": self.backend_key,
            "backend_kind": self.backend_kind,
            "success": self.success,
            "output_format": self.output_format,
            "warnings": list(self.warnings),
            "meta": dict(self.meta),
        }


class MusicBackend(ABC):
    """音频 / 音乐后端抽象。

    外部自写适配器时继承本类并实现 :meth:`render`；:meth:`ping` 可选覆盖。
    输入 :class:`MusicRequest`（纯数据请求契约），返回 :class:`MusicResult`。
    后端不可用或规格非法时返回 ``success=False`` 与明确警告，不伪装产出。
    """

    key: str = "abstract"
    backend_kind: str = "null"

    @abstractmethod
    def render(self, request: MusicRequest, output_dir: str | Path) -> MusicResult:
        """按请求把产物落到 output_dir；具体后端负责调用外部工具或合成。"""

        raise NotImplementedError

    def ping(self) -> bool:
        """探测后端是否可用。默认不访问外部服务。"""

        return False

    def _validation_failure(self, request: MusicRequest, errors: list[str]) -> MusicResult:
        """构造校验未通过的结果；非法请求不提交到任何后端。"""

        return MusicResult(
            backend_key=self.key,
            backend_kind=self.backend_kind,
            success=False,
            output_format=request.output_format,
            warnings=errors,
            meta={"reachable": False, "audio_produced": False, "reason": "validation_errors"},
        )


class NullMusicBackend(MusicBackend):
    """空后端：不调用任何外部工具，只返回未产出结果。"""

    key = "null"
    backend_kind = "null"

    def ping(self) -> bool:
        return True

    def render(self, request: MusicRequest, output_dir: str | Path) -> MusicResult:
        return MusicResult(
            backend_key=self.key,
            backend_kind=self.backend_kind,
            success=False,
            output_format=request.output_format,
            warnings=["未接入真实音频 / 音乐后端，仅保留请求规格；未产出音频或 MIDI"],
            meta={"audio_produced": False},
        )


class MidiExportBackend(MusicBackend):
    """MIDI 编排 / 导出库后端（mido / pretty_midi 一类）。

    当前自有乐谱流水线尚未落地，这里只做可选依赖探测与占位降级：
    未安装 mido 时 :meth:`ping` 返回 False，render 不伪装写出 MIDI。
    真实音符序列 -> MIDI 文件的导出在自有乐谱流水线完成后接入。
    """

    key = "midi_export"
    backend_kind = "midi_export"
    optional_dependency = "mido"

    def __init__(self, module_name: str = "mido") -> None:
        self.module_name = module_name

    def ping(self) -> bool:
        return _has_module(self.module_name)

    def render(self, request: MusicRequest, output_dir: str | Path) -> MusicResult:
        errors = request.validate()
        if errors:
            return self._validation_failure(request, errors)
        if not self.ping():
            return MusicResult(
                backend_key=self.key,
                backend_kind=self.backend_kind,
                success=False,
                output_format=request.output_format,
                warnings=[f"可选依赖 {self.module_name} 未安装，MIDI 导出后端不可用；未产出文件"],
                meta={"reachable": False, "audio_produced": False},
            )
        return MusicResult(
            backend_key=self.key,
            backend_kind=self.backend_kind,
            success=False,
            output_format=request.output_format,
            warnings=["MIDI 音符序列导出尚未接入自有乐谱流水线；当前仅保留请求规格"],
            meta={"reachable": True, "audio_produced": False},
        )


class RemoteMusicModelBackend(MusicBackend):
    """远程音乐生成模型 / 素材 API 占位后端。

    端点、模型名与凭证可由构造参数注入，缺省回退环境变量；
    凭证只存内部实例，不回显、不进结果字典。真实请求、响应解析、
    素材落盘与重试在后续接入，当前不发起任何网络调用。
    """

    key = "remote_music_model"
    backend_kind = "remote_model"

    def __init__(
        self,
        endpoint: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._endpoint = _env_first(endpoint, "TOOLKIT_MUSIC_BASE_URL") or _env_first(endpoint, "MUSIC_BASE_URL")
        self._model = _env_first(model, "TOOLKIT_MUSIC_MODEL") or _env_first(model, "MUSIC_MODEL")
        self._api_key = _env_first(api_key, "TOOLKIT_MUSIC_API_KEY") or _env_first(api_key, "MUSIC_API_KEY")
        self._timeout = timeout

    def ping(self) -> bool:
        return bool(self._endpoint)

    @property
    def model(self) -> str | None:
        return self._model

    def render(self, request: MusicRequest, output_dir: str | Path) -> MusicResult:
        errors = request.validate()
        if errors:
            return self._validation_failure(request, errors)
        if not self.ping():
            return MusicResult(
                backend_key=self.key,
                backend_kind=self.backend_kind,
                success=False,
                output_format=request.output_format,
                warnings=["远程音乐模型端点未配置；未发起请求、未产出素材"],
                meta={"reachable": False, "audio_produced": False},
            )
        if not request.prompt.strip():
            return MusicResult(
                backend_key=self.key,
                backend_kind=self.backend_kind,
                success=False,
                output_format=request.output_format,
                warnings=["远程音乐模型需要 prompt 描述；当前未提供，未发起请求"],
                meta={"reachable": True, "audio_produced": False},
            )
        return MusicResult(
            backend_key=self.key,
            backend_kind=self.backend_kind,
            success=False,
            output_format=request.output_format,
            warnings=["远程音乐模型请求 / 素材落盘尚未接入；当前仅保留请求规格"],
            meta={"reachable": True, "audio_produced": False, "model": self._model},
        )


class SampleExchangeBackend(MusicBackend):
    """采样库 / DAW / 游戏音频中间件交换占位后端。

    不做实时合成；约定产物（WAV / OGG / MIDI / stem）落盘后交外部
    DAW、Wwise、FMOD 或采样库重新编排与分层。当前只记录该交换途径。
    """

    key = "sample_daw_exchange"
    backend_kind = "sample_exchange"

    def ping(self) -> bool:
        return True

    def render(self, request: MusicRequest, output_dir: str | Path) -> MusicResult:
        errors = request.validate()
        if errors:
            return self._validation_failure(request, errors)
        return MusicResult(
            backend_key=self.key,
            backend_kind=self.backend_kind,
            success=False,
            output_format=request.output_format,
            warnings=["采样库 / DAW / 中间件交换途径尚未接入；产物需交外部工具编排，当前未产出文件"],
            meta={"audio_produced": False},
        )
