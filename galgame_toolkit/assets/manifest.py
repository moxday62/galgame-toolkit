from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .registry import ResourceBundle


def load_manifest(path: str | Path, asset_root: str | Path | None = None) -> ResourceBundle:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    base_dir = Path(path).parent
    asset_root = asset_root or raw.get("asset_root", "assets")
    asset_root = Path(asset_root)
    if not asset_root.is_absolute():
        # 优先相对 Manifest 文件所在目录；不存在时再退回当前工作目录。
        manifest_candidate = base_dir / asset_root
        root_candidate = Path.cwd() / asset_root
        if manifest_candidate.exists():
            asset_root = manifest_candidate
        elif root_candidate.exists():
            asset_root = root_candidate
    bundle = ResourceBundle(asset_root)
    bundle.load_manifest(raw)
    return bundle


def write_manifest_template(path: str | Path) -> None:
    template: dict[str, Any] = {
        "asset_root": "assets",
        "characters": {
            "luna": {
                "name": "露娜",
                "default_expression": "smile",
                "default_outfit": "school_uniform",
                "portraits": {
                    "smile": "characters/luna/smile.png",
                    "happy": "characters/luna/happy.png",
                },
                "outfits": {
                    "school_uniform": "characters/luna/uniform.png",
                },
                "rig_path": "../rigs/luna_rig.json",
            }
        },
        "backgrounds": {
            "school_gate": {
                "path": "backgrounds/school_gate.png",
                "overlay_color": None,
            }
        },
        "cg": {
            "memory_bridge": {
                "name": "记忆中的走廊",
                "path": "cg/memory_bridge.png",
                "layer": "cg",
                "scale": 1.0,
            }
        },
        "audio": {
            "morning_bgm": {
                "path": "audio/morning.mp3",
                "kind": "bgm",
                "loop": True,
                "volume": 1.0,
            }
        },
    }
    Path(path).write_text(
        json.dumps(template, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
