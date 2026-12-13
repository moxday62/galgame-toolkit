"""抠图后端注册表。

参与方式先分为两条主途径：
- unattended: 无人工参与，自动后端完成背景分割；
  包含本地 ComfyUI、本地 rembg、在线 API/大模型辅助标注。自动结果默认只作为初稿，
  仍由管线标记复查风险，不承诺清除压在人物身上的水印或 Logo。
- attended: 有人工参与，人工提供/修正蒙版，或在自动初稿上做局部擦除、Inpaint 修补；
  包含人工蒙版导入。
- null: 空后端，只输出风险报告，不参与像素处理。

注册表只选择后端和描述能力，不把剧情层绑定到某个分割模型。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .matting import ComfyUIBackend, LargeModelMattingBackend, MattingBackend, MattingResult, NullMattingBackend, RembgBackend


@dataclass(frozen=True)
class MattingBackendProfile:
    """后端能力说明。"""

    key: str
    route: str
    participation: str
    label: str
    requires_local_model: bool
    network: str
    maturity: str
    notes: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "route": self.route,
            "participation": self.participation,
            "label": self.label,
            "requires_local_model": self.requires_local_model,
            "network": self.network,
            "maturity": self.maturity,
            "notes": self.notes,
        }


class OnlineApiBackend(LargeModelMattingBackend):
    """在线抠图 API / 大模型自主抠图占位后端。

    真实接入时在这里调用远程视觉模型或分割 API；当前只标记该途径已预留，
    不假装本机离线小模型或人工蒙版已经完成像素处理。
    """

    key = "online_api"

    def __init__(self, endpoint: str | None = None, model: str | None = None, timeout: float = 10.0) -> None:
        super().__init__(endpoint=endpoint, model=model, timeout=timeout)

    def ping(self) -> bool:
        return bool(self.endpoint)

    def segment(self, image_path: str | Any, spec: Any) -> MattingResult:
        result = super().segment(image_path, spec)
        if not self.endpoint:
            result.warnings = ["在线 API / 大模型自主抠图尚未接入；当前仅输出风险报告"]
        result.meta["pixel_processed"] = False
        return result


class ManualMaskBackend(NullMattingBackend):
    """人工蒙版导入占位后端。"""

    key = "manual_mask"

    def ping(self) -> bool:
        return False

    def segment(self, image_path: str | Any, spec: Any) -> MattingResult:
        result = super().segment(image_path, spec)
        result.warnings = ["人工蒙版尚未接入，当前仅输出风险报告"]
        result.meta["pixel_processed"] = False
        return result


class MattingBackendRegistry:
    """管理可用抠图后端与降级选择。"""

    def __init__(self, online_endpoint: str | None = None, online_model: str | None = None) -> None:
        self._backends: dict[str, MattingBackend] = {}
        self._profiles: dict[str, MattingBackendProfile] = {}

        online_api = OnlineApiBackend(endpoint=online_endpoint, model=online_model)
        manual_mask = ManualMaskBackend()
        manual_mask.ping = lambda: False
        self.register(
            "comfyui",
            ComfyUIBackend(),
            MattingBackendProfile(
                key="comfyui",
                route="local",
                participation="unattended",
                label="本机 ComfyUI 自动抠图工作流",
                requires_local_model=True,
                network="local",
                maturity="interface-ready",
                notes="无人工参与；优先复用本机已安装的分割/背景移除模型，服务未启动时降级到其他后端。",
            ),
        )
        self.register(
            "rembg",
            RembgBackend(),
            MattingBackendProfile(
                key="rembg",
                route="local",
                participation="unattended",
                label="本地 rembg 自动小模型",
                requires_local_model=True,
                network="offline",
                maturity="interface-ready",
                notes="无人工参与；可选依赖，支持 u2net、isnet-anime 等本地模型，模型许可需单独核对。",
            ),
        )
        self.register(
            "online_api",
            online_api,
            MattingBackendProfile(
                key="online_api",
                route="online",
                participation="unattended",
                label="大模型自主抠图 / 在线 API",
                requires_local_model=False,
                network="remote",
                maturity="interface-ready",
                notes="无人工参与；视觉模型自己判断主体并返回前景或蒙版，可接远程视觉模型、分割 API 或调用方大模型标注接口。",
            ),
        )
        self.register(
            "large_model",
            LargeModelMattingBackend(endpoint=online_endpoint, model=online_model),
            MattingBackendProfile(
                key="large_model",
                route="large_model",
                participation="unattended",
                label="大模型自主抠图后端",
                requires_local_model=False,
                network="remote",
                maturity="interface-ready",
                notes="大模型视觉接口抽象；endpoint 未配置时返回不可达与复查标记，真实请求和蒙版落盘由具体实现补齐。",
            ),
        )
        self.register(
            "manual_mask",
            manual_mask,
            MattingBackendProfile(
                key="manual_mask",
                route="manual",
                participation="attended",
                label="人工蒙版导入与修补",
                requires_local_model=False,
                network="offline",
                maturity="placeholder",
                notes="有人工参与；复杂背景、压在人物身上的水印/Logo、发丝/裙边/手臂/腿部风险高时，由人工或外部工具提供蒙版并局部修补。",
            ),
        )
        self.register(
            "null",
            NullMattingBackend(),
            MattingBackendProfile(
                key="null",
                route="null",
                participation="none",
                label="空后端",
                requires_local_model=False,
                network="offline",
                maturity="ready",
                notes="不处理像素，只输出边框、身体区域和复查风险报告。",
            ),
        )

    def register(self, key: str, backend: MattingBackend, profile: MattingBackendProfile) -> None:
        self._backends[key] = backend
        self._profiles[key] = profile

    def names(self) -> list[str]:
        return list(self._backends.keys())

    def profiles(self) -> list[dict[str, Any]]:
        return [profile.to_dict() for profile in self._profiles.values()]

    def profile(self, key: str) -> MattingBackendProfile | None:
        return self._profiles.get(key)

    def get(self, key: str) -> MattingBackend | None:
        return self._backends.get(key)

    def select(
        self,
        preferred: str | None = None,
        allow_online: bool = True,
        allow_manual: bool = True,
        participation: str | None = None,
    ) -> tuple[MattingBackend, str, list[str]]:
        """按参与方式和优先级选择后端。

        参与方式：
        - ``unattended``：只选无人工参与的自动后端；
        - ``attended``：只选有人工参与的蒙版/修补后端；
        - ``None``：保留原有自动优先、人工兜底顺序。

        默认优先级：指定后端 → local ComfyUI → local rembg → online API → manual mask → null。
        指定后端不可用时自动降级。
        """

        candidates: list[str] = []
        if preferred:
            candidates.append(preferred)
        candidates.extend(["comfyui", "rembg", "large_model"])
        if allow_online:
            candidates.append("online_api")
        if allow_manual:
            candidates.append("manual_mask")
        candidates.append("null")

        notes: list[str] = []
        seen: set[str] = set()
        for key in candidates:
            if key in seen:
                continue
            seen.add(key)
            backend = self._backends.get(key)
            profile = self._profiles.get(key)
            if backend is None or profile is None:
                continue
            if participation and profile.participation != participation:
                notes.append(f"{key}: 不属于 {participation} 途径")
                continue
            if backend.ping():
                notes.append(f"{key}: 可用")
                return backend, key, notes
            notes.append(f"{key}: 不可用")

        return NullMattingBackend(), "null", notes

    def inspect(
        self,
        image_path: str,
        spec: Any,
        preferred: str | None = None,
        allow_online: bool = True,
        allow_manual: bool = True,
        participation: str | None = None,
    ) -> MattingResult:
        backend, key, notes = self.select(
            preferred=preferred,
            allow_online=allow_online,
            allow_manual=allow_manual,
            participation=participation,
        )
        result = backend.segment(image_path, spec)
        result.meta["selection_notes"] = notes
        result.meta["selected_backend"] = key
        selected_profile = self._profiles.get(key)
        result.meta["participation"] = selected_profile.participation if selected_profile else "none"
        return result
