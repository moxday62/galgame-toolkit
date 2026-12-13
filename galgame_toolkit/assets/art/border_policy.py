"""边框、杂边与裁切风险策略。

当前模块只做规则判定和报告，不直接处理像素；真实抠图后端接入后，
可以根据这里的结论决定是否裁边、保留边缘或标记人工复查。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .spec import BorderCleaningRule, CharacterArtSpec, CropFrame


@dataclass
class BorderReport:
    suspicious_borders: list[str] = field(default_factory=list)
    body_risk_regions: list[str] = field(default_factory=list)
    crop_frame: dict[str, float] = field(default_factory=dict)
    recommended_action: str = "inspect"
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "suspicious_borders": self.suspicious_borders,
            "body_risk_regions": self.body_risk_regions,
            "crop_frame": self.crop_frame,
            "recommended_action": self.recommended_action,
            "warnings": self.warnings,
        }


class BorderPolicy:
    """根据角色规格判断边框清理策略。

    核心原则：先让模型判断主体，再按安全裁切框裁剪；
    边框可疑但身体区域可能受影响时，优先保留主体，不自动强裁。
    """

    def evaluate(self, spec: CharacterArtSpec) -> BorderReport:
        report = BorderReport()
        report.crop_frame = {
            "left": spec.crop_frame.left,
            "top": spec.crop_frame.top,
            "right": spec.crop_frame.right,
            "bottom": spec.crop_frame.bottom,
        }

        rule = spec.border_rule
        if rule.detect_color_border:
            report.suspicious_borders.append("color_border")
        if rule.detect_line_border:
            report.suspicious_borders.append("line_border")
        if rule.detect_shadow_halo:
            report.suspicious_borders.append("shadow_halo")

        if spec.body_range in {"full_body", "thigh_up"}:
            report.body_risk_regions.append("legs")
        if spec.pose in {"sitting", "crossed_legs"}:
            report.body_risk_regions.append("crossed_limbs")

        crop_errors = spec.crop_frame.validate()
        report.warnings.extend(crop_errors)

        if rule.strategy == "trim" and not spec.crop_frame.preserve_body:
            report.recommended_action = "trim_border"
        elif report.body_risk_regions:
            report.recommended_action = "mask_and_inspect"
            report.warnings.append("身体关键区域存在被误删风险，需检查蒙版")
        else:
            report.recommended_action = "trim_safe_edges"

        return report

    def should_trim_border(self, report: BorderReport) -> bool:
        return report.recommended_action in {"trim_border", "trim_safe_edges"}

    def should_keep_body_margin(self, report: BorderReport) -> bool:
        return bool(report.body_risk_regions)
