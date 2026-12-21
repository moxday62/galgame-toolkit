"""角色语音 / 配音（TTS）外部工具后端抽象与占位降级。

定位（沿用音乐适配层：先外部适配位、后自有流水线）：
- 本层不内置配音 / 声音克隆模型，也不替模型选词、定情绪与音色映射；
  模型 / Agent 负责往 :class:`SpeechRequest` 填文本、说话人、音色档与情绪，
  后端只负责把规格接到外部 TTS 工具（本地离线库 / 远程合成或克隆 API）。
- 自有语音编排流水线（断句、停顿、角色音色档表、多句拼接与对齐）后置；
  本轮只落地后端抽象、可选依赖探测与占位降级。

后端纪律（对齐音乐 / 绘图 / 抠图后端）：
- 后端不可用、可选依赖未安装、端点未配置或规格非法时，返回 ``success=False``
  与明确警告，**不伪装产出**；
- 凭证只从构造参数或环境变量读取，不回显、不进结果字典与产物元数据；
- 可选依赖缺失时守卫降级为跳过，不视为失败。

与程序化哼鸣（``assets.sfx.vocal``）的分工：哼鸣只出元音 / 韵母拟声音节，
**不做真人语音 / TTS**；本包才是台词文本 -> 语音片段的外部适配位。
"""

from __future__ import annotations

import importlib.util
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# 支持语种：只收录中文与英文，其它语种暂不考虑（与哼鸣音节表口径一致）。
VOICE_LANGS = {"zh", "en"}
# 后端类别：本地离线开源 TTS 库、远程合成 / 克隆 API、空后端。
VOICE_BACKEND_KINDS = {"local_offline", "remote_api", "null"}
# 可交换语音产物格式。
VOICE_FORMATS = {"wav", "ogg", "mp3"}
# 情绪标签：仅作记录与后端映射提示，具体情感表现由后端音色库决定。
VOICE_EMOTIONS = {"neutral", "happy", "sad", "angry", "calm", "fear", "surprise"}


def _has_module(name: str) -> bool:
    """探测可选 Python 依赖是否可导入；缺失返回 False，不抛异常。"""

    return importlib.util.find_spec(name) is not None


def _env_first(param: str | None, env_key: str) -> str | None:
    """参数优先，其次环境变量；都没有返回 None。"""

    if param is not None:
        return param
    return os.environ.get(env_key)


@dataclass
class SpeechRequest:
    """一次台词语音合成请求（纯数据契约）。

    text: 待合成台词文本（TTS 必填，非空）；
    speaker: 说话人 / 角色名，仅作记录与音色映射键，不直接等于后端音色 ID；
    voice_profile: 音色档 / 音色 ID（如“少女中音”），具体可选音色由后端音色库决定；
    lang: 语种（zh / en）；
    rate: 语速倍率（正数，1.0 为正常语速）；
    pitch: 音调倍率（正数，1.0 为不变）；
    emotion: 情绪标签（neutral / happy / sad / angry / calm / fear / surprise）；
    sample_rate: 采样率（Hz，正数）；
    output_format: 产物格式（wav / ogg / mp3）；
    output_path: 指定产物路径，None 时由后端按 output_dir 命名；
    seed: 随机种子，None 时由后端自取；
    meta: 后端扩展参数（停顿、停顿位置、克隆样本路径等）。
    """

    text: str = ""
    speaker: str = ""
    voice_profile: str = ""
    lang: str = "zh"
    rate: float = 1.0
    pitch: float = 1.0
    emotion: str = "neutral"
    sample_rate: int = 22050
    output_format: str = "wav"
    output_path: str | None = None
    seed: int | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        """通用范围校验；返回错误列表，空列表表示合法。"""

        errors: list[str] = []
        if not self.text.strip():
            errors.append("台词文本 text 不能为空（TTS 必须有合成文本）")
        if self.lang not in VOICE_LANGS:
            errors.append(f"未知语种: {self.lang!r}（可选: {', '.join(sorted(VOICE_LANGS))}）")
        if self.emotion not in VOICE_EMOTIONS:
            errors.append(f"未知情绪: {self.emotion!r}（可选: {', '.join(sorted(VOICE_EMOTIONS))}）")
        if self.output_format not in VOICE_FORMATS:
            errors.append(f"未知产物格式: {self.output_format!r}（可选: {', '.join(sorted(VOICE_FORMATS))}）")
        if self.rate <= 0:
            errors.append("语速倍率 rate 必须为正数")
        if self.pitch <= 0:
            errors.append("音调倍率 pitch 必须为正数")
        if self.sample_rate <= 0:
            errors.append("采样率 sample_rate 必须为正数")
        if self.seed is not None and not isinstance(self.seed, int):
            errors.append("随机种子 seed 必须为整数")
        return errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "speaker": self.speaker,
            "voice_profile": self.voice_profile,
            "lang": self.lang,
            "rate": self.rate,
            "pitch": self.pitch,
            "emotion": self.emotion,
            "sample_rate": self.sample_rate,
            "output_format": self.output_format,
            "output_path": self.output_path,
            "seed": self.seed,
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "SpeechRequest":
        return cls(
            text=str(raw.get("text", "")),
            speaker=str(raw.get("speaker", "")),
            voice_profile=str(raw.get("voice_profile", "")),
            lang=str(raw.get("lang", "zh")),
            rate=float(raw.get("rate", 1.0)),
            pitch=float(raw.get("pitch", 1.0)),
            emotion=str(raw.get("emotion", "neutral")),
            sample_rate=int(raw.get("sample_rate", 22050)),
            output_format=str(raw.get("output_format", "wav")),
            output_path=raw.get("output_path"),
            seed=raw.get("seed"),
            meta=dict(raw.get("meta", {})),
        )


