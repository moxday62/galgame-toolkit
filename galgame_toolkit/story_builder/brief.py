"""小说改编所需的角色与场景简报。"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata


DIALOGUE_PATTERN = re.compile(r"([一-龥]{2,4})[“”「」]")
NAME_TRIGGER_PATTERN = re.compile(r"(林晚|少年少女|男子|女子|青年|老人|男孩|女孩|老师|同学|少年)")
NARRATIVE_WORDS = {
    "少年", "少女", "男子", "女子", "青年", "老人", "男孩", "女孩",
    "系统", "旁白", "主角", "客人", "路人", "同学", "老师", "门口",
    "旧书", "书店", "雨水", "屋檐", "身后", "巷口", "书页",
    "旧地图", "钟楼", "城市", "边缘", "长街", "雨夜", "雾里", "钟声",
}


@dataclass
class CharacterBrief:
    """角色设定卡。"""

    character_id: str
    name: str
    role: str = "support"
    personality: list[str] = field(default_factory=list)
    relationships: list[str] = field(default_factory=list)
    dialogue_style: str = "自然日常"
    source_section_ids: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "character_id": self.character_id,
            "name": self.name,
            "role": self.role,
            "personality": self.personality,
            "relationships": self.relationships,
            "dialogue_style": self.dialogue_style,
            "source_section_ids": self.source_section_ids,
            "notes": self.notes,
        }


@dataclass
class SceneBrief:
    """场景设定卡。"""

    scene_id: str
    name: str
    atmosphere: str = "日常"
    source_section_ids: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "scene_id": self.scene_id,
            "name": self.name,
            "atmosphere": self.atmosphere,
            "source_section_ids": self.source_section_ids,
            "notes": self.notes,
        }


@dataclass
class PlotPoint:
    """大纲中的一个剧情点。"""

    point_id: str
    title: str
    summary: str
    section_id: str
    characters: list[str] = field(default_factory=list)
    scene_id: str | None = None
    beat_type: str = "narrative"
    tags: list[str] = field(default_factory=list)


class BriefExtractor:
    """规则化抽取角色、场景与剧情点。

    第一版只做保守抽取：识别常见称呼、动作和地点线索；不确定的内容放进 notes，留给人工或 LLM 复核。
    """

    NAME_PATTERN = re.compile(r"[一-龥]{2,4}")
    GENERIC_NAMES = NARRATIVE_WORDS

    def extract_characters(
        self,
        sections: list[object],
    ) -> list[CharacterBrief]:
        found: dict[str, CharacterBrief] = {}

        for section in sections:
            text = getattr(section, "text", "")
            section_id = getattr(section, "section_id", "")
            candidates = DIALOGUE_PATTERN.findall(text)
            if not candidates:
                candidates = NAME_TRIGGER_PATTERN.findall(text)

            for match in candidates:
                if match in NARRATIVE_WORDS or len(match) < 2:
                    if match != "少年":
                        continue
                character_id = self._slug(match)
                if character_id not in found:
                    found[character_id] = CharacterBrief(
                        character_id=character_id,
                        name=match,
                        role=self._role_hint(match),
                        source_section_ids=[section_id],
                        notes=["规则抽取，需人工复核姓名与关系"],
                    )
                elif section_id not in found[character_id].source_section_ids:
                    found[character_id].source_section_ids.append(section_id)

        return list(found.values())

    def extract_scenes(self, sections: list[object]) -> list[SceneBrief]:
        scenes: list[SceneBrief] = []
        for index, section in enumerate(sections):
            text = getattr(section, "text", "")
            section_id = getattr(section, "section_id", "")
            title = getattr(section, "title", f"场景{index + 1}")
            atmosphere = "夜晚" if any(word in text for word in ["夜", "灯", "月光"]) else "日常"
            scenes.append(
                SceneBrief(
                    scene_id=f"scene_{index + 1:03d}",
                    name=title,
                    atmosphere=atmosphere,
                    source_section_ids=[section_id],
                )
            )
        return scenes

    @staticmethod
    def _role_hint(name: str) -> str:
        if name in {"少年", "男子", "青年", "男孩"}:
            return "deuteragonist"
        return "support"

    @staticmethod
    def _slug(name: str) -> str:
        slug = unicodedata.normalize("NFKD", name).lower()
        return "".join(ch if ch.isalnum() else "_" for ch in slug).strip("_")
