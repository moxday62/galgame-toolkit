"""从大纲生成可执行 Galgame 脚本。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core.story import StoryNode, StoryScript
from .art_request import CharacterArtRequest, NodeArtRequest, SceneArtRequest
from .brief import CharacterBrief, SceneBrief
from .outline import StoryOutline
from .quiz import QuizOption, QuizQuestion


@dataclass
class AdaptResult:
    """改编结果：脚本、大纲、素材清单和素材需求卡。"""

    script: StoryScript
    outline: StoryOutline
    asset_manifest: dict[str, Any]
    art_requests: list[NodeArtRequest] = field(default_factory=list)
    quiz_questions: list[QuizQuestion] = field(default_factory=list)

    def to_export(self) -> dict[str, Any]:
        return {
            "outline": self.outline.to_dict(),
            "nodes": [self._node_to_dict(node) for node in self.script.nodes.values()],
            "asset_manifest": self.asset_manifest,
            "art_requests": [request.to_dict() for request in self.art_requests],
            "quiz_questions": [question.to_dict() for question in self.quiz_questions],
        }

    @staticmethod
    def _node_to_dict(node: StoryNode) -> dict[str, Any]:
        return {
            "id": node.id,
            "speaker": node.speaker,
            "text": node.text,
            "background": node.background,
            "character": node.character,
            "characters": node.characters,
            "bgm": node.bgm,
            "se": node.se,
            "voice": node.voice,
            "choices": node.choices,
            "next": node.next,
            "conditions": node.conditions,
            "effects": node.effects,
            "effects_before": node.effects_before,
            "effects_after": node.effects_after,
            "ending": node.ending,
            "tags": node.tags,
            "meta": node.meta,
        }


class NovelAdapter:
    """把小说大纲转换成现有引擎可执行的节点脚本。

    规则：
    - 每个章节生成一个开场叙述节点；
    - 主要角色各生成一句回应；
    - 章节之间用选项收拢，避免第一版生成无边界长分支；
    - 路线选项写入角色路线标签；
    - 结尾生成总结节点，并保留来源段落标记；
    - 同时输出素材需求卡，后续给美术或 AI 生图使用。
    """

    def adapt(self, outline: StoryOutline) -> AdaptResult:
        nodes: list[StoryNode] = []
        scenes_by_id = {scene.scene_id: scene for scene in outline.scenes}

        if not outline.plot_points:
            nodes.append(
                StoryNode(
                    id="start",
                    speaker="旁白",
                    text=outline.title or "故事开始。",
                    next="ending",
                    tags=["adapted"],
                    meta={"source_sections": []},
                )
            )
        else:
            first_point = outline.plot_points[0]
            nodes.append(
                self._make_narrative_node(
                    first_point,
                    outline.characters,
                    scenes_by_id.get(first_point.scene_id or ""),
                    next_node=self._next_point_id(outline.plot_points, 0),
                )
            )

            for index, point in enumerate(outline.plot_points[1:], start=1):
                previous_point = outline.plot_points[index - 1]
                nodes.append(
                    self._make_narrative_node(
                        point,
                        outline.characters,
                        scenes_by_id.get(point.scene_id or ""),
                        next_node=self._next_point_id(outline.plot_points, index),
                    )
                )
                previous_node = nodes[-2]
                previous_node.choices = self._build_choices(
                    previous_point,
                    outline.characters,
                    point.point_id,
                )
                previous_node.next = None

        ending_node = StoryNode(
            id="ending",
            speaker="系统",
            text=f"《{outline.title}》序幕改编完成。后续可以继续扩充路线、CG 和分支。",
            ending="novel_prologue_clear",
            tags=["adapted", "ending"],
            meta={"source_document": outline.source_document},
        )
        nodes.append(ending_node)

        script = StoryScript({node.id: node for node in nodes})
        asset_manifest = self._build_asset_manifest(outline.characters, outline.scenes)
        art_requests = self._build_art_requests(nodes, outline.characters, outline.scenes)
        quiz_questions = self._extract_quiz_questions(outline)
        return AdaptResult(
            script=script,
            outline=outline,
            asset_manifest=asset_manifest,
            art_requests=art_requests,
            quiz_questions=quiz_questions,
        )

    @staticmethod
    def _next_point_id(points: list[object], index: int) -> str | None:
        if index + 1 < len(points):
            return points[index + 1].point_id
        return "ending"

    @staticmethod
    def _make_narrative_node(
        point: Any,
        characters: list[CharacterBrief],
        scene: SceneBrief | None,
        next_node: str | None,
    ) -> StoryNode:
        dialogues = list(getattr(point, "dialogues", None) or [])
        attributed = [dialogue for dialogue in dialogues if dialogue.get("speaker")]
        unresolved = [dialogue["text"] for dialogue in dialogues if not dialogue.get("speaker")]

        speaker = "旁白"
        character: dict[str, Any] | None = None
        char_by_name = {brief.name: brief for brief in characters}
        primary_brief = characters[0] if characters else None
        if attributed:
            primary_name = attributed[0]["speaker"]
            speaker = primary_name
            primary_brief = char_by_name.get(primary_name) or primary_brief
        if primary_brief:
            character = {
                "character_id": primary_brief.character_id,
                "position": "center",
                "expression": "neutral",
                "outfit": "default",
            }

        tags = list(point.tags) + ["adapted"]
        if unresolved:
            tags.append("speaker_unresolved")

        return StoryNode(
            id=point.point_id,
            speaker=speaker,
            text=point.summary,
            background=scene.scene_id if scene else None,
            character=character,
            next=next_node,
            tags=tags,
            meta={
                "source_section": point.section_id,
                "source_title": point.title,
                "beat_type": point.beat_type,
                "dialogues": dialogues,
            },
        )

    @staticmethod
    def _build_choices(
        point: Any,
        characters: list[CharacterBrief],
        next_node: str,
    ) -> list[dict[str, Any]]:
        choices: list[dict[str, Any]] = []
        primary = characters[0] if characters else None
        secondary = characters[1] if len(characters) > 1 else None

        if primary:
            choices.append(
                {
                    "text": f"继续倾听{primary.name}的解释",
                    "next": next_node,
                    "effects": {
                        "route_point": 1,
                        "flag": f"route_{primary.character_id}",
                    },
                }
            )
        else:
            choices.append(
                {
                    "text": "先观察周围的线索",
                    "next": next_node,
                    "effects": {"route_point": 1},
                }
            )
        if secondary:
            choices.append(
                {
                    "text": f"留意{secondary.name}给出的线索",
                    "next": next_node,
                    "effects": {
                        "route_point": 1,
                        "flag": f"route_{secondary.character_id}",
                    },
                }
            )
        return choices

    @staticmethod
    def _build_asset_manifest(
        characters: list[CharacterBrief],
        scenes: list[SceneBrief],
    ) -> dict[str, Any]:
        return {
            "characters": {
                character.character_id: {
                    "name": character.name,
                    "default_expression": "neutral",
                    "default_outfit": "default",
                    "portraits": {
                        "neutral": f"characters/{character.character_id}/neutral.png",
                    },
                    "outfits": {
                        "default": f"characters/{character.character_id}/default.png",
                    },
                }
                for character in characters
            },
            "backgrounds": {
                scene.scene_id: {
                    "path": f"backgrounds/{scene.scene_id}.png",
                    "overlay_color": None,
                }
                for scene in scenes
            },
            "audio": {},
        }

    @staticmethod
    def _build_art_requests(
        nodes: list[StoryNode],
        characters: list[CharacterBrief],
        scenes: list[SceneBrief],
    ) -> list[NodeArtRequest]:
        character_by_id = {character.character_id: character for character in characters}
        scene_by_id = {scene.scene_id: scene for scene in scenes}
        requests: list[NodeArtRequest] = []

        for node in nodes:
            character_requests: list[CharacterArtRequest] = []
            if node.character:
                brief = character_by_id.get(node.character["character_id"])
                character_requests.append(
                    CharacterArtRequest(
                        character_id=node.character["character_id"],
                        name=brief.name if brief else node.character["character_id"],
                        expression=node.character.get("expression", "neutral"),
                        outfit=node.character.get("outfit", "default"),
                        position=node.character.get("position", "center"),
                        required_expressions=["neutral"],
                        required_outfits=["default"],
                        body_range="upper_body",
                        critical_regions=["hair", "arms"],
                        notes=["规则化原型生成，差分与服装需美术复核"],
                    )
                )

            background_request = None
            if node.background and node.background in scene_by_id:
                scene = scene_by_id[node.background]
                background_request = SceneArtRequest(
                    scene_id=scene.scene_id,
                    name=scene.name,
                    atmosphere=scene.atmosphere,
                    notes=scene.notes,
                )

            requests.append(
                NodeArtRequest(
                    node_id=node.id,
                    characters=character_requests,
                    background=background_request,
                    bgm=node.bgm,
                    se=[node.se] if node.se else [],
                )
            )
        return requests

    @staticmethod
    def _extract_quiz_questions(outline: StoryOutline) -> list[QuizQuestion]:
        """当前规则层不自动生成题目；保留结构，后续由 LLM 适配器填充。"""

        return [
            QuizQuestion(
                question_id="quiz_pending",
                question="后续可在这里生成与章节知识点相关的选择题。",
                options=[
                    QuizOption(
                        text="补充一道章节理解题",
                        next="ending",
                        is_correct=True,
                        feedback="已进入待扩写位置。",
                    )
                ],
                explanation="占位题目，不代表原著事实。",
                difficulty="normal",
                tags=["placeholder"],
            )
        ]
