"""批量格式化剧本：章节 + 有序结构化行的可导入容器。

定位
----
在"原文解析 / 规则标注 / 模型划线"与"引擎节点投递"之间，放一层**可被外部脚本
或模型直接读写**的格式化剧本。每条线自带归属属性（台词 / 旁白 / 动作 / 神态 /
内心 OS / 环境 / 姿势），并按章节内先后顺序排好；容器可序列化为 JSON 往返，
方便模型逐条审查、改判后再一键生成对话框与章节。

这是推荐路径，不绑死模型：规则兜底也能从大纲直接生成同一套结构；外部自写适配器
可以绕过大纲直接构造 :class:`ScriptDraft` 导入。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .brief import CharacterBrief, SceneBrief
from .outline import StoryOutline
from .scriptline import LINE_DIALOGUE, ScriptLine, is_valid_line_type

SCHEMA_VERSION = "1.0"


@dataclass
class DraftChapter:
    """格式化剧本中的一章（对应大纲一个剧情点）。

    Attributes:
        chapter_id: 章节标识，沿用剧情点 id。
        title: 章节标题。
        lines: 本章结构化行，按先后顺序排列。
        source_section: 来源段落 ``section_id``。
        scene_id: 关联场景卡标识。
        tags: 章节标记。
    """

    chapter_id: str
    title: str
    lines: list[ScriptLine] = field(default_factory=list)
    source_section: str | None = None
    scene_id: str | None = None
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter_id": self.chapter_id,
            "title": self.title,
            "source_section": self.source_section,
            "scene_id": self.scene_id,
            "tags": list(self.tags),
            "lines": [line.to_dict() for line in self.lines],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DraftChapter":
        return cls(
            chapter_id=str(data["chapter_id"]),
            title=str(data.get("title", "")),
            lines=[ScriptLine.from_dict(line) for line in data.get("lines", [])],
            source_section=data.get("source_section"),
            scene_id=data.get("scene_id"),
            tags=list(data.get("tags", [])),
        )


@dataclass
class ScriptDraft:
    """可导入 / 导出的批量格式化剧本。

    行序约定：章节内 ``ScriptLine.meta["order"]`` 为从 0 起的顺序号；跨章节按
    ``chapters`` 数组顺序依次展开。序列化保留该顺序，反序列化后重新校验连续性。
    """

    title: str
    chapters: list[DraftChapter] = field(default_factory=list)
    characters: list[dict[str, Any]] = field(default_factory=list)
    scenes: list[dict[str, Any]] = field(default_factory=list)
    source_document: str | None = None
    notes: list[str] = field(default_factory=list)
    schema_version: str = SCHEMA_VERSION

    # ---------- 从大纲构建 ----------

    @classmethod
    def from_outline(cls, outline: StoryOutline) -> "ScriptDraft":
        """把改编大纲整理成格式化剧本：每个剧情点成一章，结构化行按序入章。"""

        chapters: list[DraftChapter] = []
        for point in outline.plot_points:
            raw_lines = list(getattr(point, "lines", None) or [])
            lines: list[ScriptLine] = []
            for index, raw in enumerate(raw_lines):
                line = ScriptLine.from_dict(raw)
                line.meta = dict(line.meta)
                line.meta["order"] = index
                lines.append(line)

            # 兜底：章节没有结构化行时，用已抽取的台词补 dialogue 行，避免空章。
            if not lines:
                for index, dialogue in enumerate(point.dialogues):
                    lines.append(
                        ScriptLine(
                            line_id=f"{point.point_id}__{index:03d}",
                            line_type=LINE_DIALOGUE,
                            speaker=dialogue.get("speaker", ""),
                            text=dialogue.get("text", ""),
                            source_section=point.section_id,
                            meta={"order": index, "fallback": True},
                        )
                    )

            chapters.append(
                DraftChapter(
                    chapter_id=point.point_id,
                    title=point.title,
                    lines=lines,
                    source_section=point.section_id,
                    scene_id=point.scene_id,
                    tags=list(point.tags),
                )
            )

        return cls(
            title=outline.title,
            chapters=chapters,
            characters=[character.to_dict() for character in outline.characters],
            scenes=[scene.to_dict() for scene in outline.scenes],
            source_document=outline.source_document,
            notes=list(outline.notes),
        )

    # ---------- 访问 ----------

    def all_lines(self) -> list[ScriptLine]:
        """跨章节按章节顺序展开全部结构化行。"""

        return [line for chapter in self.chapters for line in chapter.lines]

    def line_order_map(self) -> dict[str, int]:
        """``line_id → 全局顺序号``，便于审查记录定位先后。"""

        order: dict[str, int] = {}
        global_index = 0
        for chapter in self.chapters:
            for line in chapter.lines:
                order[line.line_id] = global_index
                global_index += 1
        return order

    def get_line(self, line_id: str) -> ScriptLine | None:
        for chapter in self.chapters:
            for line in chapter.lines:
                if line.line_id == line_id:
                    return line
        return None

    # ---------- 序列化 / 校验 ----------

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "title": self.title,
            "source_document": self.source_document,
            "notes": list(self.notes),
            "characters": list(self.characters),
            "scenes": list(self.scenes),
            "chapters": [chapter.to_dict() for chapter in self.chapters],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScriptDraft":
        if not isinstance(data, dict):
            raise ValueError("格式化剧本顶层应为对象")
        return cls(
            title=str(data.get("title", "")),
            chapters=[DraftChapter.from_dict(chapter) for chapter in data.get("chapters", [])],
            characters=list(data.get("characters", [])),
            scenes=list(data.get("scenes", [])),
            source_document=data.get("source_document"),
            notes=list(data.get("notes", [])),
            schema_version=str(data.get("schema_version", SCHEMA_VERSION)),
        )

    def validate(self) -> list[str]:
        """返回结构问题列表；空列表表示通过。

        校验行类型合法、line_id 非空且不重复、章节内顺序号连续。
        """

        problems: list[str] = []
        seen_ids: set[str] = set()
        for chapter in self.chapters:
            for expected, line in enumerate(chapter.lines):
                where = f"{chapter.chapter_id}/{line.line_id or expected}"
                if not line.line_id:
                    problems.append(f"{where}: 缺少 line_id")
                elif line.line_id in seen_ids:
                    problems.append(f"{where}: line_id 重复")
                else:
                    seen_ids.add(line.line_id)
                if not is_valid_line_type(line.line_type):
                    problems.append(f"{where}: 非法行类型 {line.line_type!r}")
                order = line.meta.get("order", expected)
                if order != expected:
                    problems.append(f"{where}: 行序不连续（期望 {expected}，实际 {order}）")
        return problems

    # ---------- 转回大纲（供一键生成复用既有投递链路） ----------

    def to_outline(self) -> StoryOutline:
        """把格式化剧本还原为大纲；角色 / 场景卡按字典重建。"""

        characters = [CharacterBrief(**character) for character in self.characters]
        scenes = [SceneBrief(**scene) for scene in self.scenes]

        plot_points: list[Any] = []
        for chapter in self.chapters:
            dialogue_lines = [
                {"speaker": line.speaker, "text": line.text}
                for line in chapter.lines
                if line.line_type == LINE_DIALOGUE
            ]
            summary_text = " ".join(
                line.text for line in chapter.lines if line.text
            ).strip()
            plot_points.append(
                {
                    "point_id": chapter.chapter_id,
                    "title": chapter.title,
                    "summary": summary_text[:90],
                    "section_id": chapter.source_section or chapter.chapter_id,
                    "characters": [character["name"] for character in self.characters],
                    "dialogues": dialogue_lines,
                    "lines": [line.to_dict() for line in chapter.lines],
                    "scene_id": chapter.scene_id,
                    "beat_type": "chapter",
                    "tags": list(chapter.tags),
                }
            )

        outline = StoryOutline(
            title=self.title,
            characters=characters,
            scenes=scenes,
            source_document=self.source_document,
            notes=list(self.notes),
        )
        # StoryOutline 用 PlotPoint 实例；这里以字典构造后挂入，适配既有 PlotPoint 字段。
        outline.plot_points = [_plot_point_from_dict(point) for point in plot_points]
        return outline


def _plot_point_from_dict(data: dict[str, Any]) -> Any:
    from .brief import PlotPoint

    return PlotPoint(
        point_id=data["point_id"],
        title=data["title"],
        summary=data["summary"],
        section_id=data["section_id"],
        characters=data["characters"],
        dialogues=data["dialogues"],
        lines=data["lines"],
        scene_id=data["scene_id"],
        beat_type=data["beat_type"],
        tags=data["tags"],
    )
