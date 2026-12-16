"""格式剧本中间表示：结构化剧本行。

链路（模型与规则共用）
----------------------
原文小说 → ``NovelParser`` 切出段落/台词 → 剧本行（``ScriptLine``，模型或规则标注）
→ 审校（名称合法性 / 去重 / 停用词）→ 大纲 → 引擎节点。

为什么有这一层
--------------
台词之外，galgame 剧本还包含动作、神态、内心 OS、环境描写和建模/姿势指令。若把
这些全压进一句台词文本，下游无法区分"谁说的、哪句是动作、哪句是表情"。``ScriptLine``
把每行标成一个类型，括号内容挂到 ``parenthetical``，建模指令挂到 ``target``；模型
适配器照此结构产出并补全规则抽不全的行，规则直连仍可兜底，不绑死模型路径。

行类型
------
- ``dialogue``：角色台词，``speaker`` 为说话人，``text`` 为台词。
- ``narration``：旁白/叙述，``speaker`` 留空，``text`` 为叙述句。
- ``action``：动作描写（转身、抬手、退后），可在 ``target`` 挂 ``character_id``。
- ``emotion``：神态/表情（笑、皱眉、脸红），``target.expression`` 给表情。
- ``inner_os``：内心 OS，``speaker`` 为主角，``text`` 为心理活动。
- ``environment``：环境/场景描写，``target`` 可挂 ``background``。
- ``pose``：建模/姿势指令（站位、姿势、服装切换），``target.position/pose/outfit``。
- ``choice``：主角 / 玩家可选项，``text`` 为选项文本；一组选项共用 ``branch.group``，
  ``branch.next`` 为分支目标（未接分支时留空）。规则兜底不切分支，选项由模型 / 人工补全。

``target`` 字段约定（建模 / 场景指令，均为可选，缺省 ``None``）::

    {
        "character_id": str | None,
        "expression": str | None,
        "position": str | None,
        "pose": str | None,
        "outfit": str | None,
        "background": str | None,
        "enter": bool,            # 进场上屏标记；与 character_id 对应，模型判断谁上场
        "exit": bool,             # 退场下屏标记；与 character_id 对应，模型判断谁离场
        "render_mode": str,       # "expression" 换表情差分（默认）/ "portrait" 换整图立绘
        "portrait": str | None,   # 换立绘模式下的整图差分键（render_mode=portrait 时用）
    }

进场 / 退场指令与划线一样按 ``character_id`` 对应到具体角色；模型想让几人同时
在场就挂几条角色指令，渲染层按角色卡数量上屏，剧本层不预设出场人数。``position``
由模型自填站位参数（默认回退 ``center``），不强制限定左 / 中 / 右三档。

``branch`` 字段约定（仅 ``choice`` 行使用，分支路由信息，与建模目标分离）::

    {
        "group": str,            # 选择组键，同组选项填相同值
        "option_index": int,     # 组内序号，从 0 起
        "next": str | None,      # 目标节点 / 章节 id；未接分支留空
        "conditions": list[dict],# 选项可见条件，可空
        "effects": dict,         # 选中副作用，可空
    }
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .source import SourceSection

# ---------- 行类型枚举 ----------

LINE_DIALOGUE = "dialogue"
LINE_NARRATION = "narration"
LINE_ACTION = "action"
LINE_EMOTION = "emotion"
LINE_INNER_OS = "inner_os"
LINE_ENVIRONMENT = "environment"
LINE_POSE = "pose"
LINE_CHOICE = "choice"

LINE_TYPES = (
    LINE_DIALOGUE,
    LINE_NARRATION,
    LINE_ACTION,
    LINE_EMOTION,
    LINE_INNER_OS,
    LINE_ENVIRONMENT,
    LINE_POSE,
    LINE_CHOICE,
)

# ---------- target 指令槽位键名 ----------

TARGET_CHARACTER_ID = "character_id"
TARGET_EXPRESSION = "expression"
TARGET_POSITION = "position"
TARGET_POSE = "pose"
TARGET_OUTFIT = "outfit"
TARGET_BACKGROUND = "background"
TARGET_ENTER = "enter"
TARGET_EXIT = "exit"
TARGET_RENDER_MODE = "render_mode"
TARGET_PORTRAIT = "portrait"

#: 表现模式：换表情差分（同角色换 expression）/ 换整图立绘（换 portrait 差分键）。
RENDER_MODE_EXPRESSION = "expression"
RENDER_MODE_PORTRAIT = "portrait"
RENDER_MODES = (RENDER_MODE_EXPRESSION, RENDER_MODE_PORTRAIT)

#: 角色 target 内可叠加到节点角色卡的键（背景除外，背景单独落节点）。
CHARACTER_TARGET_KEYS = (
    TARGET_CHARACTER_ID,
    TARGET_POSITION,
    TARGET_EXPRESSION,
    TARGET_POSE,
    TARGET_OUTFIT,
    TARGET_RENDER_MODE,
    TARGET_PORTRAIT,
)

# 内心 OS 提示词：命中倾向判为心理活动（规则粗标，模型可复核改判）。
_OS_HINTS = ("心想", "暗想", "寻思", "暗道", "寻思着", "OS", "内心")
# 神态提示词：命中倾向判为表情。
_EMOTION_HINTS = (
    "笑", "皱眉", "瞪", "脸红", "低头", "抬头", "咬牙", "撇嘴", "一愣",
)


@dataclass
class ScriptLine:
    """一行结构化剧本。

    属性:
        line_id: 行内唯一标识，``{section_id}__{index}``。
        line_type: 见模块级行类型枚举。
        speaker: 说话人；旁白/动作/环境行可留空。
        text: 展示文本（台词或叙述/动作/OS 正文）。
        parenthetical: 括号内原文（动作/神态/OS 原始措辞），分类后由 line_type 与 target 表达。
        target: 建模/场景指令，见模块 docstring 的 target 约定。
        branch: 分支路由信息，仅 ``choice`` 行使用，见模块 docstring 的 branch 约定。
        source_section: 来源段落 ``section_id``。
        meta: 扩展信息（置信度、是否待复核、来源标记等）。
    """

    line_id: str
    line_type: str
    speaker: str = ""
    text: str = ""
    parenthetical: str = ""
    target: dict[str, Any] = field(default_factory=dict)
    branch: dict[str, Any] = field(default_factory=dict)
    source_section: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "line_id": self.line_id,
            "line_type": self.line_type,
            "speaker": self.speaker,
            "text": self.text,
            "parenthetical": self.parenthetical,
            "target": dict(self.target),
            "branch": dict(self.branch),
            "source_section": self.source_section,
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScriptLine":
        return cls(
            line_id=data["line_id"],
            line_type=data["line_type"],
            speaker=data.get("speaker", ""),
            text=data.get("text", ""),
            parenthetical=data.get("parenthetical", ""),
            target=dict(data.get("target", {})),
            branch=dict(data.get("branch", {})),
            source_section=data.get("source_section", ""),
            meta=dict(data.get("meta", {})),
        )


def is_valid_line_type(line_type: str) -> bool:
    """判断行类型是否在枚举内。"""

    return line_type in LINE_TYPES


def _classify_parenthetical(content: str) -> str:
    """括号内容粗分类：内心 OS / 神态 / 动作。规则只做兜底，模型可复核改判。"""

    if any(hint in content for hint in _OS_HINTS):
        return LINE_INNER_OS
    if any(hint in content for hint in _EMOTION_HINTS):
        return LINE_EMOTION
    return LINE_ACTION


def build_script_lines(sections: list[SourceSection]) -> list[ScriptLine]:
    """规则兜底生成结构化剧本行。

    保守口径：引号台词落成 ``dialogue`` 行（说话人回填自标注结果），其余叙述落成
    ``narration`` 行；括号片段粗分为动作/神态/OS 子行，``parenthetical`` 保留原文。
    环境描写、建模姿势指令规则层不硬判，留空待模型适配器补全；对话选项（``choice``）
    规则层不切分支，一律由模型 / 人工补全；归属不确定的台词说话人留空，不伪造角色。
    """

    lines: list[ScriptLine] = []
    for section in sections:
        index = 0

        # 叙述行：段落正文整体作为旁白，括号动作/神态/OS 随后拆成子行。
        narration_text = section.text.strip()
        if narration_text:
            lines.append(
                ScriptLine(
                    line_id=f"{section.section_id}__{index:03d}",
                    line_type=LINE_NARRATION,
                    text=narration_text,
                    source_section=section.section_id,
                    meta={"fallback": True},
                )
            )
            index += 1

        for dialogue in section.dialogues:
            lines.append(
                ScriptLine(
                    line_id=f"{section.section_id}__{index:03d}",
                    line_type=LINE_DIALOGUE,
                    speaker=dialogue.speaker,
                    text=dialogue.text,
                    source_section=section.section_id,
                    meta={"fallback": True},
                )
            )
            index += 1

        # 括号片段粗标为独立子行（动作/神态/OS），原文挂 parenthetical。
        for parenthetical in _extract_parentheticals(section.text):
            line_type = _classify_parenthetical(parenthetical)
            lines.append(
                ScriptLine(
                    line_id=f"{section.section_id}__{index:03d}",
                    line_type=line_type,
                    parenthetical=parenthetical,
                    text=parenthetical,
                    source_section=section.section_id,
                    meta={"fallback": True, "coarse": True},
                )
            )
            index += 1

    return lines


def _extract_parentheticals(text: str) -> list[str]:
    """抽取中文圆括号（）与英文圆括号 () 内的片段。"""

    collected: list[str] = []
    pairs = (("（", "）"), ("(", ")"))
    for open_ch, close_ch in pairs:
        start = 0
        while True:
            left = text.find(open_ch, start)
            if left < 0:
                break
            right = text.find(close_ch, left + 1)
            if right < 0:
                break
            content = text[left + 1 : right].strip()
            if content:
                collected.append(content)
            start = right + 1
    return collected


#: 一条示例剧本行，供模型适配器对照结构产出。
EXAMPLE_SCRIPT_LINE: dict[str, Any] = {
    "line_id": "section_001__002",
    "line_type": LINE_EMOTION,
    "speaker": "沈青",
    "text": "（微微一笑）",
    "parenthetical": "微微一笑",
    "target": {"character_id": "shen_qing", "expression": "smile", "position": "center"},
    "source_section": "section_001",
    "meta": {"fallback": False, "coarse": False},
}

#: 一条示例进场指令行：角色上屏并由模型给站位；多人在场时为每名角色各挂一条。
EXAMPLE_ENTER_LINE: dict[str, Any] = {
    "line_id": "section_001__003",
    "line_type": LINE_ACTION,
    "speaker": "沈青",
    "text": "沈青走到画面左侧",
    "parenthetical": "",
    "target": {
        "character_id": "shen_qing",
        "enter": True,
        "position": "left",
        "render_mode": "expression",
        "expression": "neutral",
    },
    "source_section": "section_001",
    "meta": {"fallback": False, "coarse": False},
}

#: 一条示例对话选项行；同组选项共用 ``branch.group``，未接分支时 ``next`` 留空。
EXAMPLE_CHOICE_LINE: dict[str, Any] = {
    "line_id": "section_001__010",
    "line_type": LINE_CHOICE,
    "speaker": "",
    "text": "留下来听她把话说完",
    "parenthetical": "",
    "target": {},
    "branch": {"group": "reply_001", "option_index": 0, "next": "scene_stay", "conditions": [], "effects": {}},
    "source_section": "section_001",
    "meta": {"fallback": False, "coarse": False},
}
