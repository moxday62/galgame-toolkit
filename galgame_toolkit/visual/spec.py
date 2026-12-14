"""视觉规格六族要素数据模型（离线规范层）。

本模块对照开源项目 PixelCore（``skills/pixelcore/SKILL.md`` 与 ``references/``）
的方法论，把一张画面/角色表拆解时的六个要素族结构化为可序列化的纯 Python
数据模型。它只描述"计划与口径"，不做 WebGL2 实时光照——那部分留在
PixelCore 这类浏览器引擎侧；本工具库保留可对接的规格契约。

六族要素（PixelCore ``PLANES / SHAPES / FORMS / MATERIALS / LIGHT / MOTION``）：

- **Plane（平面）**：一个深度带上的一层，含视差、明度区间、雾占比与细节层级。
- **Shape（形状）**：质量块的轮廓/框选与边缘处理；重复出现的形状走配方变体，
  不做逐像素拷贝。
- **Form（形体）**：flat / plane / round / relief / ridged / facet，附带表面
  朝向（法线）、深度偏移与表面 u/v 坐标。
- **Material（材质）**：明暗斜坡、重复单元及其尺寸/方向、光照响应（接收/光泽/
  透光/反射/自发光/无光照）与投影类型。
- **Light（光照算子）**：主光、补光、灯体、投影/接触阴影、雾、反射、光泽、
  透光、辉光，各算子记录方位、仰角、是否背面、颜色与落点。
- **Motion（运动算子）**：部件 → 算子 → 驱动 → 周期/振幅/循环长度。

角色表改用 ``views / cells / parts / loops`` 代替场景的 ``planes → light``
口径（PixelCore ``VIEWS, CELLS, PARTS, LOOPS``）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

# 形体种类（PixelCore FORM: flat | plane | round | relief, + ridged or facet）
FORM_KINDS = ("flat", "plane", "round", "relief", "ridged", "facet")

# 光照算子种类（PixelCore LIGHT 行：key/fill/lamp/cast/contact/air/reflections/...）
LIGHT_KINDS = (
    "key",
    "fill",
    "lamp",
    "cast",
    "contact",
    "haze",
    "reflection",
    "gloss",
    "light_through",
    "bloom",
)

# 交付物种类（PixelCore ``--kind``）
DELIVERABLE_KINDS = ("still", "loop", "film", "game", "character", "ui")


def _as_tuple(value: Any, length: int) -> tuple[Any, ...]:
    """把列表/元组规整为定长元组，长度不符时抛 ValueError。"""

    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise ValueError(f"期望长度 {length} 的序列，得到 {value!r}")
    if len(value) != length:
        raise ValueError(f"长度应为 {length}，实际 {len(value)}")
    return tuple(value)


@dataclass(frozen=True)
class PlaneSpec:
    """一个深度平面：视差、明度区间、雾占比与细节层级。"""

    part_id: str
    label: str
    depth_band: float = 0.5
    parallax: float = 0.0
    value_range: tuple[float, float] = (0.0, 1.0)
    haze_share: float = 0.0
    detail_level: str = "medium"
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not 0.0 <= self.depth_band <= 1.0:
            raise ValueError("平面深度带必须在 0~1 之间")
        if not 0.0 <= self.haze_share <= 1.0:
            raise ValueError("雾占比必须在 0~1 之间")
        lo, hi = self.value_range
        if not (0.0 <= lo <= hi <= 1.0):
            raise ValueError("明度区间需满足 0 ≤ 下界 ≤ 上界 ≤ 1")

    def to_dict(self) -> dict[str, Any]:
        return {
            "part_id": self.part_id,
            "label": self.label,
            "depth_band": self.depth_band,
            "parallax": self.parallax,
            "value_range": list(self.value_range),
            "haze_share": self.haze_share,
            "detail_level": self.detail_level,
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PlaneSpec":
        return cls(
            part_id=str(data["part_id"]),
            label=str(data.get("label", data["part_id"])),
            depth_band=float(data.get("depth_band", 0.5)),
            parallax=float(data.get("parallax", 0.0)),
            value_range=_as_tuple(data.get("value_range", [0.0, 1.0]), 2),
            haze_share=float(data.get("haze_share", 0.0)),
            detail_level=str(data.get("detail_level", "medium")),
            meta=dict(data.get("meta", {})),
        )


@dataclass(frozen=True)
class ShapeSpec:
    """质量块轮廓：掩码来源与边缘处理。"""

    mask_source: str
    edge: str = "hard"
    repeats_as_recipe: bool = True
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mask_source": self.mask_source,
            "edge": self.edge,
            "repeats_as_recipe": self.repeats_as_recipe,
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ShapeSpec":
        return cls(
            mask_source=str(data["mask_source"]),
            edge=str(data.get("edge", "hard")),
            repeats_as_recipe=bool(data.get("repeats_as_recipe", True)),
            meta=dict(data.get("meta", {})),
        )


@dataclass(frozen=True)
class FormSpec:
    """形体：种类、表面朝向法线、深度偏移与 u/v 表面坐标。"""

    kind: str
    normal: tuple[float, float, float] = (0.0, 0.0, 1.0)
    depth_offset: float = 0.0
    uv: tuple[float, float] = (0.0, 0.0)
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.kind not in FORM_KINDS:
            raise ValueError(f"未知形体种类 {self.kind!r}，合法值：{FORM_KINDS}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "normal": list(self.normal),
            "depth_offset": self.depth_offset,
            "uv": list(self.uv),
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FormSpec":
        return cls(
            kind=str(data["kind"]),
            normal=_as_tuple(data.get("normal", [0.0, 0.0, 1.0]), 3),
            depth_offset=float(data.get("depth_offset", 0.0)),
            uv=_as_tuple(data.get("uv", [0.0, 0.0]), 2),
            meta=dict(data.get("meta", {})),
        )


@dataclass(frozen=True)
class MaterialSpec:
    """材质：明暗斜坡、重复单元与光照响应、投影类型。"""

    ramp: list[int]
    repeat_unit: str = ""
    direction: str = "none"
    receive: float = 1.0
    gloss: float = 0.0
    light_through: bool = False
    reflect: float = 0.0
    unlit: bool = False
    cast: str = "none"
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name, value in (("receive", self.receive), ("gloss", self.gloss), ("reflect", self.reflect)):
            if not 0.0 <= float(value) <= 1.0:
                raise ValueError(f"材质光照响应 {name} 必须在 0~1 之间")
        if any(not 0 <= int(level) <= 255 for level in self.ramp):
            raise ValueError("材质明暗斜坡灰度必须在 0~255 之间")

    def to_dict(self) -> dict[str, Any]:
        return {
            "ramp": list(self.ramp),
            "repeat_unit": self.repeat_unit,
            "direction": self.direction,
            "receive": self.receive,
            "gloss": self.gloss,
            "light_through": self.light_through,
            "reflect": self.reflect,
            "unlit": self.unlit,
            "cast": self.cast,
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MaterialSpec":
        return cls(
            ramp=[int(c) for c in data.get("ramp", [])],
            repeat_unit=str(data.get("repeat_unit", "")),
            direction=str(data.get("direction", "none")),
            receive=float(data.get("receive", 1.0)),
            gloss=float(data.get("gloss", 0.0)),
            light_through=bool(data.get("light_through", False)),
            reflect=float(data.get("reflect", 0.0)),
            unlit=bool(data.get("unlit", False)),
            cast=str(data.get("cast", "none")),
            meta=dict(data.get("meta", {})),
        )


@dataclass(frozen=True)
class LightSpec:
    """光照算子：方位/仰角/背面/颜色/落点。颜色为线性 RGB 0~1。"""

    kind: str
    azimuth: float = 0.0
    elevation: float = 45.0
    behind: bool = False
    color: tuple[float, float, float] = (1.0, 1.0, 1.0)
    lands_on: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.kind not in LIGHT_KINDS:
            raise ValueError(f"未知光照算子 {self.kind!r}，合法值：{LIGHT_KINDS}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "azimuth": self.azimuth,
            "elevation": self.elevation,
            "behind": self.behind,
            "color": list(self.color),
            "lands_on": self.lands_on,
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LightSpec":
        return cls(
            kind=str(data["kind"]),
            azimuth=float(data.get("azimuth", 0.0)),
            elevation=float(data.get("elevation", 45.0)),
            behind=bool(data.get("behind", False)),
            color=_as_tuple(data.get("color", [1.0, 1.0, 1.0]), 3),
            lands_on=str(data.get("lands_on", "")),
            meta=dict(data.get("meta", {})),
        )


@dataclass(frozen=True)
class MotionSpec:
    """运动算子：部件 → 算子 → 驱动 → 周期/振幅/循环长度。"""

    part: str
    operator: str
    driver: str = "time"
    period: float = 1.0
    amplitude: float = 1.0
    loop_length: float = 1.0
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name, value in (("period", self.period), ("amplitude", self.amplitude), ("loop_length", self.loop_length)):
            if value <= 0:
                raise ValueError(f"运动算子 {name} 必须为正数")

    def to_dict(self) -> dict[str, Any]:
        return {
            "part": self.part,
            "operator": self.operator,
            "driver": self.driver,
            "period": self.period,
            "amplitude": self.amplitude,
            "loop_length": self.loop_length,
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MotionSpec":
        return cls(
            part=str(data["part"]),
            operator=str(data["operator"]),
            driver=str(data.get("driver", "time")),
            period=float(data.get("period", 1.0)),
            amplitude=float(data.get("amplitude", 1.0)),
            loop_length=float(data.get("loop_length", 1.0)),
            meta=dict(data.get("meta", {})),
        )


@dataclass(frozen=True)
class FrameSpec:
    """一帧/一张角色表的完整规格（PixelCore 决策行 FRAME…FORMAT）。

    场景类交付物用 ``planes`` 与 ``lights``；角色表改用
    ``views / cells / parts / loops``。两类口径可并存但语义按交付物种类取。
    """

    deliverable: str
    frame: str = ""
    opening_view: str = ""
    input_authority: str = ""
    planes: list[PlaneSpec] = field(default_factory=list)
    shapes: list[ShapeSpec] = field(default_factory=list)
    forms: list[FormSpec] = field(default_factory=list)
    materials: list[MaterialSpec] = field(default_factory=list)
    lights: list[LightSpec] = field(default_factory=list)
    motions: list[MotionSpec] = field(default_factory=list)
    palette: list[int] = field(default_factory=list)
    format: str = ""
    # 角色表口径
    views: list[str] = field(default_factory=list)
    cells: list[str] = field(default_factory=list)
    parts: list[str] = field(default_factory=list)
    loops: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.deliverable not in DELIVERABLE_KINDS:
            raise ValueError(
                f"未知交付物种类 {self.deliverable!r}，合法值：{DELIVERABLE_KINDS}"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "deliverable": self.deliverable,
            "frame": self.frame,
            "opening_view": self.opening_view,
            "input_authority": self.input_authority,
            "planes": [p.to_dict() for p in self.planes],
            "shapes": [s.to_dict() for s in self.shapes],
            "forms": [f.to_dict() for f in self.forms],
            "materials": [m.to_dict() for m in self.materials],
            "lights": [l.to_dict() for l in self.lights],
            "motions": [m.to_dict() for m in self.motions],
            "palette": list(self.palette),
            "format": self.format,
            "views": list(self.views),
            "cells": list(self.cells),
            "parts": list(self.parts),
            "loops": list(self.loops),
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FrameSpec":
        return cls(
            deliverable=str(data["deliverable"]),
            frame=str(data.get("frame", "")),
            opening_view=str(data.get("opening_view", "")),
            input_authority=str(data.get("input_authority", "")),
            planes=[PlaneSpec.from_dict(p) for p in data.get("planes", [])],
            shapes=[ShapeSpec.from_dict(s) for s in data.get("shapes", [])],
            forms=[FormSpec.from_dict(f) for f in data.get("forms", [])],
            materials=[MaterialSpec.from_dict(m) for m in data.get("materials", [])],
            lights=[LightSpec.from_dict(l) for l in data.get("lights", [])],
            motions=[MotionSpec.from_dict(m) for m in data.get("motions", [])],
            palette=[int(c) for c in data.get("palette", [])],
            format=str(data.get("format", "")),
            views=list(data.get("views", [])),
            cells=list(data.get("cells", [])),
            parts=list(data.get("parts", [])),
            loops=list(data.get("loops", [])),
            meta=dict(data.get("meta", {})),
        )
