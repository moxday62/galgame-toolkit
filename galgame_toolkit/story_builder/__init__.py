"""小说到 Galgame 剧情脚本的离线改编层。"""

from .adapter import AdaptResult, NovelAdapter
from .adapter_interface import PlaceholderStoryAdapter, StoryAdapter
from .annotator import (
    AnnotationResult,
    LlmAnnotator,
    RuleAnnotator,
    TextAnnotator,
    create_annotator,
)
from .art_request import CharacterArtRequest, NodeArtRequest, SceneArtRequest
from .brief import CharacterBrief, PlotPoint, SceneBrief
from .builder import OutlineBuilder
from .exporter import StoryExporter
from .outline import StoryOutline
from .quiz import QuizOption, QuizQuestion
from .source import SourceDocument, SourceSection, NovelParser

__all__ = [
    "SourceDocument",
    "SourceSection",
    "NovelParser",
    "CharacterBrief",
    "PlotPoint",
    "SceneBrief",
    "StoryOutline",
    "OutlineBuilder",
    "NovelAdapter",
    "AdaptResult",
    "StoryExporter",
    "StoryAdapter",
    "PlaceholderStoryAdapter",
    "TextAnnotator",
    "RuleAnnotator",
    "LlmAnnotator",
    "AnnotationResult",
    "create_annotator",
    "QuizOption",
    "QuizQuestion",
    "CharacterArtRequest",
    "NodeArtRequest",
    "SceneArtRequest",
]
