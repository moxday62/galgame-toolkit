"""原始小说资料模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re


@dataclass
class SourceSection:
    """从小说原文切出的一段资料。"""

    section_id: str
    title: str
    text: str
    source_file: str | None = None
    paragraph_index: int = 0
    tags: list[str] = field(default_factory=list)


@dataclass
class SourceDocument:
    """小说文档，包含章节标题、正文和解析出的段落。"""

    title: str
    sections: list[SourceSection] = field(default_factory=list)
    source_file: str | None = None

    def all_text(self) -> str:
        return "\n".join(section.text for section in self.sections)


class NovelParser:
    """规则化小说解析器。

    当前不调用 LLM，只按标题行、空行和标点切分段落。后续可替换为 LLM 解析器。
    """

    TITLE_PATTERN = re.compile(r"^(第[一二三四五六七八九十百千0-9]+章|[0-9]+[\.、])")

    def parse_text(self, text: str, title: str = "未命名小说") -> SourceDocument:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        sections: list[SourceSection] = []
        current_title = "开篇"
        current_lines: list[str] = []
        section_index = 0

        for line in lines:
            if self.TITLE_PATTERN.match(line):
                if current_lines:
                    sections.append(
                        self._make_section(section_index, current_title, current_lines)
                    )
                    section_index += 1
                current_title = line.lstrip("## ").strip()
                current_lines = []
            else:
                current_lines.append(line)

        if current_lines:
            sections.append(self._make_section(section_index, current_title, current_lines))

        return SourceDocument(title=title, sections=sections)

    def parse_file(self, path: str | Path) -> SourceDocument:
        source_path = Path(path)
        document = self.parse_text(source_path.read_text(encoding="utf-8"), source_path.stem)
        document.source_file = str(source_path)
        return document

    @staticmethod
    def _make_section(
        index: int,
        title: str,
        lines: list[str],
    ) -> SourceSection:
        return SourceSection(
            section_id=f"section_{index + 1:03d}",
            title=title,
            text="\n".join(lines),
            paragraph_index=index,
        )
