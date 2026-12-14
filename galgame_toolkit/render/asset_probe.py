"""向后兼容重导出：素材探测已下沉到资源层 `assets.probe`。

历史代码从 `render.asset_probe` 导入 AssetProbe / AssetProbeReport /
create_minimal_png，这里保留别名以避免破坏既有调用；新代码请直接从
`galgame_toolkit.assets.probe` 导入。
"""

from __future__ import annotations

from ..assets.probe import (
    AUDIO_EXTENSIONS,
    IMAGE_EXTENSIONS,
    AssetProbe,
    AssetProbeReport,
    create_minimal_png,
)

__all__ = [
    "AssetProbe",
    "AssetProbeReport",
    "create_minimal_png",
    "IMAGE_EXTENSIONS",
    "AUDIO_EXTENSIONS",
]
