"""改编结果导出。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .adapter import AdaptResult


class StoryExporter:
    """把大纲、节点脚本和素材清单写成 JSON。"""

    def export(self, result: AdaptResult, path: str | Path) -> Path:
        output_path = Path(path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(result.to_export(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return output_path

    @staticmethod
    def load_export(path: str | Path) -> dict[str, Any]:
        return json.loads(Path(path).read_text(encoding="utf-8"))
