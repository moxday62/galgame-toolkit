"""剧本审查中间表示：逐条复核归属 / 类型 / 文本，记录改判与确认状态。

定位
----
格式化剧本（:class:`~galgame_toolkit.story_builder.draft.ScriptDraft`）生成后，
进入审查环节：由规则自检、模型适配器或人工逐条复核。审查围绕**剧本情景表达**
展开——小说靠叙述铺陈心理与背景，剧本靠对白、动作、神态、内心 OS、环境分镜
推进，二者艺术手法不同；审查只标注"是否符合剧本表达"与需要改判之处，不自动
替作者改写文本。

审查状态
--------
- ``pending``：待复核（规则自检发现疑点，或尚未处理）。
- ``confirmed``：确认通过，保留原行。
- ``changed``：已按建议改判，``suggested`` 覆盖行字段后保留。
- ``rejected``：不采纳，生成时剔除该行。

解耦约束
--------
审查器接口 :class:`ScriptReviewer` 可替换：规则实现离线兜底，模型适配器经可选
OpenAI 兼容客户端接入（配置驱动、默认离线，凭证不回显，缺凭证回退规则自检）。
审查记录与剧本结构分离，下游生成只依赖 :class:`ReviewPass` 的状态与建议。
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable

from .draft import ScriptDraft
from .llm_client import LlmClientError, OpenAiCompatibleClient
from .scriptline import LINE_CHOICE, LINE_DIALOGUE, ScriptLine, is_valid_line_type

# ---------- 审查原则（剧本情景表达） ----------

REVIEW_CRITERIA: list[dict[str, str]] = [
    {
        "key": "dialogue_is_spoken",
        "label": "台词须为角色口头说出",
        "hint": "引号内角色对白归入 dialogue；小说式叙述不要误标成台词。",
    },
    {
        "key": "narration_is_voiceover",
        "label": "旁白只做场景 / 情节交代",
        "hint": "叙述句归入 narration，不塞进对话框；长段小说描写需在剧本侧压缩为短句或对白。",
    },
    {
        "key": "action_emotion_untagged",
        "label": "动作 / 神态 / OS 不压进台词",
        "hint": "动作、神态、内心 OS 拆成独立行并挂角色，建模指令进 target，不混入台词文本。",
    },
    {
        "key": "speaker_match",
        "label": "归属角色符合情景",
        "hint": "台词说话人与上下文角色一致；错配归属需改判，归属不确定留空交复核，不伪造角色。",
    },
    {
        "key": "medium_adaptation",
        "label": "小说手法适配剧本表达",
        "hint": "剧本以对白、动作、神态、OS、环境分镜推进；小说的心理描写、背景铺陈需转成可演出的行，审查时标注是否需要改写。",
    },
]

# ---------- 审查状态 ----------

REVIEW_PENDING = "pending"
REVIEW_CONFIRMED = "confirmed"
REVIEW_CHANGED = "changed"
REVIEW_REJECTED = "rejected"
REVIEW_STATUSES = (
    REVIEW_PENDING,
    REVIEW_CONFIRMED,
    REVIEW_CHANGED,
    REVIEW_REJECTED,
)

#: 改判建议允许覆盖的行字段，避免审查记录写入非法键。
_SUGGESTABLE_FIELDS = ("line_type", "speaker", "text", "parenthetical", "target")


@dataclass
class LineReview:
    """对单条结构化行的审查记录。

    Attributes:
        line_id: 对应 ``ScriptLine.line_id``。
        status: 审查状态，见模块级 ``REVIEW_*`` 常量。
        notes: 审查意见（为什么保留 / 改判 / 剔除，或需要人工复核的点）。
        reviewer: 审查来源标记（``rule`` / ``model`` / ``human``）。
        suggested: 改判建议，仅允许 :data:`_SUGGESTABLE_FIELDS` 中的键。
        criteria: 命中的审查原则 key 列表（见 :data:`REVIEW_CRITERIA`）。
    """

    line_id: str
    status: str = REVIEW_PENDING
    notes: str = ""
    reviewer: str = "rule"
    suggested: dict[str, Any] = field(default_factory=dict)
    criteria: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "line_id": self.line_id,
            "status": self.status,
            "notes": self.notes,
            "reviewer": self.reviewer,
            "suggested": dict(self.suggested),
            "criteria": list(self.criteria),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LineReview":
        return cls(
            line_id=str(data["line_id"]),
            status=data.get("status", REVIEW_PENDING),
            notes=data.get("notes", ""),
            reviewer=data.get("reviewer", "rule"),
            suggested=dict(data.get("suggested", {})),
            criteria=list(data.get("criteria", [])),
        )

    def clean_suggested(self) -> dict[str, Any]:
        """过滤建议字段，只保留可覆盖的行字段。"""

        return {
            key: value
            for key, value in self.suggested.items()
            if key in _SUGGESTABLE_FIELDS
        }


@dataclass
class ReviewPass:
    """一整轮审查记录：逐行意见、改判建议与整体确认状态。"""

    draft_title: str
    reviews: dict[str, LineReview] = field(default_factory=dict)
    criteria: list[dict[str, str]] = field(default_factory=lambda: list(REVIEW_CRITERIA))
    reviewer_kind: str = "rule"

    def review_line(
        self,
        line_id: str,
        status: str = REVIEW_PENDING,
        notes: str = "",
        reviewer: str | None = None,
        suggested: dict[str, Any] | None = None,
        criteria: list[str] | None = None,
    ) -> LineReview:
        """登记（或更新）一条行审查记录。"""

        if status not in REVIEW_STATUSES:
            raise ValueError(f"非法审查状态: {status!r}")
        review = LineReview(
            line_id=line_id,
            status=status,
            notes=notes,
            reviewer=reviewer or self.reviewer_kind,
            suggested=dict(suggested or {}),
            criteria=list(criteria or []),
        )
        self.reviews[line_id] = review
        return review

    def get(self, line_id: str) -> LineReview | None:
        return self.reviews.get(line_id)

    def pending_line_ids(self) -> list[str]:
        return [line_id for line_id, review in self.reviews.items() if review.status == REVIEW_PENDING]

    def rejected_line_ids(self) -> list[str]:
        return [line_id for line_id, review in self.reviews.items() if review.status == REVIEW_REJECTED]

    def confirmed_count(self) -> int:
        return sum(1 for review in self.reviews.values() if review.status in (REVIEW_CONFIRMED, REVIEW_CHANGED))

    def is_confirmed(self, total_lines: int) -> bool:
        """全部行均已确认或改判，且没有待复核 / 剔除记录之外的遗漏。"""

        if total_lines <= 0:
            return False
        return (
            len(self.reviews) == total_lines
            and not self.pending_line_ids()
            and self.confirmed_count() == total_lines
        )

    def apply_to_draft(
        self,
        draft: ScriptDraft,
        confirmed_only: bool = True,
    ) -> tuple[ScriptDraft, list[str]]:
        """把审查结论回写到剧本，返回新剧本与被剔除的 ``line_id`` 列表。

        Args:
            draft: 待应用的格式化剧本（不修改原对象）。
            confirmed_only: 为真时，未登记或待复核的行不进入生成；为假时保留
                待复核行，仅剔除被 ``rejected`` 的行。
        """

        kept_chapters = []
        dropped: list[str] = []

        for chapter in draft.chapters:
            kept_lines: list[ScriptLine] = []
            for line in chapter.lines:
                review = self.reviews.get(line.line_id)
                status = review.status if review else REVIEW_PENDING

                if status == REVIEW_REJECTED:
                    dropped.append(line.line_id)
                    continue
                if status == REVIEW_PENDING and confirmed_only:
                    dropped.append(line.line_id)
                    continue
                if status == REVIEW_CHANGED and review is not None:
                    line = self._apply_suggestion(line, review)
                kept_lines.append(line)

            kept_chapters.append(
                _clone_chapter(chapter, kept_lines)
            )

        applied = ScriptDraft(
            title=draft.title,
            chapters=kept_chapters,
            characters=list(draft.characters),
            scenes=list(draft.scenes),
            source_document=draft.source_document,
            notes=list(draft.notes),
            schema_version=draft.schema_version,
        )
        return applied, dropped

    @staticmethod
    def _apply_suggestion(line: ScriptLine, review: LineReview) -> ScriptLine:
        suggestion = review.clean_suggested()
        if not suggestion:
            return line
        # 改判行类型须落在合法枚举内；非法值不回写，避免落出无法校验的结构。
        if "line_type" in suggestion and not is_valid_line_type(str(suggestion["line_type"])):
            suggestion.pop("line_type")
        if not suggestion:
            return line
        merged = line.to_dict()
        merged.update(suggestion)
        return ScriptLine.from_dict(merged)

    def to_dict(self) -> dict[str, Any]:
        return {
            "draft_title": self.draft_title,
            "reviewer_kind": self.reviewer_kind,
            "criteria": list(self.criteria),
            "reviews": [review.to_dict() for review in self.reviews.values()],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ReviewPass":
        reviews = [LineReview.from_dict(item) for item in data.get("reviews", [])]
        return cls(
            draft_title=str(data.get("draft_title", "")),
            reviews={review.line_id: review for review in reviews},
            criteria=list(data.get("criteria", REVIEW_CRITERIA)),
            reviewer_kind=data.get("reviewer_kind", "rule"),
        )


def _clone_chapter(chapter: Any, lines: list[ScriptLine]) -> Any:
    """复制章节并替换行列表，保持其余章节字段不变。"""

    from .draft import DraftChapter

    return DraftChapter(
        chapter_id=chapter.chapter_id,
        title=chapter.title,
        lines=lines,
        source_section=chapter.source_section,
        scene_id=chapter.scene_id,
        tags=list(chapter.tags),
    )


# ---------- 审查器接口 ----------


class ScriptReviewer(ABC):
    """剧本审查器接口。实现负责逐条复核并返回 :class:`ReviewPass`。"""

    @abstractmethod
    def review(self, draft: ScriptDraft) -> ReviewPass:
        """对格式化剧本做一轮审查，返回逐行审查记录。"""

        raise NotImplementedError


class RuleReviewer(ScriptReviewer):
    """规则自检：离线跑保守检查，只标疑点，不自动改判归属。

    检查项：空文本、台词未归属、行类型非法、动作 / 神态 / OS 缺少可演出内容、
    选项未登记分组。其余行默认确认通过；疑点行标 ``pending`` 并注明原则，交模型或
    人工复核。选项未接分支（``next`` 留空）属当前不分支口径，不判为疑点。
    """

    def review(self, draft: ScriptDraft) -> ReviewPass:
        review_pass = ReviewPass(draft_title=draft.title, reviewer_kind="rule")
        for line in draft.all_lines():
            notes: list[str] = []
            criteria: list[str] = []

            if not line.text.strip() and not line.parenthetical.strip():
                notes.append("行内容为空，需补充或剔除。")
                criteria.append("medium_adaptation")
            if line.line_type == LINE_DIALOGUE and not line.speaker.strip():
                notes.append("台词未归属说话人，需确认角色或留空待复核。")
                criteria.append("speaker_match")
            if not is_valid_line_type(line.line_type):
                notes.append(f"行类型非法：{line.line_type!r}。")
            if line.line_type in ("emotion", "action", "inner_os") and not line.target:
                notes.append("动作 / 神态 / OS 行未挂建模目标，建议补角色或表情指令。")
                criteria.append("action_emotion_untagged")
            if line.line_type == "environment" and not (line.target or {}).get("background"):
                notes.append("环境描写行未挂背景目标，建议在 target.background 标注场景卡。")
                criteria.append("action_emotion_untagged")
            if line.line_type == "pose" and not any(
                (line.target or {}).get(key) for key in ("position", "pose", "outfit")
            ):
                notes.append("姿势指令行未挂站位 / 姿势 / 服装，建议在 target 补充建模目标。")
                criteria.append("action_emotion_untagged")
            if line.line_type == LINE_CHOICE and line.text.strip() and not (line.branch or {}).get("group"):
                notes.append("对话选项未登记分组，后续做分支时同组选项需共用 branch.group。")
                criteria.append("medium_adaptation")

            status = REVIEW_PENDING if notes else REVIEW_CONFIRMED
            review_pass.review_line(
                line.line_id,
                status=status,
                notes="；".join(notes),
                criteria=criteria,
            )
        return review_pass


class LlmReviewer(ScriptReviewer):
    """模型审查器：经 OpenAI 兼容客户端逐条复核格式化剧本。

    接入方式与 :class:`LlmAnnotator` 一致：构造时注入客户端，不传则按环境变量
    默认配置；未配置凭证时 :meth:`review` 抛 :class:`LlmClientError`，由调用方
    回退规则自检。模型产出经合法性校验后再落回 :class:`ReviewPass`：

    - ``confirmed`` 通过保留原行；``changed`` 按 ``suggested`` 改判（仅可覆盖行字段）；
    - ``rejected`` 不采纳剔除；``pending`` 存疑交人工复核；
    - 模型编造的不存在 ``line_id`` 不予登记。

    注入窗口（均为可选，不传走默认准则与默认模板）：

    - ``criteria``：覆盖审查准则表；审查提示词由该表派生，避免准则与提示词脱钩；
    - ``system_prompt``：覆盖默认系统提示词；``message_builder``：整体替换报文
      构造（返回 OpenAI 风格 ``messages`` 列表），便于换语种 / 协议 / 提示词策略。
    """

    def __init__(
        self,
        client: OpenAiCompatibleClient | None = None,
        *,
        criteria: list[dict[str, str]] | None = None,
        system_prompt: str | None = None,
        message_builder: Callable[[ScriptDraft], list[dict[str, Any]]] | None = None,
    ) -> None:
        self._client = client or OpenAiCompatibleClient()
        self._criteria = list(criteria) if criteria is not None else list(REVIEW_CRITERIA)
        self._system_prompt = system_prompt
        self._message_builder = message_builder

    def review(self, draft: ScriptDraft) -> ReviewPass:
        if self._client is None or not self._client.has_credentials():
            raise LlmClientError(
                "未配置 LLM 凭证：请注入带凭证的 OpenAiCompatibleClient，"
                "或回退 RuleReviewer 规则自检。"
            )
        messages = self._build_messages(draft)
        raw = self._client.chat(messages)
        reviews = self._parse_reviews(raw)

        review_pass = ReviewPass(
            draft_title=draft.title,
            reviewer_kind="model",
            criteria=self._criteria,
        )
        known_ids = {line.line_id for line in draft.all_lines()}
        for item in reviews:
            if not isinstance(item, dict):
                continue
            line_id = str(item.get("line_id", ""))
            if line_id not in known_ids:
                continue
            status = str(item.get("status", REVIEW_PENDING))
            if status not in REVIEW_STATUSES:
                status = REVIEW_PENDING
            suggested = {
                key: value
                for key, value in (item.get("suggested") or {}).items()
                if key in _SUGGESTABLE_FIELDS
            }
            review_pass.review_line(
                line_id,
                status=status,
                notes=str(item.get("notes", "")),
                reviewer="model",
                suggested=suggested,
                criteria=list(item.get("criteria") or []),
            )
        return review_pass

    # ---------- 报文构造与解析 ----------

    def _default_system_prompt(self) -> str:
        """由注入的准则表派生系统提示词，保证准则与提示词不脱钩。"""

        principles = "；".join(
            f"{item.get('label', '')}（{item.get('hint', '')}）"
            for item in self._criteria
        )
        return (
            "你是 Galgame 剧本审查助手。按剧本情景表达逐条复核结构化行："
            f"{principles}。状态取值：confirmed 通过；changed 需改判并在 suggested "
            "写允许字段；rejected 不采纳剔除；pending 存疑待人工。suggested 只能含 "
            "line_type / speaker / text / parenthetical / target。"
        )

    def _build_messages(self, draft: ScriptDraft) -> list[dict[str, Any]]:
        """构造审查请求消息：审查原则 + 剧本逐行清单与输出结构。

        注入 ``message_builder`` 时整体委托；否则用默认模板，系统提示词可被
        ``system_prompt`` 覆盖，准则条目由注入的 ``criteria`` 派生进提示词。
        """

        if self._message_builder is not None:
            return self._message_builder(draft)
        system = self._system_prompt or self._default_system_prompt()
        lines: list[str] = []
        for line in draft.all_lines():
            parenthetical = f"（{line.parenthetical}）" if line.parenthetical else ""
            lines.append(f"{line.line_id} [{line.line_type}] {line.speaker}: {line.text}{parenthetical}")
        user = (
            "请逐条复核下列剧本行，输出结构：\n"
            '{"reviews": [{"line_id": "行 id", "status": "confirmed", '
            '"notes": "意见", "suggested": {"speaker": "..."}, "criteria": []}]}\n\n'
            + "\n".join(lines)
        )
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

    @staticmethod
    def _as_list(value: Any) -> list[Any]:
        """None / 非列表字段兜底为空列表；模型常把空数组字段返回 null。"""

        return list(value) if isinstance(value, list) else []

    @staticmethod
    def _parse_reviews(raw: str) -> list[dict[str, Any]]:
        """解析模型审查 JSON，剥离代码围栏并容错顶层列表 / 字典。

        解析期任何非 :class:`LlmClientError` 异常都归一化为 :class:`LlmClientError`，
        保证调用方按 LLM 错误兜底。
        """

        try:
            return LlmReviewer._parse_reviews_inner(raw)
        except LlmClientError:
            raise
        except Exception as exc:
            raise LlmClientError(f"模型审查输出解析失败：{exc}") from exc

    @staticmethod
    def _parse_reviews_inner(raw: str) -> list[dict[str, Any]]:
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
            raise LlmClientError(f"模型审查输出不是合法 JSON：{exc}") from exc

        if isinstance(payload, list):
            entries = payload
        elif isinstance(payload, dict):
            entries = LlmReviewer._as_list(payload.get("reviews"))
        else:
            entries = []
        return [item for item in entries if isinstance(item, dict)]


def create_reviewer(kind: str = "rule") -> ScriptReviewer:
    """按名称创建审查器。``rule`` 离线规则自检；``llm`` 为 OpenAI 兼容模型适配。"""

    if kind == "rule":
        return RuleReviewer()
    if kind == "llm":
        return LlmReviewer()
    raise ValueError(f"未知审查器类型: {kind!r}")
