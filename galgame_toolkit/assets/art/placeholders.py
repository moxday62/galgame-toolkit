"""占位素材生成。

在没有正式美术资源时，生成简单的 SVG 占位图；不依赖 Pillow 或 pygame。
SVG 可直接被浏览器或后续渲染层读取，也可以继续转成 PNG。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def placeholder_character_svg(
    character_id: str,
    expression: str,
    outfit: str | None,
    width: int = 1024,
    height: int = 1536,
    color: str = "#6C8EBF",
) -> str:
    label = f"{character_id} / {expression}"
    if outfit:
        label += f" / {outfit}"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <rect width="{width}" height="{height}" fill="#222831"/>
  <rect x="40" y="40" width="{width - 80}" height="{height - 80}" rx="24" fill="{color}" opacity="0.55"/>
  <circle cx="{width // 2}" cy="{height // 3}" r="120" fill="#EEEEEE" opacity="0.85"/>
  <rect x="{width // 2 - 150}" y="{height // 2}" width="300" height="360" rx="40" fill="#EEEEEE" opacity="0.65"/>
  <text x="{width // 2}" y="{height - 80}" text-anchor="middle" font-size="36" fill="#FFFFFF">{label}</text>
</svg>
"""


def placeholder_background_svg(
    background_id: str,
    width: int = 1280,
    height: int = 720,
    color: str = "#393E46",
) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <rect width="{width}" height="{height}" fill="{color}"/>
  <rect x="0" y="{height // 2}" width="{width}" height="{height // 2}" fill="#222831" opacity="0.6"/>
  <text x="{width // 2}" y="{height // 2}" text-anchor="middle" font-size="42" fill="#FFFFFF">{background_id}</text>
</svg>
"""


def write_placeholder(
    output_dir: str | Path,
    asset_id: str,
    kind: str,
    expression: str | None = None,
    outfit: str | None = None,
    **size: Any,
) -> Path:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if kind == "character":
        svg = placeholder_character_svg(
            asset_id,
            expression or "default",
            outfit,
            width=size.get("width", 1024),
            height=size.get("height", 1536),
        )
        filename = f"{asset_id}_{expression or 'default'}_{outfit or 'default'}.svg"
    elif kind == "background":
        svg = placeholder_background_svg(
            asset_id,
            width=size.get("width", 1280),
            height=size.get("height", 720),
        )
        filename = f"{asset_id}.svg"
    else:
        raise ValueError(f"未知占位素材类型: {kind}")

    path = output_dir / filename
    path.write_text(svg, encoding="utf-8")
    return path
