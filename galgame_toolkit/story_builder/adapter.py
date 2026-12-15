"""从大纲生成可执行 Galgame 脚本。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core.story import StoryNode, StoryScript
from .art_request import CharacterArtRequest, NodeArtRequest, SceneArtRequest
from .brief import BriefExtractor, CharacterBrief, PlotPoint, SceneBrief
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

    文案模板集中在类常量，需要本地化或改写文案时覆盖对应常量即可，不必改动节点逻辑。
    """

    NARRATOR_SPEAKER = "旁白"
    SYSTEM_SPEAKER = "系统"
    FALLBACK_LINE = "故事开始。"
    ENDING_TEMPLATE = "《{title}》序幕改编完成。后续可以继续扩充路线、CG 和分支。"
    CHOICE_LISTEN = "继续倾听{name}的解释"
    CHOICE_NOTICE = "留意{name}给出的线索"
    CHOICE_OBSERVE = "先观察周围的线索"

    def adapt(self, outline: StoryOutline) -> AdaptResult:
        nodes: list[StoryNode] = []
        scenes_by_id = {scene.scene_id: scene for scene in outline.scenes}
        characters = list(outline.characters)
        char_by_name = {brief.name: brief for brief in characters}

        # 白板角色补建：剧本里出现过、但规则角色表未登记的说话人，先建占位角色卡，
        # 避免对白节点挂不上角色、素材清单也漏登；待模型/人工补全角色设定。
        for point in outline.plot_points:
            for dialogue in getattr(point, "dialogues", None) or []:
                name = (dialogue.get("speaker") or "").strip()
                if name and name not in char_by_name:
                    brief = CharacterBrief(
                        character_id=BriefExtractor._slug(name),
                        name=name,
                        role="support",
                        notes=["规则未登记说话人，白板占位，待模型/人工补角色卡"],
                    )
                    characters.append(brief)
                    char_by_name[name] = brief

        if not outline.plot_points:
            nodes.append(
                StoryNode(
                    id="start",
                    speaker=self.NARRATOR_SPEAKER,
                    text=outline.title or self.FALLBACK_LINE,
                    next="ending",
                    tags=["adapted"],
                    meta={"source_sections": []},
                )
            )
            main_entries: list[tuple[PlotPoint, StoryNode, list[StoryNode]]] = []
        else:
            main_entries = []
            for point in outline.plot_points:
                scene = scenes_by_id.get(point.scene_id or "")
                main_node = self._make_narrative_node(point, characters, scene, char_by_name)
                dlg_nodes = self._make_dialogue_nodes(point, characters, scene, char_by_name)
                nodes.append(main_node)
                nodes.extend(dlg_nodes)
                main_entries.append((point, main_node, dlg_nodes))

            # 顺序链路：主干 → 本段对白段 → 下一段主干；选项挂主干，指向下一段主干。
            for index, (point, main_node, dlg_nodes) in enumerate(main_entries):
                next_main = main_entries[index + 1][1].id if index + 1 < len(main_entries) else "ending"
                if dlg_nodes:
                    main_node.next = dlg_nodes[0].id
                    for dlg_index, dlg_node in enumerate(dlg_nodes):
                        dlg_node.next = (
                            dlg_nodes[dlg_index + 1].id if dlg_index + 1 < len(dlg_nodes) else next_main
                        )
                else:
                    main_node.next = next_main
                model_choices, choice_groups = self._choices_from_lines(point, next_main)
                main_node.choices = model_choices or self._build_choices(
                    point, characters, next_main
                )
                if choice_groups:
                    main_node.meta["choice_groups"] = choice_groups

        ending_node = StoryNode(
            id="ending",
            speaker=self.SYSTEM_SPEAKER,
            text=self.ENDING_TEMPLATE.format(title=outline.title),
            ending="novel_prologue_clear",
            tags=["adapted", "ending"],
            meta={"source_document": outline.source_document},
        )
        nodes.append(ending_node)

        # 白板角色回写大纲，保证节点挂载、素材清单与角色卡三处口径一致。
        outline.characters = characters
        script = StoryScript({node.id: node for node in nodes})
        asset_manifest = self._build_asset_manifest(characters, outline.scenes)
        art_requests = self._build_art_requests(nodes, characters, outline.scenes)
        quiz_questions = self._extract_quiz_questions(outline)
        return AdaptResult(
            script=script,
            outline=outline,
            asset_manifest=asset_manifest,
            art_requests=art_requests,
            quiz_questions=quiz_questions,
        )

    @staticmethod
    def _make_narrative_node(
        point: Any,
        characters: list[CharacterBrief],
        scene: SceneBrief | None,
        char_by_name: dict[str, CharacterBrief],
    ) -> StoryNode:
        dialogues = list(getattr(point, "dialogues", None) or [])
        attributed = [dialogue for dialogue in dialogues if dialogue.get("speaker")]
        unresolved = [dialogue["text"] for dialogue in dialogues if not dialogue.get("speaker")]
        line_background, char_target = NovelAdapter._collect_line_targets(
            getattr(point, "lines", None) or []
        )

        # 主干叙述节点说话人恒为旁白；本段首个归属角色只用于立绘挂载，不改 speaker。
        speaker = NovelAdapter.NARRATOR_SPEAKER
        character: dict[str, Any] | None = None
        primary_brief = characters[0] if characters else None
        if attributed:
            primary_name = attributed[0]["speaker"]
            primary_brief = char_by_name.get(primary_name) or primary_brief
        if primary_brief:
            character = {
                "character_id": primary_brief.character_id,
                "position": "center",
                "expression": "neutral",
                "outfit": "default",
                "pose": None,
            }
            NovelAdapter._overlay_target(character, char_target)

        tags = list(point.tags) + ["adapted"]
        if unresolved:
            tags.append("speaker_unresolved")

        return StoryNode(
            id=point.point_id,
            speaker=speaker,
            text=point.summary,
            background=line_background or (scene.scene_id if scene else None),
            character=character,
            next=None,
            tags=tags,
            lines=list(getattr(point, "lines", None) or []),
            meta={
                "source_section": point.section_id,
                "source_title": point.title,
                "beat_type": point.beat_type,
                "dialogues": dialogues,
            },
        )

    @staticmethod
    def _make_dialogue_nodes(
        point: Any,
        characters: list[CharacterBrief],
        scene: SceneBrief | None,
        char_by_name: dict[str, CharacterBrief],
    ) -> list[StoryNode]:
        """把本段台词按顺序落成独立对白节点，台词原文直接进节点文本喂引擎。"""

        dialogue_nodes: list[StoryNode] = []
        dialogues = list(getattr(point, "dialogues", None) or [])
        script_lines = list(getattr(point, "lines", None) or [])
        dialogue_script_lines = [
            line for line in script_lines if line.get("line_type") == "dialogue"
        ]
        for index, dialogue in enumerate(dialogues):
            speaker = dialogue.get("speaker", "")
            brief = char_by_name.get(speaker) if speaker else None

            # 先按文本精确匹配结构化行；重复/改写台词匹配不上时，按章节内顺序兜底对齐，
            # 避免对白节点结构化行挂不上。
            matched_lines = [
                line for line in dialogue_script_lines if line.get("text") == dialogue["text"]
            ]
            if not matched_lines and index < len(dialogue_script_lines):
                matched_lines = [dialogue_script_lines[index]]
            line_background, char_target = NovelAdapter._collect_line_targets(matched_lines)

            character: dict[str, Any] | None = None
            if brief:
                character = {
                    "character_id": brief.character_id,
                    "position": "center",
                    "expression": "neutral",
                    "outfit": "default",
                    "pose": None,
                }
                NovelAdapter._overlay_target(character, char_target)

            unresolved = not speaker
            tags = list(point.tags) + ["adapted", "dialogue"]
            if unresolved:
                tags.append("speaker_unresolved")

            dialogue_nodes.append(
                StoryNode(
                    id=f"{point.point_id}_dlg_{index + 1:02d}",
                    speaker=speaker,
                    text=dialogue["text"],
                    background=line_background or (scene.scene_id if scene else None),
                    character=character,
                    next=None,
                    tags=tags,
                    lines=matched_lines,
                    meta={
                        "source_section": point.section_id,
                        "source_title": point.title,
                        "dialogue": True,
                        "speaker_unresolved": unresolved,
                    },
                )
            )
        return dialogue_nodes

    @staticmethod
    def _collect_line_targets(
        lines: list[dict[str, Any]],
    ) -> tuple[str | None, dict[str, Any]]:
        """从结构化行提取建模 / 场景指令：environment 行取背景，其余行取角色目标。

        返回 ``(background, char_target)``；``char_target`` 键为
        ``character_id/position/expression/pose/outfit``，供叠加到节点角色卡。
        """

        background: str | None = None
        char_target: dict[str, Any] = {}
        for line in lines:
            target = line.get("target")
            if not isinstance(target, dict):
                continue
            if line.get("line_type") == "environment":
                bg = target.get("background")
                if bg:
                    background = str(bg)
                continue
            for key in ("character_id", "position", "expression", "pose", "outfit"):
                value = target.get(key)
                if value:
                    char_target[key] = value
        return background, char_target

    @staticmethod
    def _overlay_target(character: dict[str, Any], target: dict[str, Any]) -> None:
        """把结构化行的角色目标叠加到节点角色卡，非空字段覆盖兜底默认值。"""

        for key in ("character_id", "position", "expression", "pose", "outfit"):
            if target.get(key):
                character[key] = target[key]

    @staticmethod
    def _choices_from_lines(
        point: Any, next_node: str
    ) -> tuple[list[dict[str, Any]] | None, dict[str, list[dict[str, Any]]]]:
        """把剧本中的 ``choice`` 行映射为节点选项。

        返回 ``(choices, choice_groups)``：``choices`` 为首组平铺（运行时当前平级只挂
        一组）；``choice_groups`` 为全部组的序列化结构，保留到节点 ``meta`` 供后续多组
        呈现。同组选项共用 ``branch.group``，组内按 ``option_index`` 排序；``next``
        缺省回退下一主干节点；空文本选项跳过；本段无选项行时 ``choices`` 为 ``None``。
        """

        script_lines = list(getattr(point, "lines", None) or [])
        choice_lines = [line for line in script_lines if line.get("line_type") == "choice"]
        if not choice_lines:
            return None, {}

        groups: dict[str, list[dict[str, Any]]] = {}
        for line in choice_lines:
            text = (line.get("text") or "").strip()
            if not text:
                continue
            branch = line.get("branch") or {}
            group = str(branch.get("group") or "")
            groups.setdefault(group, []).append({"line": line, "branch": branch, "text": text})

        if not groups:
            return None, {}

        # 一个节点挂一个选择组：优先取非空 group 的首组，否则按出现顺序平铺。
        ordered_groups = [group for group in groups if group] or list(groups.keys())

        def _serialize(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
            ordered = sorted(items, key=lambda item: item["branch"].get("option_index", -1))
            return [
                {
                    "text": item["text"],
                    "next": item["branch"].get("next") or next_node,
                    "conditions": list(item["branch"].get("conditions") or []),
                    "effects": dict(item["branch"].get("effects") or {}),
                }
                for item in ordered
            ]

        choices = _serialize(groups[ordered_groups[0]])
        choice_groups = {
            group_key or "default": _serialize(groups[group_key])
            for group_key in ordered_groups
        }
        return (choices or None), choice_groups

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
                    "text": NovelAdapter.CHOICE_LISTEN.format(name=primary.name),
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
                    "text": NovelAdapter.CHOICE_OBSERVE,
                    "next": next_node,
                    "effects": {"route_point": 1},
                }
            )
        if secondary:
            choices.append(
                {
                    "text": NovelAdapter.CHOICE_NOTICE.format(name=secondary.name),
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
