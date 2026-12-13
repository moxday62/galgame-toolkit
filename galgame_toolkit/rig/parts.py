"""角色部件与绑定描述。

这里只保存可独立复用的部件数据和绑定关系，不绑定 Live2D、RuiC、Spine 或具体渲染后端。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RigPart:
    """可动部件。

    例如头部、身体、左眼、右眼、嘴巴、尾巴、发束、袖子。

    ``bbox`` 为归一化包围盒 ``[x0, y0, x1, y1]``（0~1，相对原图画布），
    用于把紧裁剪出的部件贴回原位；``explode_z`` 为分层深度（负值在后、正值在前）；
    ``linked_ids`` 为同组差分层（眼连虹膜/眼睑/睫毛，嘴连张嘴/噘嘴/惊讶）；
    ``grid`` 为形变网格细分 ``(cols, rows)``；``hide_in_list`` 控制差分子层是否在部件列表隐藏。
    """

    part_id: str
    name: str
    part_kind: str
    image_path: str | None = None
    parent_id: str | None = None
    position: tuple[float, float] = (0.0, 0.0)
    size: tuple[float, float] | None = None
    pivot: tuple[float, float] | None = None
    rotation: float = 0.0
    opacity: int = 100
    visible: bool = True
    bounds: tuple[float, float, float, float] | None = None
    bbox: tuple[float, float, float, float] | None = None
    explode_z: float = 0.0
    linked_ids: list[str] = field(default_factory=list)
    hide_in_list: bool = False
    grid: tuple[int, int] = (1, 1)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "part_id": self.part_id,
            "name": self.name,
            "part_kind": self.part_kind,
            "image_path": self.image_path,
            "parent_id": self.parent_id,
            "position": list(self.position),
            "size": list(self.size) if self.size else None,
            "pivot": list(self.pivot) if self.pivot else None,
            "rotation": self.rotation,
            "opacity": self.opacity,
            "visible": self.visible,
            "bounds": list(self.bounds) if self.bounds else None,
            "bbox": list(self.bbox) if self.bbox else None,
            "explode_z": self.explode_z,
            "linked_ids": list(self.linked_ids),
            "hide_in_list": self.hide_in_list,
            "grid": list(self.grid),
            "meta": self.meta,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RigPart":
        grid = data.get("grid", (1, 1))
        if isinstance(grid, (list, tuple)):
            grid = (int(grid[0]), int(grid[1]))
        return cls(
            part_id=data.get("part_id", ""),
            name=data.get("name", ""),
            part_kind=data.get("part_kind", ""),
            image_path=data.get("image_path"),
            parent_id=data.get("parent_id"),
            position=tuple(data.get("position", (0.0, 0.0))),
            size=tuple(data["size"]) if data.get("size") else None,
            pivot=tuple(data["pivot"]) if data.get("pivot") else None,
            rotation=data.get("rotation", 0.0),
            opacity=data.get("opacity", 100),
            visible=data.get("visible", True),
            bounds=tuple(data["bounds"]) if data.get("bounds") else None,
            bbox=tuple(data["bbox"]) if data.get("bbox") else None,
            explode_z=float(data.get("explode_z", 0.0)),
            linked_ids=list(data.get("linked_ids", [])),
            hide_in_list=bool(data.get("hide_in_list", False)),
            grid=grid,
            meta=data.get("meta", {}),
        )


@dataclass
class RigMesh:
    """网格形变区域。

    grid_size 表示网格采样间距；控制点和形变数据由具体后端补齐。
    """

    mesh_id: str
    part_id: str
    grid_size: float = 10.0
    bounds: tuple[float, float, float, float] | None = None
    control_points: list[dict[str, Any]] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mesh_id": self.mesh_id,
            "part_id": self.part_id,
            "grid_size": self.grid_size,
            "bounds": list(self.bounds) if self.bounds else None,
            "control_points": self.control_points,
            "meta": self.meta,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RigMesh":
        return cls(
            mesh_id=data.get("mesh_id", ""),
            part_id=data.get("part_id", ""),
            grid_size=data.get("grid_size", 10.0),
            bounds=tuple(data["bounds"]) if data.get("bounds") else None,
            control_points=data.get("control_points", []),
            meta=data.get("meta", {}),
        )


@dataclass
class CharacterRig:
    """单个角色的绑定工程描述。

    ``canvas_size`` 为原始画布像素尺寸；``anchors`` 为归一化锚点坐标
    （颈/头心/眼/眉/嘴/耳/呆毛/尾根/腰等）；``blush_uv`` 为脸底 UV 空间腮红配置。
    """

    character_id: str
    model_format: str = "static"
    parts: list[RigPart] = field(default_factory=list)
    meshes: list[RigMesh] = field(default_factory=list)
    animations: dict[str, Any] = field(default_factory=dict)
    canvas_size: tuple[int, int] | None = None
    anchors: dict[str, tuple[float, float]] = field(default_factory=dict)
    blush_uv: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)

    def part(self, part_id: str) -> RigPart:
        for item in self.parts:
            if item.part_id == part_id:
                return item
        raise KeyError(f"绑定部件不存在: {part_id}")

    def add_part(self, part: RigPart) -> None:
        self.parts.append(part)

    def add_mesh(self, mesh: RigMesh) -> None:
        self.meshes.append(mesh)

    def part_ids(self) -> list[str]:
        return [part.part_id for part in self.parts]

    def linked_parts(self, part_id: str) -> list[RigPart]:
        """返回指定部件关联的差分层（虹膜/眼睑/睫毛/嘴型等）。"""

        try:
            linked = self.part(part_id).linked_ids
        except KeyError:
            return []
        return [self.part(part_id) for part_id in linked if part_id in self.part_ids()]

    def to_dict(self) -> dict[str, Any]:
        return {
            "character_id": self.character_id,
            "model_format": self.model_format,
            "parts": [part.to_dict() for part in self.parts],
            "meshes": [mesh.to_dict() for mesh in self.meshes],
            "animations": self.animations,
            "canvas_size": list(self.canvas_size) if self.canvas_size else None,
            "anchors": {key: list(value) for key, value in self.anchors.items()},
            "blush_uv": self.blush_uv,
            "meta": self.meta,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CharacterRig":
        raw_anchors = data.get("anchors", {})
        anchors = {key: tuple(value) for key, value in raw_anchors.items()}
        canvas = data.get("canvas_size")
        return cls(
            character_id=data.get("character_id", ""),
            model_format=data.get("model_format", "static"),
            parts=[RigPart.from_dict(part) for part in data.get("parts", [])],
            meshes=[RigMesh.from_dict(mesh) for mesh in data.get("meshes", [])],
            animations=data.get("animations", {}),
            canvas_size=tuple(canvas) if canvas else None,
            anchors=anchors,
            blush_uv=data.get("blush_uv", {}),
            meta=data.get("meta", {}),
        )
