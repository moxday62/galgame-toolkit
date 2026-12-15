"""文本标注器抽象与模型标注契约。

规则实现是默认的离线兜底；模型（LLM）实现由外部自写适配器接入——库内不内置厂商
SDK、不持有 API key、也不把模型调用写进引擎循环。两条路径都填写同一套中间结构
（``CharacterBrief`` / ``SceneBrief`` / ``DialogueLine``），下游 builder 与 adapter
不感知标注来源，可按需要替换规则、模型或混合适配器。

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
    """LLM 标注器占位。

    真实接入时继承本类或直接实现 :class:`TextAnnotator`：

    1. 按 :class:`ModelDialogue` / :class:`ModelCharacter` / :class:`ModelScene` /
       :class:`ModelChoice` 组织模型输出，回填 ``DialogueLine.speaker`` 并构造
       ``CharacterBrief`` / ``SceneBrief``，选项按 ``group`` 成组登记；
    2. 模型产出经 :func:`is_valid_model_name` 校验、去重与停用词过滤后落表，
       不直接采信；归属不确定的台词留空交人工复核。

    库内不内置厂商 SDK、不把模型调用写进引擎循环，API key 由调用方通过配置
    或环境变量注入；本占位实现不做任何网络请求。
    """

    def annotate(self, sections: list[SourceSection]) -> AnnotationResult:
        raise NotImplementedError(
            "LlmAnnotator 为占位：请外部实现 TextAnnotator 适配器后传入；"
            "库内不内置模型调用与 API key。"
        )


class HybridAnnotator(TextAnnotator):
    """规则兜底 + 模型补位的混合标注器。

    先跑规则标注器拿到闭环结果；注入模型适配器后，由模型补规则未归属的台词与
    缺失的角色 / 场景候选。角色与场景以模型结果优先，规则结果补充模型未抽到的
    条目；台词归属由模型适配器直接回填到 ``section.dialogues``。

    库内不内置模型调用、不持 key、不发网络请求；模型适配器作为构造参数注入。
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

    ``kind`` 取值：``"rule"``（默认，离线规则）/ ``"llm"``（占位，待外部实现）/
    ``"hybrid"``（规则兜底 + 模型补位，模型适配器需另行注入）。
    """

    if kind == "rule":
        return RuleAnnotator()
    if kind == "llm":
        return LlmAnnotator()
    if kind == "hybrid":
        return HybridAnnotator()
    raise ValueError(f"未知标注器类型: {kind!r}")
