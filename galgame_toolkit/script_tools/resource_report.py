"""从剧情脚本提取资源引用清单。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core.story import StoryScript


@dataclass
class ScriptResourceReport:
    backgrounds: list[str] = field(default_factory=list)
    cg: list[str] = field(default_factory=list)
    characters: list[dict[str, Any]] = field(default_factory=list)
    ui_references: list[str] = field(default_factory=list)
    audio: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "backgrounds": self.backgrounds,
            "cg": self.cg,
            "characters": self.characters,
            "ui_references": self.ui_references,
            "audio": self.audio,
            "missing": self.missing,
        }


class ScriptResourceCollector:
    """扫描节点中引用的背景、角色、UI 和音频。"""

    def collect(self, script: StoryScript) -> ScriptResourceReport:
        report = ScriptResourceReport()
        for node in script.nodes.values():
            if node.background:
                report.backgrounds.append(node.background)

            if node.cg:
                report.cg.append(node.cg)

            if node.character:
                report.characters.append(dict(node.character))
            for character in node.characters:
                report.characters.append(dict(character))

            if node.bgm:
                report.audio.append(node.bgm)
            if node.se:
                report.audio.append(node.se)
            if node.voice:
                report.audio.append(node.voice)

            ui_refs = node.meta.get("ui", [])
            if isinstance(ui_refs, str):
                ui_refs = [ui_refs]
            report.ui_references.extend(ui_refs)

        report.backgrounds = sorted(set(report.backgrounds))
        report.cg = sorted(set(report.cg))
        report.audio = sorted(set(report.audio))
        report.ui_references = sorted(set(report.ui_references))
        return report
