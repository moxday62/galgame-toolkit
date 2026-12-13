"""视觉 QA 通道、阈值口径与离线度量（对照 PixelCore ``references/checks.md``）。

本模块沉淀两类离线可跑的东西：

1. **QA 通道注册表**：把 PixelCore 的多 pass 视图（albedo / normal / depth /
   light / occluder 等）登记为契约，每通道标注所属要素族与对应检查项；
2. **阈值口径与纯图像度量**：孤立像素占比、调色板色数等可在已有分层图上
   直接计算的指标，以及确定性回放（同 seed / 同 t 同字节）的校验辅助。

阈值来自 PixelCore 的硬性规则（SKILL.md "Laws" 与 CHANGELOG 上限），属于
参考口径；工程层可按题材覆盖。本模块不做 WebGL2 渲染，也不内置着色器。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# 阈值口径（来源：PixelCore 规则上限，工程可覆盖）
# ---------------------------------------------------------------------------

#: 孤立像素占比上限：星星/火花/高光之外的游离点应低于帧面积 1%。
ISOLATED_PIXEL_SHARE_MAX = 0.01

#: 最小可辨识标记尺寸（px）：小于该尺寸的笔触/点应合并或放大。
MIN_MARK_PX = 2

#: 大体积占帧面积下限：超过该占比的质量块在 light 视图必须有亮面与暗面。
LARGE_MASS_SHARE = 0.025

#: 可运动层后方平面占帧面积下限：被压平面至少占这么多，避免悬浮感。
REAR_PLANE_SHARE_MIN = 0.08

#: 天空 + 可运动层合计占帧面积上限。
SKY_PLAY_PLANE_SHARE_MAX = 0.85

#: 近平面占帧面积区间（剪影层用 2~3 调，不做实刻形体）。
NEAR_PLANE_SHARE_MIN = 0.10
NEAR_PLANE_SHARE_MAX = 0.20

#: 灯体自发光亮度区间（0~255）。
LAMP_EMISSIVE_MIN = 90
LAMP_EMISSIVE_MAX = 130

#: 材质行上限 / 调色板色数上限（超限 PixelCore 页面加载即抛错）。
MATERIAL_ROWS_MAX = 32
PALETTE_COLORS_MAX = 256

#: 固定 tick 时长（秒）：60 fps 逻辑节拍，运动按整像素、保相位。
TICK_SECONDS = 1.0 / 60.0

#: 角色身体在本帧尺寸下限（px）；动作/移动位移下限（px）。
BODY_PX_MIN = 14
BODY_MOVE_PX_MIN = 2

# ---------------------------------------------------------------------------
# QA 通道注册表：通道名 -> 所属要素族、用途、对应检查项
# ---------------------------------------------------------------------------

QA_VIEWS: dict[str, dict[str, Any]] = {
    "final": {
        "family": "frame",
        "purpose": "最终合成帧，按交付尺寸与 4× 放大后先看整体",
        "checks": ["明度顺序", "大质量块布局", "无规则重复轮廓"],
    },
    "prelut": {
        "family": "frame",
        "purpose": "查表前的明度判定，避免把色带误判成明暗",
        "checks": ["无级色带/环", "眯眼明度顺序"],
    },
    "albedo": {
        "family": "material",
        "purpose": "反照率通道：平中调，不允许画上去的光",
        "checks": ["无画上去的光影", "区域材质可读"],
    },
    "normal": {
        "family": "form",
        "purpose": "法线通道：脱离颜色仍可读表面朝向",
        "checks": ["大体积有亮面/暗面", "表面朝向连续"],
    },
    "depth": {
        "family": "plane",
        "purpose": "深度通道：区分清晰的深度带",
        "checks": ["分层带可读", "视差/雾占比成立"],
    },
    "emissive": {
        "family": "light",
        "purpose": "自发光体：每个发光体必须照亮某物",
        "checks": ["灯体亮度在区间内", "发光体有落点"],
    },
    "light": {
        "family": "light",
        "purpose": "光照结构通道：单独呈现光影结构",
        "checks": ["无环带", "投影/接触阴影成立"],
    },
    "occluder": {
        "family": "form",
        "purpose": "遮挡体通道：记录压在后方平面上的遮挡关系",
        "checks": ["遮挡落点正确", "接触阴影贴合"],
    },
    "material": {
        "family": "material",
        "purpose": "材质响应通道：接收/光泽/反射/透光响应",
        "checks": ["响应区分清晰", "无重复贴图冲压"],
    },
    "shadow": {
        "family": "light",
        "purpose": "投影算子通道",
        "checks": ["投影方向与主光一致"],
    },
    "occlusion": {
        "family": "light",
        "purpose": "环境遮挡/接触阴影通道",
        "checks": ["物体相接处压暗"],
    },
    "fog": {
        "family": "plane",
        "purpose": "雾通道：每平面的雾占比",
        "checks": ["深度越远雾越重"],
    },
    "bloom": {
        "family": "light",
        "purpose": "辉光通道：仅高亮溢出",
        "checks": ["辉光不泛白"],
    },
}

#: 要素族 -> 该族应登记的 QA 通道。
FAMILY_VIEWS: dict[str, tuple[str, ...]] = {
    "plane": ("depth", "fog"),
    "form": ("normal", "occluder"),
    "material": ("albedo", "material"),
    "light": ("emissive", "light", "shadow", "occlusion", "bloom"),
    "frame": ("final", "prelut"),
}


@dataclass(frozen=True)
class CheckResult:
    """单项检查结果。"""

    item: str
    passed: bool
    detail: str = ""
    severity: str = "error"


@dataclass(frozen=True)
class CheckReport:
    """一组检查的汇总：任一 error 级别未通过则整体不通过。"""

    checks: tuple[CheckResult, ...] = field(default_factory=tuple)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks if c.severity == "error")

    @property
    def failures(self) -> tuple[CheckResult, ...]:
        return tuple(c for c in self.checks if not c.passed)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "failures": [
                {"item": c.item, "detail": c.detail, "severity": c.severity}
                for c in self.failures
            ],
        }


# ---------------------------------------------------------------------------
# 纯图像度量（可选依赖 numpy / Pillow；缺失时抛清晰错误）
# ---------------------------------------------------------------------------


def _require_numpy():
    try:
        import numpy as np  # type: ignore
    except ImportError as exc:  # pragma: no cover - 依赖缺失分支
        raise ImportError(
            "图像度量需要 numpy（安装 image extra: pip install numpy Pillow）"
        ) from exc
    return np


def unique_color_count(rgb: Any) -> int:
    """统计去重颜色数；输入为 H×W×3（RGB）或 H×W×4（RGBA）类数组。

    去重键保留全部通道（RGBA 连 alpha 一并计入颜色），reshape 通道数与切片
    通道数保持一致，避免取 3 通道却按 4 通道重排导致的形状错误。
    """

    np = _require_numpy()
    arr = np.asarray(rgb)
    if arr.ndim != 3 or arr.shape[2] < 3:
        raise ValueError(f"期望 H×W×3 或 H×W×4 图像，得到 shape={arr.shape}")
    pixels = arr.reshape(-1, arr.shape[2])
    return int(np.unique(pixels, axis=0).shape[0])


def isolated_pixel_share(rgb: Any) -> float:
    """孤立像素占比：与四邻域颜色都不同的内部像素数 / 内部可判定像素数。

    边界像素外侧无邻域，既不纳入分子，也不纳入分母，避免边框把占比摊薄。
    """

    np = _require_numpy()
    arr = np.asarray(rgb)
    if arr.ndim != 3 or arr.shape[2] < 3:
        raise ValueError(f"期望 H×W×3 或 H×W×4 图像，得到 shape={arr.shape}")
    pix = arr[..., :3]
    h, w, _ = pix.shape
    if h < 3 or w < 3:
        return 0.0

    center = pix[1:-1, 1:-1]
    same = np.zeros(center.shape[:2], dtype=bool)
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        neighbor = pix[1 + dy : h - 1 + dy, 1 + dx : w - 1 + dx]
        same |= np.all(center == neighbor, axis=2)
    isolated = int((~same).sum())
    return isolated / float((h - 2) * (w - 2))


def palette_within_budget(colors: int, budget: int = PALETTE_COLORS_MAX) -> bool:
    """调色板色数是否在预算内。"""

    return 0 <= colors <= budget


def check_isolated_pixels(img: Any) -> CheckResult:
    """孤立像素占比对照上限给出单项检查结果（度量 → 阈值 → 结论）。"""

    share = isolated_pixel_share(img)
    ok = share <= ISOLATED_PIXEL_SHARE_MAX
    return CheckResult("孤立像素", ok, f"{share:.4f} vs 上限 {ISOLATED_PIXEL_SHARE_MAX}")


def check_palette_budget(img: Any, budget: int = PALETTE_COLORS_MAX) -> CheckResult:
    """调色板色数对照预算给出单项检查结果（度量 → 阈值 → 结论）。"""

    colors = unique_color_count(img)
    ok = palette_within_budget(colors, budget)
    return CheckResult("调色板色数", ok, f"{colors} 色 vs 预算 {budget}")


# ---------------------------------------------------------------------------
# 确定性回放校验
# ---------------------------------------------------------------------------


def frames_reproducible(a: bytes, b: bytes) -> bool:
    """两次采样结果是否字节一致（同 seed / 同 t 应同字节）。"""

    return bytes(a) == bytes(b)
