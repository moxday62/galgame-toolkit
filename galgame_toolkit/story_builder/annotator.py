"""文本标注器抽象：把原始章节段落标注为角色 / 场景简报。

规则实现是默认的离线兜底；LLM 实现由外部自写适配器接入——库内不内置厂商
SDK、不持有 API key、也不把模型调用写进引擎循环。两条路径都填写同一套中间
结构（``CharacterBrief`` / ``SceneBrief`` / ``DialogueLine``），下游 builder
与 adapter 不感知标注来源，可按需要替换规则、模型或混合适配器。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from .brief import BriefExtractor, CharacterBrief, SceneBrief
from .source import SourceSection


@dataclass
class AnnotationResult:
    """标注结果：角色卡与场景卡。"""

    characters: list[CharacterBrief]
    scenes: list[SceneBrief]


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
    保留空说话人，不强行匹配。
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

    真实接入时继承本类或直接实现 :class:`TextAnnotator`：把模型对段落的划线
    结果（台词 / 旁白 / 说话人 / 角色候选）回填到 ``DialogueLine.speaker``，并
    构造 ``CharacterBrief`` / ``SceneBrief``；模型产出应再经规则合法性校验
    （名称长度、去重、停用词过滤）后落表，不直接采信。

    库内不内置厂商 SDK、不把模型调用写进引擎循环，API key 由调用方通过配置
    或环境变量注入；本占位实现不做任何网络请求。
    """

    def annotate(self, sections: list[SourceSection]) -> AnnotationResult:
        raise NotImplementedError(
            "LlmAnnotator 为占位：请外部实现 TextAnnotator 适配器后传入；"
            "库内不内置模型调用与 API key。"
        )


def create_annotator(kind: str = "rule") -> TextAnnotator:
    """按名称创建标注器。

    ``kind`` 取值：``"rule"``（默认，离线规则）/ ``"llm"``（占位，待外部实现）。
    """

    if kind == "rule":
        return RuleAnnotator()
    if kind == "llm":
        return LlmAnnotator()
    raise ValueError(f"未知标注器类型: {kind!r}")
