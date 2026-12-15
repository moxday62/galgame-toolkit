"""小说改编所需的角色与场景简报。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
import re
import unicodedata

from .source import DialogueLine, SourceSection


# 常见身份/亲属称谓（默认中文表）；项目专属人名或其他语种称谓应在构造抽取器时
# 覆盖 ``appellations``，或在 LLM 适配器 / 配置层补充。
DEFAULT_APPELLATIONS = {
    "少年", "少女", "男子", "女子", "青年", "老人", "男孩", "女孩",
    "老师", "同学", "客人", "路人", "老板", "店员", "仆人", "婆婆",
    "公公", "大叔", "大婶", "四叔", "四婶", "卫老婆子",
}

# 说话人谓语：称谓后接这些言说动词时，前/后片段才可能是说话人。
# 只收真正的“说/问/答/喊/笑/骂”类动词；语气状语（低声/高声…）单独列为
# ``DEFAULT_SPEECH_ADVERBS``，不进正则，避免把状语粘连片段误判成人名。
DEFAULT_SPEECH_VERBS = (
    "说道", "说", "问道", "问", "答道", "答", "喊道", "喊", "叫道", "叫",
    "笑道", "笑", "骂道", "骂", "追问", "回答", "解释", "补充", "嘀咕", "嚷",
)

# 语气/方式状语副词：出现在动词前修饰说话语气，不是人名。捕获片段命中任一即拒。
DEFAULT_SPEECH_ADVERBS = (
    "低声", "高声", "轻声", "冷冷", "淡淡", "暗暗", "偷偷", "悄悄",
    "连忙", "赶紧", "忽然", "急忙", "秘密", "极秘密",
)

# 常见动作动词短语：说话人前后粘连的动作描写，不是人名。捕获片段命中任一即拒。
DEFAULT_ACTION_VERBS = (
    "抬起", "抬头", "站起", "起身", "转身", "回头", "低头", "点头", "摇头",
    "上前", "退后", "坐下", "抬手", "挥手", "皱眉", "开口", "张口", "皱眉",
)

def _compile_speaker_patterns(verbs: tuple[str, ...]):
    """按言说动词表编译前/后归属正则；动词逐个转义，避免自定义词含正则特殊字符。"""

    verb_alt = "|".join(re.escape(verb) for verb in verbs)
    before = re.compile(
        r'(?P<name>[^\W\d_]{2,12})(?:' + verb_alt + r')[道着了过着]?[：:]?[“「"]?'
    )
    after = re.compile(
        r'[”」"][的了]?(?P<name>[^\W\d_]{2,12})(?:' + verb_alt + r")"
    )
    return before, after


# 称谓在前：林晚说：“…” / 少年道“…”；称谓在后：“…”她答道。
# 名字字符类用通用文字字符（字母/汉字/假名等），不再限定汉字；捕获后再按停用字过滤。
_SPEAKER_BEFORE, _SPEAKER_AFTER = _compile_speaker_patterns(DEFAULT_SPEECH_VERBS)

# 叙述环境、方位、时间、常见动作短语：不作为角色候选。
DEFAULT_NARRATIVE_WORDS = {
    "系统", "旁白", "主角", "旧书", "书店", "雨水", "屋檐", "身后", "巷口",
    "书页", "旧地图", "钟楼", "城市", "边缘", "长街", "雨夜", "雾里", "钟声",
    "门口", "房间", "屋里", "窗外", "路上", "手里", "面前", "身后", "旁边",
    "第二天", "第三天", "下午", "傍晚", "夜里", "早晨", "午饭", "年底",
    "我们", "你们", "他们", "自己", "这个", "那个", "这里", "那里", "什么",
    "大家", "众人", "两人", "三人", "一人", "有人", "别人", "人家",
}

# 虚词/副词/代词/方位/连词/语气字：名字片段含这些字通常是状语或动词短语，不是人名/称谓。
DEFAULT_STOP_CHARS = set(
    "地得着了过着后却也就又很太正已便才先再最被把将向从对在给让叫使"
    "她他它这那一不没且而要淡定问答说哭笑骂看听想知道"
    "之的得其此怎谁多处各吞吐寒暄切简洁赶紧工短今昨内外上下中左右旁"
    "者所然焉哉乎矣若如似像比顺朝往由自到于为虽但竟偏仅刚忽渐反倒"
    "共同跟和与及或并因故只还曾都复乃即若则焉耳"
    "高低清淡声响步脚问应嚷追嘀咕回解释充补道喊叫嚷"
    "你我按哪咋俺您咱们谁某些个又亦且兼或倘若"
)

# 命中即判为夜晚氛围的环境词（默认中文）；其他语种可在构造抽取器时覆盖。
DEFAULT_NIGHT_WORDS = ("夜", "灯", "月光")


@dataclass
class CharacterBrief:
    """角色设定卡。"""

    character_id: str
    name: str
    role: str = "support"
    personality: list[str] = field(default_factory=list)
    relationships: list[str] = field(default_factory=list)
    dialogue_style: str = "自然日常"
    source_section_ids: list[str] = field(default_factory=list)
    speaker_lines: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "character_id": self.character_id,
            "name": self.name,
            "role": self.role,
            "personality": self.personality,
            "relationships": self.relationships,
            "dialogue_style": self.dialogue_style,
            "source_section_ids": self.source_section_ids,
            "speaker_lines": self.speaker_lines,
            "notes": self.notes,
        }


@dataclass
class SceneBrief:
    """场景设定卡。"""

    scene_id: str
    name: str
    atmosphere: str = "日常"
    source_section_ids: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "scene_id": self.scene_id,
            "name": self.name,
            "atmosphere": self.atmosphere,
            "source_section_ids": self.source_section_ids,
            "notes": self.notes,
        }


@dataclass
class PlotPoint:
    """大纲中的一个剧情点。"""

    point_id: str
    title: str
    summary: str
    section_id: str
    characters: list[str] = field(default_factory=list)
    dialogues: list[dict[str, str]] = field(default_factory=list)
    lines: list[dict[str, Any]] = field(default_factory=list)
    scene_id: str | None = None
    beat_type: str = "narrative"
    tags: list[str] = field(default_factory=list)


class BriefExtractor:
    """规则化抽取角色、场景与剧情点。

    词表（称谓 / 谓语 / 叙事词 / 停用字 / 氛围词）均可在构造时覆盖，默认中文表；
    规则层只做保守兜底，归属不确定的内容留空交人工或 LLM 复核。
    """

    def __init__(
        self,
        *,
        appellations: set[str] | list[str] | None = None,
        speech_verbs: tuple[str, ...] | list[str] | None = None,
        speech_adverbs: tuple[str, ...] | list[str] | None = None,
        action_verbs: tuple[str, ...] | list[str] | None = None,
        narrative_words: set[str] | list[str] | None = None,
        stop_chars: set[str] | str | None = None,
        night_words: tuple[str, ...] | list[str] | None = None,
    ) -> None:
        self._appellations = set(appellations) if appellations is not None else set(DEFAULT_APPELLATIONS)
        self._speech_verbs = tuple(speech_verbs) if speech_verbs is not None else DEFAULT_SPEECH_VERBS
        self._speech_adverbs = tuple(speech_adverbs) if speech_adverbs is not None else DEFAULT_SPEECH_ADVERBS
        self._action_verbs = tuple(action_verbs) if action_verbs is not None else DEFAULT_ACTION_VERBS
        self._narrative_words = set(narrative_words) if narrative_words is not None else set(DEFAULT_NARRATIVE_WORDS)
        self._stop_chars = set(stop_chars) if stop_chars is not None else set(DEFAULT_STOP_CHARS)
        self._night_words = tuple(night_words) if night_words is not None else DEFAULT_NIGHT_WORDS
        self._speaker_before, self._speaker_after = _compile_speaker_patterns(self._speech_verbs)

    def extract_characters(self, sections: list[SourceSection]) -> list[CharacterBrief]:
        found: dict[str, CharacterBrief] = {}
        full_text = "\n".join(section.text for section in sections)

        # 先统一回填台词归属，再收集归属说话人。
        for section in sections:
            self._attribute_section(section)
        attributed_names = {
            dialogue.speaker
            for section in sections
            for dialogue in section.dialogues
            if dialogue.speaker
        }

        for section in sections:
            section_id = section.section_id
            speakers = self._candidate_speakers(section)

            for name in speakers:
                if not self._is_valid_name(name):
                    continue
                # 称谓表内高置信直接收；归属成功的说话人直接收；其余未知称谓需全文重复出现，挡掉一次性短语粘连。
                if (
                    name not in self._appellations
                    and name not in attributed_names
                    and full_text.count(name) < 2
                ):
                    continue
                character_id = self._slug(name)
                lines = [dlg.text for dlg in section.dialogues if dlg.speaker == name]
                if character_id not in found:
                    found[character_id] = CharacterBrief(
                        character_id=character_id,
                        name=name,
                        role=self._role_hint(name),
                        source_section_ids=[section_id],
                        speaker_lines=lines,
                        notes=["规则抽取，需人工复核姓名与关系"],
                    )
                else:
                    if section_id not in found[character_id].source_section_ids:
                        found[character_id].source_section_ids.append(section_id)
                    found[character_id].speaker_lines.extend(
                        line for line in lines if line not in found[character_id].speaker_lines
                    )

        return list(found.values())

    def extract_scenes(self, sections: list[SourceSection]) -> list[SceneBrief]:
        scenes: list[SceneBrief] = []
        for index, section in enumerate(sections):
            text = section.text
            section_id = section.section_id
            title = section.title
            atmosphere = "夜晚" if any(word in text for word in self._night_words) else "日常"
            scenes.append(
                SceneBrief(
                    scene_id=f"scene_{index + 1:03d}",
                    name=title,
                    atmosphere=atmosphere,
                    source_section_ids=[section_id],
                )
            )
        return scenes

    def _attribute_section(self, section: SourceSection) -> None:
        """把 section 内的台词就近归属到前后出现的称谓说话人。"""

        text = section.text
        speakers = [span for span in self._speaker_spans(text) if self._is_valid_name(span[0])]
        if not speakers:
            return

        for dialogue in section.dialogues:
            span = self._dialogue_span(text, dialogue.text)
            if span is None:
                continue
            start, end = span
            nearest = self._nearest_speaker(speakers, start, end)
            if nearest is not None and self._is_valid_name(nearest):
                dialogue.speaker = nearest

    def _speaker_spans(self, text: str) -> list[tuple[str, int, int]]:
        spans: list[tuple[str, int, int]] = []
        # 已知称谓表优先：直接定位出现位置，不受谓语粘连影响。
        for appellation in self._appellations:
            start = 0
            while True:
                index = text.find(appellation, start)
                if index < 0:
                    break
                spans.append((appellation, index, index + len(appellation)))
                start = index + len(appellation)
        # 正则补未知称谓；捕获后清洗并按有效人名过滤，挡掉状语/动词短语。
        for pattern in (self._speaker_before, self._speaker_after):
            for match in pattern.finditer(text):
                name = self._clean_name(match.group("name"))
                if self._is_valid_name(name):
                    spans.append((name, match.start(), match.end()))
        return spans

    def _is_adhesive_adverb(self, name: str) -> bool:
        """捕获片段是否为状语 / 动作短语粘连（含状语副词、动作动词或状语后缀）。"""

        if any(adverb in name for adverb in self._speech_adverbs):
            return True
        if any(verb in name for verb in self._action_verbs):
            return True
        return name.endswith(("地", "得", "的"))

    @staticmethod
    def _dialogue_span(text: str, line: str) -> tuple[int, int] | None:
        index = text.find(line)
        if index < 0:
            return None
        return index, index + len(line)

    @staticmethod
    def _nearest_speaker(
        speakers: list[tuple[str, int, int]],
        start: int,
        end: int,
        window: int = 16,
    ) -> str | None:
        best: str | None = None
        best_distance = window + 1
        for name, s, e in speakers:
            if e <= start:
                distance = start - e
            elif s >= end:
                distance = s - end
            else:
                distance = 0
            if distance <= window and distance < best_distance:
                best_distance = distance
                best = name
        return best

    def _candidate_speakers(self, section: SourceSection) -> list[str]:
        names: list[str] = []
        for dialogue in section.dialogues:
            if dialogue.speaker and self._is_valid_name(dialogue.speaker):
                names.append(dialogue.speaker)
        for appellation in self._appellations:
            if appellation in section.text and appellation not in names:
                names.append(appellation)
        return names

    def _is_valid_name(self, name: str) -> bool:
        if not name or name in self._narrative_words:
            return False
        if not (2 <= len(name) <= 12):
            return False
        if not any(ch.isalpha() for ch in name):
            return False
        if any(ch in self._stop_chars for ch in name):
            return False
        if self._is_adhesive_adverb(name):
            return False
        return True

    @staticmethod
    def _role_hint(name: str) -> str:
        if name in {"少年", "男子", "青年", "男孩"}:
            return "deuteragonist"
        return "support"

    @staticmethod
    def _slug(name: str) -> str:
        slug = unicodedata.normalize("NFKD", name).lower()
        return "".join(ch if ch.isalnum() else "_" for ch in slug).strip("_")

    def _clean_name(self, raw: str) -> str:
        """剥离名字片段首尾粘连的虚词/状语字，保留中间称谓。"""

        name = raw.strip()
        while name and name[0] in self._stop_chars:
            name = name[1:]
        while name and name[-1] in self._stop_chars:
            name = name[:-1]
        return name
