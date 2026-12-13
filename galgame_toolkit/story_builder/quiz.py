"""问答选项与反馈节点模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class QuizOption:
    """单个答题选项。"""

    text: str
    next: str
    is_correct: bool = False
    feedback: str = ""
    effects: dict[str, Any] = field(default_factory=dict)
    effects_after: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "next": self.next,
            "is_correct": self.is_correct,
            "feedback": self.feedback,
            "effects": self.effects,
            "effects_after": self.effects_after,
        }


@dataclass
class QuizQuestion:
    """剧情节点中的问答题。"""

    question_id: str
    question: str
    options: list[QuizOption] = field(default_factory=list)
    explanation: str = ""
    difficulty: str = "normal"
    tags: list[str] = field(default_factory=list)

    def correct_option(self) -> QuizOption | None:
        for option in self.options:
            if option.is_correct:
                return option
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "question": self.question,
            "options": [option.to_dict() for option in self.options],
            "explanation": self.explanation,
            "difficulty": self.difficulty,
            "tags": self.tags,
        }
