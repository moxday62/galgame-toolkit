"""角色绑定与可动描述模块。

包级导出采用惰性加载：首次访问某个符号时才导入对应子模块，避免只用到
部件数据模型（`parts`）或绑定工程仓库（`repository`）时被动拉起播放器、
姿态求值、参考流水线与 kit 校验等全部子模块。既有 `from galgame_toolkit.rig import ...`
导入路径保持不变。
"""

from __future__ import annotations

import importlib
from typing import Any

_PREFIX = "galgame_toolkit.rig."

# 符号 -> (来源子模块, 属性名)。
_LAZY: dict[str, tuple[str, str]] = {
    # extract
    "PartExtractSpec": ("extract", "PartExtractSpec"),
    "RigExtractConfig": ("extract", "RigExtractConfig"),
    "extract_project": ("extract", "extract_project"),
    "manifest_to_rig": ("extract", "manifest_to_rig"),
    "rig_to_manifest": ("extract", "rig_to_manifest"),
    "save_rig_manifest": ("extract", "save_rig_manifest"),
    # asset_pipeline
    "HeaddressEarsRule": ("asset_pipeline", "HeaddressEarsRule"),
    "LayerSpec": ("asset_pipeline", "LayerSpec"),
    "ReferenceRigConfig": ("asset_pipeline", "ReferenceRigConfig"),
    "build_reference_rig": ("asset_pipeline", "build_reference_rig"),
    "compute_anchors": ("asset_pipeline", "compute_anchors"),
    "default_reference_layers": ("asset_pipeline", "default_reference_layers"),
    "split_ahoge_pinched": ("asset_pipeline", "split_ahoge_pinched"),
    "split_headdress_ears": ("asset_pipeline", "split_headdress_ears"),
    # expressions
    "EXPRESSION_PRESETS": ("expressions", "EXPRESSION_PRESETS"),
    "SPRING_PRESETS": ("expressions", "SPRING_PRESETS"),
    "expression_preset_ids": ("expressions", "expression_preset_ids"),
    "expression_to_state": ("expressions", "expression_to_state"),
    "get_expression_spec": ("expressions", "get_expression_spec"),
    # face
    "ExpressionPreset": ("face", "ExpressionPreset"),
    "FaceMotionState": ("face", "FaceMotionState"),
    # life_motion
    "idle_drift": ("life_motion", "idle_drift"),
    "spring_impulses": ("life_motion", "spring_impulses"),
    "spring_targets": ("life_motion", "spring_targets"),
    "thinking_drift": ("life_motion", "thinking_drift"),
    # motion
    "MotionClip": ("motion", "MotionClip"),
    "MotionKeyframe": ("motion", "MotionKeyframe"),
    # motion_presets
    "LOOP_MOTIONS": ("motion_presets", "LOOP_MOTIONS"),
    "MOTION_DURATION": ("motion_presets", "MOTION_DURATION"),
    "MOTION_IDS": ("motion_presets", "MOTION_IDS"),
    "breeze_spring_targets": ("motion_presets", "breeze_spring_targets"),
    "motion_targets": ("motion_presets", "motion_targets"),
    # parts
    "CharacterRig": ("parts", "CharacterRig"),
    "RigMesh": ("parts", "RigMesh"),
    "RigPart": ("parts", "RigPart"),
    # physics
    "RigSpringSet": ("physics", "RigSpringSet"),
    "Spring1D": ("physics", "Spring1D"),
    # player
    "MotionPlayer": ("player", "MotionPlayer"),
    "PlayerState": ("player", "PlayerState"),
    # pose
    "PartPose": ("pose", "PartPose"),
    "SkeletonEvaluator": ("pose", "SkeletonEvaluator"),
    # repository
    "RigProjectRepository": ("repository", "RigProjectRepository"),
    # state
    "BlinkController": ("state", "BlinkController"),
    "RigRuntimeState": ("state", "RigRuntimeState"),
    # kit
    "BOX_H_STEP_MAX": ("kit", "BOX_H_STEP_MAX"),
    "BOX_W_STEP_MAX": ("kit", "BOX_W_STEP_MAX"),
    "BODY_PX_MIN": ("kit", "BODY_PX_MIN"),
    "CONTACT_WIDTH_BIPED": ("kit", "CONTACT_WIDTH_BIPED"),
    "EYE_STEP_MAX": ("kit", "EYE_STEP_MAX"),
    "FACE_PX_MIN": ("kit", "FACE_PX_MIN"),
    "HEAD_SHARE_MIN": ("kit", "HEAD_SHARE_MIN"),
    "IDLE_STILL_MAX": ("kit", "IDLE_STILL_MAX"),
    "ContactShadowSpec": ("kit", "ContactShadowSpec"),
    "GaitSpec": ("kit", "GaitSpec"),
    "NoPopReport": ("kit", "NoPopReport"),
    "PoseFrame": ("kit", "PoseFrame"),
    "STANDARD_VIEW_SETS": ("kit", "STANDARD_VIEW_SETS"),
    "ViewSpec": ("kit", "ViewSpec"),
    "check_figure_size": ("kit", "check_figure_size"),
    "check_loop_seam": ("kit", "check_loop_seam"),
    "check_no_pop": ("kit", "check_no_pop"),
    "standard_views": ("kit", "standard_views"),
    "validate_gait": ("kit", "validate_gait"),
}

__all__ = [
    "CharacterRig",
    "RigPart",
    "RigMesh",
    "FaceMotionState",
    "ExpressionPreset",
    "MotionClip",
    "MotionKeyframe",
    "PartPose",
    "SkeletonEvaluator",
    "MotionPlayer",
    "PlayerState",
    "RigProjectRepository",
    "Spring1D",
    "RigSpringSet",
    "RigRuntimeState",
    "BlinkController",
    "PartExtractSpec",
    "RigExtractConfig",
    "extract_project",
    "manifest_to_rig",
    "rig_to_manifest",
    "save_rig_manifest",
    "HeaddressEarsRule",
    "LayerSpec",
    "ReferenceRigConfig",
    "build_reference_rig",
    "compute_anchors",
    "default_reference_layers",
    "split_ahoge_pinched",
    "split_headdress_ears",
    "EXPRESSION_PRESETS",
    "SPRING_PRESETS",
    "expression_preset_ids",
    "expression_to_state",
    "get_expression_spec",
    "MOTION_IDS",
    "LOOP_MOTIONS",
    "MOTION_DURATION",
    "breeze_spring_targets",
    "motion_targets",
    "idle_drift",
    "thinking_drift",
    "spring_targets",
    "spring_impulses",
    "ContactShadowSpec",
    "GaitSpec",
    "NoPopReport",
    "PoseFrame",
    "ViewSpec",
    "STANDARD_VIEW_SETS",
    "BODY_PX_MIN",
    "FACE_PX_MIN",
    "HEAD_SHARE_MIN",
    "CONTACT_WIDTH_BIPED",
    "BOX_W_STEP_MAX",
    "BOX_H_STEP_MAX",
    "EYE_STEP_MAX",
    "IDLE_STILL_MAX",
    "check_figure_size",
    "check_loop_seam",
    "check_no_pop",
    "standard_views",
    "validate_gait",
]


def __getattr__(name: str) -> Any:
    """PEP 562 惰性加载绑定子模块符号。"""

    lazy = _LAZY.get(name)
    if lazy is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    submodule, attr = lazy
    value = getattr(importlib.import_module(_PREFIX + submodule), attr)
    globals()[name] = value
    return value
