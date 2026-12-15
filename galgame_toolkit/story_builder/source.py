"""原始小说资料模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re

from ..common.errors import NovelParseError


# 章节标题变体：中文「第X章/回/节/卷/篇」、序章/楔子/引子/尾声/番外、卷一、
# 通用英文 Chapter/Episode/Part/Section/Book、数字编号、markdown 标题。
# 语种专属标题词可在构造 NovelParser 时传入自定义 ``chapter_pattern`` 覆盖。
CHAPTER_PATTERN = re.compile(
    r"^\s*(?:#{1,6}\s*)?"
    r"(?:"
    r"第[一二三四五六七八九十百千0-9]+[章回节卷篇]"
    r"|序章|序言|前言|楔子|引子|尾声|终章|番外(?:篇|章)?"
    r"|卷[一二三四五六七八九十0-9]+"
    r"|(?:Chapter|Episode|Part|Section|Book)\s*[0-9]+"
    r"|[0-9]+[\.、）)]"
    r")"
)

# 引号台词：中文弯引号、直角引号与直引号配对
QUOTE_PATTERN = re.compile(r'[“「"]([^”」"]+)[”」"]')

# 读取顺序：先 UTF-8（含 BOM），再回退 GB18030（中文网文/老书常见编码）
READ_ENCODINGS = ("utf-8-sig", "gb18030")


@dataclass
class DialogueLine:
    """一段归属到说话人的台词；未归属时 speaker 为 \"旁白\"，待复核。"""

    speaker: str
    text: str

    def to_dict(self) -> dict[str, str]:
        return {"speaker": self.speaker, "text": self.text}


@dataclass
class SourceSection:
    """从小说原文切出的一段资料。"""

    section_id: str
    title: str
    text: str
    source_file: str | None = None
    paragraph_index: int = 0
    tags: list[str] = field(default_factory=list)
    dialogues: list[DialogueLine] = field(default_factory=list)


@dataclass
class SourceDocument:
    """小说文档，包含章节标题、正文和解析出的段落。"""

    title: str
    sections: list[SourceSection] = field(default_factory=list)
    source_file: str | None = None

    def all_text(self) -> str:
        return "\n".join(section.text for section in self.sections)


def extract_dialogues(text: str) -> list[DialogueLine]:
    """从一段正文里切出引号台词；说话人归属在简报抽取层回填。"""

    return [DialogueLine(speaker="", text=match.group(1).strip()) for match in QUOTE_PATTERN.finditer(text)]


class NovelParser:
    """规则化小说解析器。

    当前不调用 LLM，只按标题行、空行和引号切分段落与台词；后续可替换为 LLM 解析器。
    章节识别正则可通过 ``chapter_pattern`` 注入，适配其他语种标题格式。
    """

    def __init__(self, chapter_pattern: re.Pattern | None = None) -> None:
        self._chapter_pattern = chapter_pattern or CHAPTER_PATTERN

    def parse_text(self, text: str, title: str = "未命名小说") -> SourceDocument:
        if not text or not text.strip():
            raise NovelParseError("文档内容为空，无法解析为小说资料")

        lines = [line.strip() for line in text.splitlines() if line.strip()]
        sections: list[SourceSection] = []
        current_title = "开篇"
        current_lines: list[str] = []
        section_index = 0
        has_chapter = False

        for line in lines:
            if self._chapter_pattern.match(line):
                has_chapter = True
                if current_lines:
                    sections.append(self._make_section(section_index, current_title, current_lines))
                    section_index += 1
                current_title = self._clean_title(line)
                current_lines = []
            else:
                current_lines.append(line)

        if current_lines:
            sections.append(self._make_section(section_index, current_title, current_lines))

        # 无章节标题时，按空行/自然段切分，避免整篇压成单段
        if not has_chapter and len(sections) == 1:
            sections = self._split_paragraphs(sections[0], base_index=0)

        return SourceDocument(title=title, sections=sections)

    def parse_file(self, path: str | Path) -> SourceDocument:
        source_path = Path(path)
        if not source_path.exists():
            raise NovelParseError(f"小说文件不存在: {source_path}")

        raw = source_path.read_bytes()
        if not raw.strip():
            raise NovelParseError(f"小说文件为空: {source_path}")

        text = self._decode(raw)
        document = self.parse_text(text, source_path.stem)
        document.source_file = str(source_path)
        for section in document.sections:
            section.source_file = str(source_path)
        return document

    @staticmethod
    def _decode(raw: bytes) -> str:
        last_error: Exception | None = None
        for encoding in READ_ENCODINGS:
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError as exc:
                last_error = exc
        raise NovelParseError(f"无法识别文件编码（已尝试 {', '.join(READ_ENCODINGS)}）: {last_error}")

    @staticmethod
    def _clean_title(line: str) -> str:
        title = line.lstrip("#").strip()
        return title

    @staticmethod
    def _split_paragraphs(section: SourceSection, base_index: int) -> list[SourceSection]:
        paragraphs = [p.strip() for p in section.text.split("\n") if p.strip()]
        if len(paragraphs) <= 1:
            return [section]
        result: list[SourceSection] = []
        for index, paragraph in enumerate(paragraphs):
            result.append(
                SourceSection(
                    section_id=f"section_{base_index + index + 1:03d}",
                    title=f"段落 {index + 1}",
                    text=paragraph,
                    source_file=section.source_file,
                    paragraph_index=base_index + index,
                    dialogues=extract_dialogues(paragraph),
                )
            )
        return result

    @staticmethod
    def _make_section(index: int, title: str, lines: list[str]) -> SourceSection:
        text = "\n".join(lines)
        return SourceSection(
            section_id=f"section_{index + 1:03d}",
            title=title,
            text=text,
            paragraph_index=index,
            dialogues=extract_dialogues(text),
        )