@dataclass
class SpeechResult:
    """单次语音合成结果。"""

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


class SpeechBackend(ABC):
    """语音 / 配音后端抽象。

    外部自写适配器时继承本类并实现 :meth:`synthesize`；:meth:`ping` 可选覆盖。
    输入 :class:`SpeechRequest`（纯数据请求契约），返回 :class:`SpeechResult`。
    后端不可用或规格非法时返回 ``success=False`` 与明确警告，不伪装产出。
    """

    key: str = "abstract"
    backend_kind: str = "null"

    @abstractmethod
    def synthesize(self, request: SpeechRequest, output_dir: str | Path) -> SpeechResult:
        """按请求把语音片段落到 output_dir；具体后端负责调用外部工具或合成。"""

        raise NotImplementedError

    def ping(self) -> bool:
        """探测后端是否可用。默认不访问外部服务。"""

        return False

    def _validation_failure(self, request: SpeechRequest, errors: list[str]) -> SpeechResult:
        """构造校验未通过的结果；非法请求不提交到任何后端。"""

        return SpeechResult(
            backend_key=self.key,
            backend_kind=self.backend_kind,
            success=False,
            output_format=request.output_format,
            warnings=errors,
            meta={"reachable": False, "audio_produced": False, "reason": "validation_errors"},
        )


class NullSpeechBackend(SpeechBackend):
    """空后端：不调用任何外部工具，只返回未产出结果。"""

    key = "null"
    backend_kind = "null"

    def ping(self) -> bool:
        return True

    def synthesize(self, request: SpeechRequest, output_dir: str | Path) -> SpeechResult:
        return SpeechResult(
            backend_key=self.key,
            backend_kind=self.backend_kind,
            success=False,
            output_format=request.output_format,
            warnings=["未接入真实语音 / 配音后端，仅保留请求规格；未产出语音文件"],
            meta={"audio_produced": False},
        )


class LocalOfflineTtsBackend(SpeechBackend):
    """本地离线开源 TTS 库占位后端（piper / kokoro-onnx / kitten 一类 ONNX 离线推理）。

    真实文本 -> 语音片段的合成、音色选择与采样率转换在自有语音流水线落地后接入；
    当前只做可选依赖探测与占位降级：未安装对应库时 :meth:`ping` 返回 False，
    synthesize 不伪装写出语音文件。不同候选库通过 ``module_name``（Python 导入名）
    与 ``label``（展示名）区分，探测口径与 pip 包名可能不同，以适配表 notes 为准。
    """

    key = "local_offline"
    backend_kind = "local_offline"

    def __init__(self, module_name: str = "piper", label: str = "piper") -> None:
        self.module_name = module_name
        self.label = label

    def ping(self) -> bool:
        return _has_module(self.module_name)

    def synthesize(self, request: SpeechRequest, output_dir: str | Path) -> SpeechResult:
        errors = request.validate()
        if errors:
            return self._validation_failure(request, errors)
        if not self.ping():
            return SpeechResult(
                backend_key=self.key,
                backend_kind=self.backend_kind,
                success=False,
                output_format=request.output_format,
                warnings=[f"可选依赖 {self.module_name} 未安装，{self.label} 本地离线 TTS 后端不可用；未产出文件"],
                meta={"reachable": False, "audio_produced": False},
            )
        return SpeechResult(
            backend_key=self.key,
            backend_kind=self.backend_kind,
            success=False,
            output_format=request.output_format,
            warnings=[f"{self.label} 本地离线 TTS 合成尚未接入自有语音流水线；当前仅保留请求规格"],
            meta={"reachable": True, "audio_produced": False},
        )


class RemoteVoiceCloneBackend(SpeechBackend):
    """远程语音合成 / 声音克隆 API 占位后端。

    端点、模型名与凭证可由构造参数注入，缺省回退环境变量；
    凭证只存内部实例，不回显、不进结果字典。真实请求、响应解析、
    语音落盘与重试在后续接入，当前不发起任何网络调用。
    """

    key = "remote_api"
    backend_kind = "remote_api"

    def __init__(
        self,
        endpoint: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._endpoint = _env_first(endpoint, "TOOLKIT_VOICE_BASE_URL") or _env_first(endpoint, "VOICE_BASE_URL")
        self._model = _env_first(model, "TOOLKIT_VOICE_MODEL") or _env_first(model, "VOICE_MODEL")
        self._api_key = _env_first(api_key, "TOOLKIT_VOICE_API_KEY") or _env_first(api_key, "VOICE_API_KEY")
        self._timeout = timeout

    def ping(self) -> bool:
        return bool(self._endpoint)

    @property
    def model(self) -> str | None:
        return self._model

    def synthesize(self, request: SpeechRequest, output_dir: str | Path) -> SpeechResult:
        errors = request.validate()
        if errors:
            return self._validation_failure(request, errors)
        if not self.ping():
            return SpeechResult(
                backend_key=self.key,
                backend_kind=self.backend_kind,
                success=False,
                output_format=request.output_format,
                warnings=["远程语音合成 / 克隆端点未配置；未发起请求、未产出素材"],
                meta={"reachable": False, "audio_produced": False},
            )
        if not request.text.strip():
            return SpeechResult(
                backend_key=self.key,
                backend_kind=self.backend_kind,
                success=False,
                output_format=request.output_format,
                warnings=["远程语音合成需要文本；当前未提供，未发起请求"],
                meta={"reachable": True, "audio_produced": False},
            )
        return SpeechResult(
            backend_key=self.key,
            backend_kind=self.backend_kind,
            success=False,
            output_format=request.output_format,
            warnings=["远程语音合成 / 克隆请求与素材落盘尚未接入；当前仅保留请求规格"],
            meta={"reachable": True, "audio_produced": False, "model": self._model},
        )
