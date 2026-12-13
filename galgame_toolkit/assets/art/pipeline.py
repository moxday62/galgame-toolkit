"""素材目录与清单管线。

负责按规范生成目录、校验缺失素材、整理资产路径；不绑定具体美术生成模型。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .border_policy import BorderPolicy, BorderReport
from .spec import (
    BackgroundArtSpec,
    BorderCleaningRule,
    CharacterArtSpec,
    CropFrame,
    PortraitVariant,
)


@dataclass
class ArtPipelineReport:
    missing_paths: list[str] = field(default_factory=list)
    generated_placeholders: list[str] = field(default_factory=list)
    characters: list[str] = field(default_factory=list)
    backgrounds: list[str] = field(default_factory=list)
    border_reports: dict[str, dict[str, Any]] = field(default_factory=dict)


class ArtPipeline:
    def __init__(self, asset_root: str | Path):
        self.asset_root = Path(asset_root)

    def ensure_directories(self) -> dict[str, Path]:
        directories = {
            "characters": self.asset_root / "characters",
            "backgrounds": self.asset_root / "backgrounds",
            "audio": self.asset_root / "audio",
            "ui": self.asset_root / "ui",
        }
        for path in directories.values():
            path.mkdir(parents=True, exist_ok=True)
        return directories

    def character_portrait_path(self, spec: CharacterArtSpec, expression: str, outfit: str | None = None) -> Path:
        outfit_name = outfit or spec.default_outfit or "default"
        return (
            self.asset_root
            / "characters"
            / spec.character_id
            / outfit_name
            / f"{expression}.png"
        )

    def collect_missing(self, characters: list[CharacterArtSpec], backgrounds: list[BackgroundArtSpec]) -> list[str]:
        missing: list[str] = []
        for spec in characters:
            for portrait in spec.portraits:
                path = self.character_portrait_path(spec, portrait.expression, portrait.outfit_id if hasattr(portrait, "outfit_id") else None)
                if not path.exists():
                    missing.append(str(path))
            for outfit in spec.outfits:
                for expression, path in outfit.portraits.items():
                    full_path = self.asset_root / path
                    if not full_path.exists():
                        missing.append(str(full_path))

        for background in backgrounds:
            if background.path and not (self.asset_root / background.path).exists():
                missing.append(str(self.asset_root / background.path))
        return missing

    def build_report(
        self,
        characters: list[CharacterArtSpec],
        backgrounds: list[BackgroundArtSpec],
    ) -> ArtPipelineReport:
        report = ArtPipelineReport()
        report.characters = [item.character_id for item in characters]
        report.backgrounds = [item.background_id for item in backgrounds]
        report.missing_paths = self.collect_missing(characters, backgrounds)
        policy = BorderPolicy()
        for spec in characters:
            report.border_reports[spec.character_id] = policy.evaluate(spec).to_dict()
        return report

    @staticmethod
    def parse_character_spec(raw: dict[str, Any]) -> CharacterArtSpec:
        portraits = [
            PortraitVariant(**portrait)
            for portrait in raw.get("portraits", [])
        ]
        outfits = raw.get("outfits", [])
        crop_frame = CropFrame(**raw.get("crop_frame", {}))
        border_rule = BorderCleaningRule(**raw.get("border_rule", {}))
        return CharacterArtSpec(
            character_id=raw["character_id"],
            name=raw.get("name", raw["character_id"]),
            pose=raw.get("pose", "standing"),
            default_expression=raw.get("default_expression", "default"),
            default_outfit=raw.get("default_outfit"),
            portraits=portraits,
            outfits=outfits,
            palette=raw.get("palette", []),
            canvas=tuple(raw.get("canvas", (1024, 1536))),
            crop_frame=crop_frame,
            border_rule=border_rule,
            body_range=raw.get("body_range", "full_body"),
            critical_regions=raw.get("critical_regions", ["legs", "arms", "hair"]),
            meta=raw.get("meta", {}),
        )
