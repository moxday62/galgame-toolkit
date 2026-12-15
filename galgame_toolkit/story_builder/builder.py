"""大纲构建：从解析后的小说抽取剧情点、角色和场景。"""

from __future__ import annotations

from typing import Any

from .annotator import RuleAnnotator, TextAnnotator
from .brief import CharacterBrief, PlotPoint, SceneBrief
from .outline import StoryOutline
from .scriptline import LINE_DIALOGUE, build_script_lines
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

        model_by_section: dict[str, list[dict[str, Any]]] = {}
        for line in annotation.structured_lines:
            section_id = str(line.get("source_section", ""))
            model_by_section.setdefault(section_id, []).append(line)

        for index, section in enumerate(document.sections):
            summary = self._summarize(section.text)
            dialogues = [dialogue.to_dict() for dialogue in section.dialogues]
            rule_lines = [line.to_dict() for line in build_script_lines([section])]
            model_lines = model_by_section.get(section.section_id, [])
            script_lines = self._merge_lines(model_lines, rule_lines)
            section_characters = self._section_characters(section, script_lines, characters)
            plot_points.append(
                PlotPoint(
                    point_id=f"beat_{index + 1:03d}",
                    title=section.title,
                    summary=summary,
                    section_id=section.section_id,
                    characters=section_characters,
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
    def _section_characters(
        section: SourceSection,
        script_lines: list[dict[str, Any]],
        characters: list[CharacterBrief],
    ) -> list[str]:
        """本段出场角色：台词 speaker + 结构化行 speaker 命中角色表者。

        本段无归属说话人（规则未抽中）时保留全量兜底，避免角色表空挂；
        全量角色卡仍挂在大纲顶层，本段只收窄节点挂载范围。
        """

        present = {
            dialogue.speaker.strip()
            for dialogue in section.dialogues
            if (dialogue.speaker or "").strip()
        }
        for line in script_lines:
            speaker = str(line.get("speaker", "")).strip()
            if speaker:
                present.add(speaker)
        if not present:
            return [character.name for character in characters]
        return [character.name for character in characters if character.name in present]

    @staticmethod
    def _merge_lines(
        model_lines: list[dict[str, Any]],
        rule_lines: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """合并模型结构化行与规则兜底行。

        口径：模型行优先；模型完全没给行时规则整条兜底。模型已合成结构化行后，
        规则只按原文台词补缺（防止漏台词），规则粗分类的叙述 / 动作 / 神态子行
        不再叠加，避免重复旁白与动作。按 ``(行类型, 归一文本, 说话人)`` 去重。
        """

        def norm(text: Any) -> str:
            return "".join(str(text or "").split())

        merged: list[dict[str, Any]] = []
        seen: set[tuple[str, str, str]] = set()
        model_dialogue_texts: set[str] = set()

        for line in model_lines:
            line_type = str(line.get("line_type", ""))
            key = (line_type, norm(line.get("text", "")), str(line.get("speaker", "")))
            if key in seen:
                continue
            seen.add(key)
            merged.append(line)
            if line_type == LINE_DIALOGUE:
                model_dialogue_texts.add(norm(line.get("text", "")))

        if not merged:
            return rule_lines

        for line in rule_lines:
            if line.get("line_type") != LINE_DIALOGUE:
                continue
            text = norm(line.get("text", ""))
            if text in model_dialogue_texts:
                continue
            key = (LINE_DIALOGUE, text, str(line.get("speaker", "")))
            if key in seen:
                continue
            seen.add(key)
            merged.append(line)
        return merged

    @staticmethod
    def _summarize(text: str, max_length: int = 90) -> str:
        compact = " ".join(text.split())
        # 规则化原型先保留概述，不假装是 LLM 改写；过长时截断，便于节点预览。
        if len(compact) <= max_length:
            return compact
        return compact[: max_length - 1] + "…"
