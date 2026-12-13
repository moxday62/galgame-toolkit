"""脚本资源引用与 Manifest 登记项的一致性检查。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..assets.registry import ResourceBundle
from ..render.asset_probe import AssetProbe
from .resource_report import ScriptResourceCollector


@dataclass
class ResourceConsistencyIssue:
    """单条资源一致性问题。"""

    kind: str
    category: str
    asset_id: str
    message: str
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "category": self.category,
            "asset_id": self.asset_id,
            "message": self.message,
            "detail": self.detail,
        }


@dataclass
class ResourceConsistencyReport:
    """脚本与资源包交叉检查结果。"""

    missing_registration: list[ResourceConsistencyIssue] = field(default_factory=list)
    unused_manifest: list[ResourceConsistencyIssue] = field(default_factory=list)
    missing_files: list[ResourceConsistencyIssue] = field(default_factory=list)
    unsupported_extensions: list[ResourceConsistencyIssue] = field(default_factory=list)
    invalid_images: list[ResourceConsistencyIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.missing_registration and not self.missing_files and not self.invalid_images

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "missing_registration": [issue.to_dict() for issue in self.missing_registration],
            "unused_manifest": [issue.to_dict() for issue in self.unused_manifest],
            "missing_files": [issue.to_dict() for issue in self.missing_files],
            "unsupported_extensions": [issue.to_dict() for issue in self.unsupported_extensions],
            "invalid_images": [issue.to_dict() for issue in self.invalid_images],
        }


class ResourceConsistencyChecker:
    """对比脚本引用、Manifest 登记和本地素材文件。

    分类口径：
    - `missing_registration`：脚本引用了角色/背景/CG/UI/音频，但 Manifest 未登记；
    - `unused_manifest`：Manifest 已登记，但当前脚本没有引用；
    - `missing_files`：已登记素材在本地文件系统中不存在；
    - `unsupported_extensions`：登记路径使用了不支持的扩展名；
    - `invalid_images`：PNG 头或尺寸校验不通过。
    """

    CATEGORIES = ("characters", "backgrounds", "cg", "ui", "audio")

    def check(
        self,
        script: Any,
        bundle: ResourceBundle,
        include_unused: bool = True,
    ) -> ResourceConsistencyReport:
        report = ResourceConsistencyReport()
        resource_report = ScriptResourceCollector().collect(script)

        referenced = self._referenced_ids(resource_report)
        registered = {
            "characters": set(bundle.characters.all().keys()),
            "backgrounds": set(bundle.backgrounds.all().keys()),
            "cg": set(bundle.cg.all().keys()),
            "ui": set(bundle.ui.all().keys()),
            "audio": set(bundle.audio.all().keys()),
        }

        for category in self.CATEGORIES:
            for asset_id in sorted(referenced[category] - registered[category]):
                report.missing_registration.append(
                    ResourceConsistencyIssue(
                        kind="missing_registration",
                        category=category,
                        asset_id=asset_id,
                        message=f"脚本引用了 {category} `{asset_id}`，但 Manifest 未登记",
                    )
                )
            if include_unused:
                for asset_id in sorted(registered[category] - referenced[category]):
                    report.unused_manifest.append(
                        ResourceConsistencyIssue(
                            kind="unused_manifest",
                            category=category,
                            asset_id=asset_id,
                            message=f"Manifest 登记了 {category} `{asset_id}`，但当前脚本未引用",
                        )
                    )

        self._merge_probe_report(AssetProbe(bundle).scan(), report)
        return report

    @staticmethod
    def _referenced_ids(report: Any) -> dict[str, set[str]]:
        return {
            "characters": {item.get("character_id") for item in report.characters if item.get("character_id")},
            "backgrounds": set(report.backgrounds),
            "cg": set(report.cg),
            "ui": set(report.ui_references),
            "audio": set(report.audio),
        }

    @staticmethod
    def _merge_probe_report(probe: Any, report: ResourceConsistencyReport) -> None:
        for label in probe.missing_images:
            category, asset_id = _split_probe_label(label)
            report.missing_files.append(
                ResourceConsistencyIssue(
                    kind="missing_files",
                    category=category,
                    asset_id=asset_id,
                    message=f"已登记素材 `{label}` 在本地文件系统中不存在",
                )
            )
        for label in probe.unsupported_extensions:
            category, asset_id = _split_probe_label(label)
            report.unsupported_extensions.append(
                ResourceConsistencyIssue(
                    kind="unsupported_extensions",
                    category=category,
                    asset_id=asset_id,
                    message=f"素材 `{label}` 使用了不支持的扩展名",
                )
            )
        for label in probe.invalid_images:
            category, asset_id = _split_probe_label(label)
            report.invalid_images.append(
                ResourceConsistencyIssue(
                    kind="invalid_images",
                    category=category,
                    asset_id=asset_id,
                    message=f"素材 `{label}` 图片内容校验不通过",
                )
            )


def _split_probe_label(label: str) -> tuple[str, str]:
        # 素材探测的部分背景/音频标签不带前缀；无冒号时按原始标签归类。
        if ":" not in label:
            return "backgrounds", label
        category, asset_id = label.split(":", 1)
        if category == "backgrounds":
            return "backgrounds", asset_id
        if category == "cg":
            return "cg", asset_id
        if category == "ui":
            return "ui", asset_id
        if category == "audio":
            return "audio", asset_id
        # 角色素材标签形如 `luna:smile`、`luna:rig:head`；第一列为角色 ID。
        return "characters", category
