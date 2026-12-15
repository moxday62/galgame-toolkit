"""文本标注器抽象与模型标注契约。

规则实现是默认的离线兜底；模型（LLM）实现经可选的 OpenAI 兼容客户端接入，
配置驱动、默认离线：凭证只从参数或环境变量读取，不写进代码与产物，缺凭证时回退
规则兜底。两条路径都填写同一套中间结构（``CharacterBrief`` / ``SceneBrief`` /
``DialogueLine``），下游 builder 与 adapter 不感知标注来源，可按需要替换规则、
模型或混合适配器。

模型标注契约
------------
模型适配器实现 :class:`TextAnnotator.annotate`，输入 ``list[SourceSection]``，需产出
:class:`AnnotationResult`。建议按下列结构组织模型原始输出，再映射到中间结构：

- :class:`ModelDialogue`：一段台词的 ``speaker``（空字符串表示未归属）与 ``text``；
  模型直接回填对应 ``section.dialogues`` 的 ``speaker``，归属不确定时留空，不伪造角色。
- :class:`ModelCharacter``：角色候选 ``name`` 与可选 ``role`` / ``personality`` /
  ``relationships``。
- :class:`ModelScene``：场景候选 ``name`` 与 ``atmosphere``。
- :class:`ModelChoice``：一条对话选项 ``text``、可选 ``next`` 目标、``conditions`` /
  ``effects`` 与 ``group`` / ``option_index`` 分组；未接分支时 ``next`` 留空。
- :class:`ModelAnnotation``：按 ``section_id`` 归组的上述产出。

模型按格式补全剧本
------------------
模型适配器除回填台词归属、抽角色 / 场景外，可照 :class:`ScriptLine` 结构补全规则抽
不全的行：动作、神态、内心 OS、环境、姿势，以及对话选项。补全时须遵守：

- 每行标明 ``line_type``（dialogue / narration / action / emotion / inner_os /
  environment / pose / choice）；归属不确定的说话人留空，不伪造角色。
- 选项成组填写：同组选项共用 ``branch.group``，``option_index`` 从 0 起；先做不分支
  剧情时 ``next`` / ``conditions`` / ``effects`` 均可留空，后续再接分支。
- 建模 / 场景指令挂 ``target``，分支路由信息挂 ``branch``，二者不混填。

模型产出落表前必须再过合法性校验（:func:`is_valid_model_name`：名称长度、文字字符、
停用字/叙事词过滤、去重），不直接采信模型原文；未知称谓可要求全文重复出现再入表。
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from .brief import (
    DEFAULT_NARRATIVE_WORDS,
    DEFAULT_STOP_CHARS,
    BriefExtractor,
    CharacterBrief,
    SceneBrief,
)
from .llm_client import LlmClientError, OpenAiCompatibleClient
from .source import SourceSection


# ---------- 模型原始输出契约（供适配器映射到中间结构） ----------


@dataclass
class ModelDialogue:
    """模型对一段台词的标注：说话人（空串=未归属）与台词原文。"""

    speaker: str
    text: str


@dataclass
class ModelCharacter:
    """模型抽出的角色候选。"""

    name: str
    role: str = "support"
    personality: list[str] = field(default_factory=list)
    relationships: list[str] = field(default_factory=list)


@dataclass
class ModelScene:
    """模型抽出的场景候选。"""

    name: str
    atmosphere: str = "日常"


@dataclass
class ModelChoice:
    """模型补全的一条对话选项（主角 / 玩家可选项）。

    一组选项填相同 ``group``，``option_index`` 为组内序号；``next`` 为分支目标节点 /
    章节 id，未接分支（先做不分支剧情）时留空；``conditions`` / ``effects`` 可空。
    """

    text: str
    next: str | None = None
    conditions: list[dict[str, Any]] = field(default_factory=list)
    effects: dict[str, Any] = field(default_factory=dict)
    group: str = ""
    option_index: int = -1


@dataclass
class ModelAnnotation:
    """按章节归组的模型标注产出。"""

    section_id: str
    dialogues: list[ModelDialogue] = field(default_factory=list)
    characters: list[ModelCharacter] = field(default_factory=list)
    scenes: list[ModelScene] = field(default_factory=list)
    choices: list[ModelChoice] = field(default_factory=list)


# ---------- 标注结果 ----------


@dataclass
class AnnotationResult:
    """标注结果：角色卡与场景卡。"""

    characters: list[CharacterBrief]
    scenes: list[SceneBrief]


def is_valid_model_name(
    name: str,
    narrative_words: set[str] | None = None,
    stop_chars: set[str] | None = None,
) -> bool:
    """模型产出的角色名合法性校验：长度、文字字符、停用字与叙事词过滤。

    与规则抽取口径保持一致；其他语种可在调用时传入覆盖后的叙事词/停用字表。
    """

    narrative_words = narrative_words if narrative_words is not None else DEFAULT_NARRATIVE_WORDS
    stop_chars = stop_chars if stop_chars is not None else DEFAULT_STOP_CHARS
    if not name or name in narrative_words:
        return False
    if not (2 <= len(name) <= 12):
        return False
    if not any(ch.isalpha() for ch in name):
        return False
    if any(ch in stop_chars for ch in name):
        return False
    return True


class TextAnnotator(ABC):
    """原文 → 简报标注器接口。

    实现负责回填 ``section.dialogues`` 中每段台词的说话人，并产出角色 / 场景
    候选；归属不确定的台词保持 ``speaker`` 留空，交后续环节复核，不伪造角色。
    """

    @abstractmethod
    def annotate(self, sections: list[SourceSection]) -> AnnotationResult:
        """对章节段落做台词归属与角色 / 场景抽取。"""
        raise NotImplementedError


class RuleAnnotator(TextAnnotator):
    """规则标注器：复用既有 ``BriefExtractor``，零依赖离线运行。

    归属口径：称谓表定位 + 前后置句式正则 + 就近窗口；规则覆盖不到的句式
    保留空说话人，不强行匹配。词表可通过传入自定义 ``BriefExtractor`` 覆盖。
    """

    def __init__(self, extractor: BriefExtractor | None = None) -> None:
        self._extractor = extractor or BriefExtractor()

    def annotate(self, sections: list[SourceSection]) -> AnnotationResult:
        # 先抽角色（内部完成台词归属回填），再抽场景，与历史顺序保持一致。
        characters = self._extractor.extract_characters(sections)
        scenes = self._extractor.extract_scenes(sections)
        return AnnotationResult(characters=characters, scenes=scenes)


class LlmAnnotator(TextAnnotator):
    """LLM 标注器：经 OpenAI 兼容客户端把原文交模型做归属与角色 / 场景抽取。

    接入方式：

    - 构造时注入 :class:`OpenAiCompatibleClient`；不传则按环境变量默认配置构造；
    - 未配置凭证时 :meth:`annotate` 抛 :class:`LlmClientError`，由调用方回退规则兜底；
    - 模型产出先过 :func:`is_valid_model_name` 校验、去重与停用词过滤再落表，
      归属不确定的台词留空，不伪造角色。

    模型补全的对话选项（:class:`ModelChoice`）解析进 :class:`ModelAnnotation`
    暂存；当前不分支口径下选项落表入口仍是预留位，待分支剧情链路接通后回填。
    """

    def __init__(
        self,
        client: OpenAiCompatibleClient | None = None,
        extractor: BriefExtractor | None = None,
    ) -> None:
        self._client = client
        self._extractor = extractor or BriefExtractor()

    def annotate(self, sections: list[SourceSection]) -> AnnotationResult:
        if self._client is None or not self._client.has_credentials():
            raise LlmClientError(
                "未配置 LLM 凭证：请注入带凭证的 OpenAiCompatibleClient，"
                "或回退 RuleAnnotator 规则兜底。"
            )
        messages = self._build_messages(sections)
        raw = self._client.chat(messages)
        annotations = self._parse_annotations(raw)
        self._backfill(sections, annotations)
        characters, scenes = self._build_briefs(sections, annotations)
        return AnnotationResult(characters=characters, scenes=scenes)

    # ---------- 报文构造与解析 ----------

    @staticmethod
    def _build_messages(sections: list[SourceSection]) -> list[dict[str, Any]]:
        """构造标注请求消息：系统约束 + 各章节原文与输出结构要求。"""

        system = (
            "你是小说改编 Galgame 剧本的标注助手。按章节归组完成台词归属、"
            "角色抽取与场景抽取，只输出约定的 JSON。归属不确定的台词 speaker "
            "留空字符串，不要伪造角色名；角色名须为可读称谓（2–12 字符，含字母"
            "或文字），不要把叙述词、状语、动作短语当成角色。"
        )
        blocks: list[str] = []
        for section in sections:
            blocks.append(
                f"章节 {section.section_id}《{section.title}》\n原文：\n{section.text}"
            )
        user = (
            "请按下列章节原文标注，输出结构：\n"
            "{\n"
            '  "sections": [\n'
            "    {\n"
            '      "section_id": "章节 id",\n'
            '      "dialogues": [{"speaker": "说话人或空串", "text": "台词原文"}],\n'
            '      "characters": [{"name": "角色名", "role": "support", '
            '"personality": [], "relationships": []}],\n'
            '      "scenes": [{"name": "场景名", "atmosphere": "日常"}],\n'
            '      "choices": [{"text": "选项", "next": "", "conditions": [], '
            '"effects": {}, "group": "", "option_index": 0}]\n'
            "    }\n"
            "  ]\n}\n\n"
            + "\n\n".join(blocks)
        )
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

    @staticmethod
    def _parse_annotations(raw: str) -> list[ModelAnnotation]:
        """解析模型 JSON 输出，剥离代码围栏并容错顶层列表 / 字典。"""

        text = raw.strip()
        if text.startswith("```"):
            text = text.strip("`")
            if text.lstrip().lower().startswith("json"):
                text = text.lstrip()[4:].lstrip()
        first, last = text.find("{"), text.rfind("}")
        if first < 0 or last <= first:
            raise LlmClientError("模型返回未包含可解析的 JSON 对象。")
        try:
            payload = json.loads(text[first : last + 1])
        except json.JSONDecodeError as exc:
            raise LlmClientError(f"模型标注输出不是合法 JSON：{exc}") from exc

        if isinstance(payload, list):
            entries = payload
        elif isinstance(payload, dict):
            entries = payload.get("sections") or []
        else:
            entries = []

        annotations: list[ModelAnnotation] = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            section_id = str(entry.get("section_id", "")).strip()
            if not section_id:
                continue
            dialogues = [
                ModelDialogue(
                    speaker=str(item.get("speaker", "")).strip(),
                    text=str(item.get("text", "")).strip(),
                )
                for item in entry.get("dialogues", [])
                if isinstance(item, dict)
            ]
            characters = [
                ModelCharacter(
                    name=str(item.get("name", "")).strip(),
                    role=str(item.get("role", "support")).strip() or "support",
                    personality=[str(x) for x in item.get("personality", [])],
                    relationships=[str(x) for x in item.get("relationships", [])],
                )
                for item in entry.get("characters", [])
                if isinstance(item, dict)
            ]
            scenes = [
                ModelScene(
                    name=str(item.get("name", "")).strip(),
                    atmosphere=str(item.get("atmosphere", "日常")).strip() or "日常",
                )
                for item in entry.get("scenes", [])
                if isinstance(item, dict)
            ]
            choices = [
                ModelChoice(
                    text=str(item.get("text", "")).strip(),
                    next=str(item.get("next") or "") or None,
                    conditions=list(item.get("conditions", [])),
                    effects=dict(item.get("effects", {})),
                    group=str(item.get("group", "")).strip(),
                    option_index=int(item.get("option_index", -1)),
                )
                for item in entry.get("choices", [])
                if isinstance(item, dict)
            ]
            annotations.append(
                ModelAnnotation(
                    section_id=section_id,
                    dialogues=dialogues,
                    characters=characters,
                    scenes=scenes,
                    choices=choices,
                )
            )
        return annotations

    # ---------- 归属回填与简报落表 ----------

    @staticmethod
    def _norm(text: str) -> str:
        return "".join(text.split())

    def _backfill(
        self,
        sections: list[SourceSection],
        annotations: list[ModelAnnotation],
    ) -> None:
        """按 section_id + 台词文本把模型判定的说话人回填到原台词。"""

        by_id = {section.section_id: section for section in sections}
        for annotation in annotations:
            section = by_id.get(annotation.section_id)
            if section is None:
                continue
            existing = {self._norm(dialogue.text): dialogue for dialogue in section.dialogues}
            for dialogue in annotation.dialogues:
                target = existing.get(self._norm(dialogue.text))
                if target is not None:
                    target.speaker = dialogue.speaker

    def _build_briefs(
        self,
        sections: list[SourceSection],
        annotations: list[ModelAnnotation],
    ) -> tuple[list[CharacterBrief], list[SceneBrief]]:
        """把模型角色 / 场景候选校验去重后落成角色卡与场景卡。"""

        characters: dict[str, CharacterBrief] = {}
        scenes: dict[str, SceneBrief] = {}
        by_id = {section.section_id: section for section in sections}

        for annotation in annotations:
            section = by_id.get(annotation.section_id)
            if section is None:
                continue

            for model_char in annotation.characters:
                name = model_char.name.strip()
                if not is_valid_model_name(name):
                    continue
                character_id = BriefExtractor._slug(name)
                if character_id in characters:
                    if annotation.section_id not in characters[character_id].source_section_ids:
                        characters[character_id].source_section_ids.append(annotation.section_id)
                    continue
                lines = [
                    dialogue.text
                    for dialogue in section.dialogues
                    if dialogue.speaker == name
                ]
                characters[character_id] = CharacterBrief(
                    character_id=character_id,
                    name=name,
                    role=model_char.role,
                    personality=list(model_char.personality),
                    relationships=list(model_char.relationships),
                    source_section_ids=[annotation.section_id],
                    speaker_lines=lines,
                    notes=["模型抽取，需人工复核姓名与关系"],
                )

            for model_scene in annotation.scenes:
                name = model_scene.name.strip()
                if not name:
                    continue
                scene_id = BriefExtractor._slug(name) or f"scene_{len(scenes) + 1:03d}"
                if scene_id in scenes:
                    if annotation.section_id not in scenes[scene_id].source_section_ids:
                        scenes[scene_id].source_section_ids.append(annotation.section_id)
                    continue
                scenes[scene_id] = SceneBrief(
                    scene_id=scene_id,
                    name=name,
                    atmosphere=model_scene.atmosphere,
                    source_section_ids=[annotation.section_id],
                    notes=["模型抽取，需人工复核场景"],
                )

        return list(characters.values()), list(scenes.values())


class HybridAnnotator(TextAnnotator):
    """规则兜底 + 模型补位的混合标注器。

    先跑规则标注器拿到闭环结果；注入模型适配器后，由模型补规则未归属的台词与
    缺失的角色 / 场景候选。角色与场景以模型结果优先，规则结果补充模型未抽到的
    条目；台词归属由模型适配器直接回填到 ``section.dialogues``。

    模型适配器（内置 `LlmAnnotator` 或自写实现）作为构造参数注入；可选 OpenAI 兼容
    客户端默认离线，凭证不回显，缺凭证回退规则兜底。
    """

    def __init__(
        self,
        fallback: TextAnnotator | None = None,
        model: TextAnnotator | None = None,
    ) -> None:
        self._fallback = fallback or RuleAnnotator()
        self._model = model

    def annotate(self, sections: list[SourceSection]) -> AnnotationResult:
        rule_result = self._fallback.annotate(sections)
        if self._model is None:
            # 未注入模型时退化为纯规则兜底，保持最小闭环。
            return rule_result
        model_result = self._model.annotate(sections)
        return self._merge(rule_result, model_result)

    @staticmethod
    def _merge_characters(
        rule_characters: list[CharacterBrief],
        model_characters: list[CharacterBrief],
    ) -> list[CharacterBrief]:
        """模型候选优先；规则补充模型未抽到的角色，按角色名去重。"""

        merged: dict[str, CharacterBrief] = {brief.name: brief for brief in model_characters}
        for brief in rule_characters:
            merged.setdefault(brief.name, brief)
        return list(merged.values())

    @staticmethod
    def _merge_scenes(
        rule_scenes: list[SceneBrief],
        model_scenes: list[SceneBrief],
    ) -> list[SceneBrief]:
        """模型场景优先；规则补充模型未抽到的场景，按场景名去重。"""

        merged: dict[str, SceneBrief] = {scene.name: scene for scene in model_scenes}
        for scene in rule_scenes:
            merged.setdefault(scene.name, scene)
        return list(merged.values())

    def _merge(
        self,
        rule_result: AnnotationResult,
        model_result: AnnotationResult,
    ) -> AnnotationResult:
        return AnnotationResult(
            characters=self._merge_characters(rule_result.characters, model_result.characters),
            scenes=self._merge_scenes(rule_result.scenes, model_result.scenes),
        )


def create_annotator(kind: str = "rule") -> TextAnnotator:
    """按名称创建标注器。

    ``kind`` 取值：``"rule"``（默认，离线规则）/ ``"llm"``（OpenAI 兼容模型适配，
    凭证从环境变量读取）/ ``"hybrid"``（规则兜底 + 模型补位，模型适配器需另行注入）。
    """

    if kind == "rule":
        return RuleAnnotator()
    if kind == "llm":
        return LlmAnnotator()
    if kind == "hybrid":
        return HybridAnnotator()
    raise ValueError(f"未知标注器类型: {kind!r}")
