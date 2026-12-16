"""按约定目录扫描本地素材，生成 Manifest 登记项。

不要求手写 Manifest：给定资源根目录，按约定子目录收集图片与音频，产出可被
:class:`ResourceBundle` 直接加载的字典；路径以相对根目录的 POSIX 形式存放。

目录约定::

    characters/<character_id>/portraits/<差分键>.png    # 整图立绘差分
    characters/<character_id>/outfits/<服装键>.png      # 服装差分
    characters/<character_id>/expressions/<表情键>.png   # 表情差分
    characters/<character_id>/<差分键>.png              # 兼容旧约定，归 portraits
    backgrounds/<id>.<图片扩展名>
    cg/<id>.<图片扩展名>
    ui/<id>.<图片扩展名>
    audio/<id>.<音频扩展名>

角色素材按 ``<character_id>`` 聚合成一个素材包，包内按差分类型分桶；换立绘 / 表情
属于后期美术加工，剧本层只产出对话框文本与角色指令，不绑定具体贴图。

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


def _scan_image_bucket(directory: Path, base: Path) -> dict[str, str]:
    """扫描单个差分目录，返回 ``{差分键: 相对 base 的 POSIX 路径}``。"""

    collected: dict[str, str] = {}
    if not directory.is_dir():
        return collected
    for image in sorted(directory.iterdir()):
        if image.is_file() and image.suffix.lower() in IMAGE_EXTENSIONS:
            collected[image.stem] = _rel(image, base)
    return collected


def _scan_characters(directory: Path, bucket: dict[str, dict[str, Any]]) -> None:
    if not directory.is_dir():
        return
    root = directory.parent
    for sub in sorted(directory.iterdir()):
        if not sub.is_dir():
            continue
        portraits = _scan_image_bucket(sub / "portraits", root)
        outfits = _scan_image_bucket(sub / "outfits", root)
        expressions = _scan_image_bucket(sub / "expressions", root)
        # 兼容旧约定：图片直接平铺在角色目录下，归到 portraits。
        if not (portraits or outfits or expressions):
            portraits = _scan_image_bucket(sub, root)
        if portraits or outfits or expressions:
            entry: dict[str, Any] = {"name": sub.name, "portraits": portraits}
            if outfits:
                entry["outfits"] = outfits
            if expressions:
                entry["expressions"] = expressions
            bucket[sub.name] = entry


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
