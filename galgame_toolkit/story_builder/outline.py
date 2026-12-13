"""大纲模型。"""

from __future__ import annotations

from dataclasses import dataclass, field

from .brief import CharacterBrief, PlotPoint, SceneBrief


@dataclass
class StoryOutline:
    """小说改编大纲。"""

    title: str
    plot_points: list[PlotPoint] = field(default_factory=list)
    characters: list[CharacterBrief] = field(default_factory=list)
    scenes: list[SceneBrief] = field(default_factory=list)
    source_document: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "title": self.title,
            "source_document": self.source_document,
            "notes": self.notes,
            "characters": [character.to_dict() for character in self.characters],
            "scenes": [scene.to_dict() for scene in self.scenes],
            "plot_points": [
                {
                    "point_id": point.point_id,
                    "title": point.title,
                    "summary": point.summary,
                    "section_id": point.section_id,
                    "characters": point.characters,
                    "scene_id": point.scene_id,
                    "beat_type": point.beat_type,
                    "tags": point.tags,
                }
                for point in self.plot_points
            ],
        }
