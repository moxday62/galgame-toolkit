"""角色绑定与可动描述模块。"""

from .extract import PartExtractSpec, RigExtractConfig, extract_project, manifest_to_rig, rig_to_manifest, save_rig_manifest
from .asset_pipeline import (
    HeaddressEarsRule,
    LayerSpec,
    ReferenceRigConfig,
    build_reference_rig,
    compute_anchors,
    default_reference_layers,
    split_ahoge_pinched,
    split_headdress_ears,
)
from .expressions import (
    EXPRESSION_PRESETS,
    SPRING_PRESETS,
    expression_preset_ids,
    expression_to_state,
    get_expression_spec,
)
from .face import ExpressionPreset, FaceMotionState
from .life_motion import idle_drift, spring_impulses, spring_targets, thinking_drift
from .motion import MotionClip, MotionKeyframe
from .motion_presets import LOOP_MOTIONS, MOTION_DURATION, MOTION_IDS, breeze_spring_targets, motion_targets
from .parts import CharacterRig, RigMesh, RigPart
from .physics import RigSpringSet, Spring1D
from .player import MotionPlayer, PlayerState
from .pose import PartPose, SkeletonEvaluator
from .repository import RigProjectRepository
from .state import BlinkController, RigRuntimeState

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
]
