"""视觉规格与 QA 度量子模块（对照 PixelCore 方法论的离线规范层）。

- :mod:`galgame_toolkit.visual.spec`：六族要素与帧规格数据模型
- :mod:`galgame_toolkit.visual.checks`：QA 通道注册表、阈值口径与离线度量
"""

from .checks import (
    FAMILY_VIEWS,
    QA_VIEWS,
    BODY_MOVE_PX_MIN,
    BODY_PX_MIN,
    CheckReport,
    CheckResult,
    ISOLATED_PIXEL_SHARE_MAX,
    LARGE_MASS_SHARE,
    LAMP_EMISSIVE_MAX,
    LAMP_EMISSIVE_MIN,
    MATERIAL_ROWS_MAX,
    MIN_MARK_PX,
    PALETTE_COLORS_MAX,
    REAR_PLANE_SHARE_MIN,
    SKY_PLAY_PLANE_SHARE_MAX,
    TICK_SECONDS,
    check_isolated_pixels,
    check_palette_budget,
    frames_reproducible,
    isolated_pixel_share,
    palette_within_budget,
    unique_color_count,
)
from .spec import (
    DELIVERABLE_KINDS,
    FORM_KINDS,
    LIGHT_KINDS,
    FormSpec,
    FrameSpec,
    LightSpec,
    MaterialSpec,
    MotionSpec,
    PlaneSpec,
    ShapeSpec,
)

__all__ = [
    # 规格模型
    "DELIVERABLE_KINDS",
    "FORM_KINDS",
    "LIGHT_KINDS",
    "FormSpec",
    "FrameSpec",
    "LightSpec",
    "MaterialSpec",
    "MotionSpec",
    "PlaneSpec",
    "ShapeSpec",
    # QA 与度量
    "FAMILY_VIEWS",
    "QA_VIEWS",
    "BODY_MOVE_PX_MIN",
    "BODY_PX_MIN",
    "CheckReport",
    "CheckResult",
    "ISOLATED_PIXEL_SHARE_MAX",
    "LARGE_MASS_SHARE",
    "LAMP_EMISSIVE_MAX",
    "LAMP_EMISSIVE_MIN",
    "MATERIAL_ROWS_MAX",
    "MIN_MARK_PX",
    "PALETTE_COLORS_MAX",
    "REAR_PLANE_SHARE_MIN",
    "SKY_PLAY_PLANE_SHARE_MAX",
    "TICK_SECONDS",
    "check_isolated_pixels",
    "check_palette_budget",
    "frames_reproducible",
    "isolated_pixel_share",
    "palette_within_budget",
    "unique_color_count",
]
