"""绑定工程加载、校验和导出。

格式只做内部通用描述；Live2D、RuiC、Spine 等格式由后续独立后端适配器转换。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .motion import MotionClip
from .parts import CharacterRig, RigMesh, RigPart


class RigProjectRepository:
    """读写角色绑定工程 JSON。"""

    def save(self, rig: CharacterRig, path: str | Path) -> Path:
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(rig.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return output

    def load(self, path: str | Path) -> CharacterRig:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return self.from_dict(data)

    def from_dict(self, data: dict[str, Any]) -> CharacterRig:
        parts = [RigPart.from_dict(part) for part in data.get("parts", [])]
        meshes = [RigMesh.from_dict(mesh) for mesh in data.get("meshes", [])]
        return CharacterRig(
            character_id=data["character_id"],
            model_format=data.get("model_format", "static"),
            parts=parts,
            meshes=meshes,
            animations=data.get("animations", {}),
            meta=data.get("meta", {}),
        )

    # 嘴主层差分层期望覆盖的嘴型后缀：张嘴 / 噘嘴 / 惊讶
    _MOUTH_SUFFIXES = ("open", "pout", "surprised")

    def validate(self, rig: CharacterRig) -> list[str]:
        errors: list[str] = []
        part_ids = rig.part_ids()
        if len(part_ids) != len(set(part_ids)):
            errors.append("存在重复部件 ID")

        parent_of = {part.part_id: part.parent_id for part in rig.parts}
        for part in rig.parts:
            current = part.part_id
            chain: list[str] = []
            seen: set[str] = set()
            while current is not None:
                if current in seen:
                    errors.append(f"部件父子关系存在循环: {' → '.join(chain + [current])}")
                    break
                seen.add(current)
                chain.append(current)
                current = parent_of.get(current)

        for part in rig.parts:
            if part.parent_id and part.parent_id not in part_ids:
                errors.append(f"部件 {part.part_id} 的父部件不存在: {part.parent_id}")
            if not 0 <= part.opacity <= 100:
                errors.append(f"部件 {part.part_id} 透明度必须在 0~100")
            if part.bbox is not None:
                if len(part.bbox) != 4 or any(not 0.0 <= value <= 1.0 for value in part.bbox):
                    errors.append(f"部件 {part.part_id} 归一化包围盒必须在 0~1")
                elif part.bbox[0] > part.bbox[2] or part.bbox[1] > part.bbox[3]:
                    errors.append(f"部件 {part.part_id} 包围盒坐标顺序无效")
            for linked in part.linked_ids:
                if linked not in part_ids:
                    errors.append(f"部件 {part.part_id} 关联的差分层不存在: {linked}")
            if part.grid[0] < 1 or part.grid[1] < 1:
                errors.append(f"部件 {part.part_id} 网格细分必须不小于 1")

        for anchor, value in rig.anchors.items():
            if len(value) != 2 or any(not 0.0 <= coord <= 1.0 for coord in value):
                errors.append(f"锚点 {anchor} 归一化坐标必须在 0~1")

        for mesh in rig.meshes:
            if mesh.part_id not in part_ids:
                errors.append(f"网格 {mesh.mesh_id} 绑定部件不存在: {mesh.part_id}")

        for motion in rig.animations.values():
            if isinstance(motion, dict):
                clip = MotionClip.from_dict(motion)
                errors.extend(clip.validate())
            else:
                clip = motion
            for frame in clip.frames:
                if frame.part_id is not None and frame.part_id not in part_ids:
                    errors.append(f"动作 {clip.motion_id} 关键帧引用的部件不存在: {frame.part_id}")
        return errors

    def validate_warnings(self, rig: CharacterRig) -> list[str]:
        """非阻断告警：嘴主层挂了差分但嘴型覆盖不全时提示缺哪层。"""

        warnings: list[str] = []
        for part in rig.parts:
            if part.part_kind != "mouth" or not part.linked_ids:
                continue
            linked = " ".join(part.linked_ids).lower()
            missing = [suffix for suffix in self._MOUTH_SUFFIXES if suffix not in linked]
            if missing:
                warnings.append(
                    f"嘴部部件 {part.part_id} 缺少差分嘴型: {', '.join(missing)}"
                )
        for motion in rig.animations.values():
            clip = MotionClip.from_dict(motion) if isinstance(motion, dict) else motion
            if not clip.frames:
                warnings.append(f"动作片段 {clip.motion_id} 没有关键帧（待补帧）")
        return warnings
