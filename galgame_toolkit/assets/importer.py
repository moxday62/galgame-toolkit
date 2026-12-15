"""按约定目录扫描本地素材，生成 Manifest 登记项。

不要求手写 Manifest：给定资源根目录，按约定子目录收集图片与音频，产出可被
:class:`ResourceBundle` 直接加载的字典；路径以相对根目录的 POSIX 形式存放。

目录约定::

    characters/<character_id>/<表情或差分键>.png   # 聚合到 portraits
    backgrounds/<id>.<图片扩展名>
    cg/<id>.<图片扩展名>
    ui/<id>.<图片扩展名>
    audio/<id>.<音频扩展名>

本模块只做文件系统扫描与登记，不解析像素、不拉起渲染或后端进程。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .probe import AUDIO_EXTENSIONS, IMAGE_EXTENSIONS
from .registry import ResourceBundle


def _rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _scan_image_dir(directory: Path, bucket: dict[str, dict[str, Any]], default_name: str) -> None:
    if not directory.is_dir():
        return
    for image in sorted(directory.iterdir()):
        if not image.is_file() or image.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        bucket[image.stem] = {
            "name": image.stem,
            "path": _rel(image, directory.parent),
        }


def _scan_characters(directory: Path, bucket: dict[str, dict[str, Any]]) -> None:
    if not directory.is_dir():
        return
    for sub in sorted(directory.iterdir()):
        if not sub.is_dir():
            continue
        portraits: dict[str, str] = {}
        for image in sorted(sub.iterdir()):
            if image.is_file() and image.suffix.lower() in IMAGE_EXTENSIONS:
                portraits[image.stem] = _rel(image, directory.parent)
        if portraits:
            bucket[sub.name] = {"name": sub.name, "portraits": portraits}


def _scan_audio(directory: Path, bucket: dict[str, dict[str, Any]]) -> None:
    if not directory.is_dir():
        return
    for audio in sorted(directory.iterdir()):
        if not audio.is_file() or audio.suffix.lower() not in AUDIO_EXTENSIONS:
            continue
        kind = "bgm" if audio.stem.lower().startswith(("bgm", "music", "b")) else "se"
        bucket[audio.stem] = {"path": _rel(audio, directory.parent), "kind": kind, "loop": False}


def scan_assets(root: str | Path) -> dict[str, Any]:
    """扫描资源根目录，返回可被 ``ResourceBundle.load_manifest`` 加载的字典。"""

    root = Path(root)
    manifest: dict[str, Any] = {
        "asset_root": ".",
        "characters": {},
        "backgrounds": {},
        "cg": {},
        "ui": {},
        "audio": {},
    }
    _scan_characters(root / "characters", manifest["characters"])
    _scan_image_dir(root / "backgrounds", manifest["backgrounds"], "background")
    _scan_image_dir(root / "cg", manifest["cg"], "cg")
    _scan_image_dir(root / "ui", manifest["ui"], "ui")
    _scan_audio(root / "audio", manifest["audio"])
    return manifest


def build_bundle(root: str | Path) -> ResourceBundle:
    """扫描目录并直接构造已登记的资源包。"""

    root = Path(root)
    bundle = ResourceBundle(root)
    bundle.load_manifest(scan_assets(root))
    return bundle
