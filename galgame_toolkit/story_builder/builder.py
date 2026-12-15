"""大纲构建：从解析后的小说抽取剧情点、角色和场景。"""

from __future__ import annotations

from .annotator import RuleAnnotator, TextAnnotator
from .brief import CharacterBrief, PlotPoint, SceneBrief
from .outline import StoryOutline
from .scriptline import build_script_lines
from .source import SourceDocument


class OutlineBuilder:
    """把原始小说整理成改编大纲。

    标注环节通过 :class:`TextAnnotator` 注入，默认离线规则标注器；外部可传入
    自写适配器（规则 / 模型 / 混合），下游剧情点与大纲结构保持不变。
    """

    def __init__(self, annotator: TextAnnotator | None = None) -> None:
        self._annotator = annotator or RuleAnnotator()

    def build(self, document: SourceDocument) -> StoryOutline:
        annotation = self._annotator.annotate(document.sections)
        characters: list[CharacterBrief] = annotation.characters
        scenes: list[SceneBrief] = annotation.scenes
        plot_points: list[PlotPoint] = []

        for index, section in enumerate(document.sections):
            summary = self._summarize(section.text)
            dialogues = [dialogue.to_dict() for dialogue in section.dialogues]
            script_lines = [line.to_dict() for line in build_script_lines([section])]
            plot_points.append(
                PlotPoint(
                    point_id=f"beat_{index + 1:03d}",
                    title=section.title,
                    summary=summary,
                    section_id=section.section_id,
                    characters=[character.name for character in characters],
                    dialogues=dialogues,
                    lines=script_lines,
                    scene_id=scenes[index].scene_id if scenes else None,
                    beat_type="chapter",
                    tags=["source_based"],
                )
            )

        return StoryOutline(
            title=document.title,
            plot_points=plot_points,
            characters=characters,
            scenes=scenes,
            source_document=document.source_file,
            notes=["规则化抽取结果，角色姓名、关系和情节重点建议人工复核后再接入 LLM 扩写。"],
        )

    @staticmethod
    def _summarize(text: str, max_length: int = 90) -> str:
        compact = " ".join(text.split())
        # 规则化原型先保留概述，不假装是 LLM 改写；过长时截断，便于节点预览。
        if len(compact) <= max_length:
            return compact
        return compact[: max_length - 1] + "…"
