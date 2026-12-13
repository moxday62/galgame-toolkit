"""角色、场景与节点的美术素材需求卡。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CharacterArtRequest:
    """一个角色在某节点需要的立绘差分。"""

    character_id: str
    name: str
    expression: str = "neutral"
    outfit: str = "default"
    pose: str = "standing"
    position: str = "center"
    required_expressions: list[str] = field(default_factory=lambda: ["neutral"])
    required_outfits: list[str] = field(default_factory=lambda: ["default"])
    body_range: str = "upper_body"
    critical_regions: list[str] = field(default_factory=lambda: ["hair", "arms"])
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "character_id": self.character_id,
            "name": self.name,
            "expression": self.expression,
            "outfit": self.outfit,
            "pose": self.pose,
            "position": self.position,
            "required_expressions": self.required_expressions,
            "required_outfits": self.required_outfits,
            "body_range": self.body_range,
            "critical_regions": self.critical_regions,
            "notes": self.notes,
        }


@dataclass
class SceneArtRequest:
    """背景场景需求。"""

    scene_id: str
    name: str
    atmosphere: str = "日常"
    lighting: str = "neutral"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "name": self.name,
            "atmosphere": self.atmosphere,
            "lighting": self.lighting,
            "notes": self.notes,
        }


@dataclass
class NodeArtRequest:
    """单个剧情节点需要的素材描述。"""

    node_id: str
    characters: list[CharacterArtRequest] = field(default_factory=list)
    background: SceneArtRequest | None = None
    bgm: str | None = None
    se: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "characters": [character.to_dict() for character in self.characters],
            "background": self.background.to_dict() if self.background else None,
            "bgm": self.bgm,
            "se": self.se,
            "notes": self.notes,
        }
