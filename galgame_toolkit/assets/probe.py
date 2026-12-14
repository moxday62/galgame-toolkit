"""本地素材探测与测试辅助（资源层，纯文件系统/IO）。

这一层只检查文件存在性、扩展名和路径解析，不解析图片像素，也不依赖任何
渲染对象；真实抠图、裁切、压缩仍走独立后端。原先位于 `render/` 目录，因
分析域（script_tools）需要复用而与渲染层解耦，下沉到 assets 资源层。
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .registry import ResourceBundle

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".flac", ".m4a"}


def create_minimal_png(width: int = 8, height: int = 8) -> bytes:
    """生成一张无第三方依赖的最小 PNG 测试图。"""

    if width <= 0 or height <= 0:
        raise ValueError("PNG 宽高必须大于 0")
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw))
    png += chunk(b"IEND", b"")
    return png


@dataclass
class AssetProbeReport:
    """素材探测报告。"""

    existing_images: list[str] = field(default_factory=list)
    missing_images: list[str] = field(default_factory=list)
    missing_audio: list[str] = field(default_factory=list)
    unsupported_extensions: list[str] = field(default_factory=list)
    invalid_images: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.missing_images and not self.missing_audio and not self.invalid_images

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "existing_images": self.existing_images,
            "missing_images": self.missing_images,
            "missing_audio": self.missing_audio,
            "unsupported_extensions": self.unsupported_extensions,
            "invalid_images": self.invalid_images,
        }


class AssetProbe:
    """扫描 Manifest 中登记的本地素材。"""

    def __init__(self, bundle: ResourceBundle):
        self.bundle = bundle

    def scan(self) -> AssetProbeReport:
        report = AssetProbeReport()
        self._scan_characters(report)
        self._scan_backgrounds(report)
        self._scan_cg(report)
        self._scan_ui(report)
        self._scan_audio(report)
        return report

    def _scan_characters(self, report: AssetProbeReport) -> None:
        for character_id, resource in self.bundle.characters.all().items():
            for expression, relative_path in getattr(resource, "portraits", {}).items():
                self._check_image(relative_path, report, f"{character_id}:{expression}")
            for outfit, relative_path in getattr(resource, "outfits", {}).items():
                self._check_image(relative_path, report, f"{character_id}:{outfit}")
            rig_path = getattr(resource, "rig_path", None)
            if rig_path:
                self._check_rig(rig_path, report, character_id)

    def _scan_backgrounds(self, report: AssetProbeReport) -> None:
        for background_id, resource in self.bundle.backgrounds.all().items():
            self._check_image(getattr(resource, "path", ""), report, background_id)

    def _scan_cg(self, report: AssetProbeReport) -> None:
        for cg_id, resource in self.bundle.cg.all().items():
            self._check_image(getattr(resource, "path", ""), report, f"cg:{cg_id}")

    def _scan_ui(self, report: AssetProbeReport) -> None:
        for ui_id, resource in self.bundle.ui.all().items():
            self._check_image(getattr(resource, "path", ""), report, f"ui:{ui_id}")

    def _scan_audio(self, report: AssetProbeReport) -> None:
        for audio_id, resource in self.bundle.audio.all().items():
            relative_path = getattr(resource, "path", "")
            resolved = self.bundle.audio.resolve_path(relative_path)
            if not resolved.exists():
                report.missing_audio.append(audio_id)
                continue
            suffix = resolved.suffix.lower()
            if suffix not in AUDIO_EXTENSIONS:
                report.unsupported_extensions.append(f"{audio_id}:{suffix or 'none'}")

    def _check_rig(self, relative_path: str, report: AssetProbeReport, label: str) -> None:
        # 绑定工程仓库属 L1 平级纯解析依赖；仅在确有 rig 工程待校验时惰性加载，
        # 避免资源探测模块在导入期被动拉起整个 rig 包。
        from ..rig.repository import RigProjectRepository

        manifest_dir = Path(relative_path)
        if not manifest_dir.is_absolute() and self.bundle.characters.asset_root is not None:
            manifest_dir = self.bundle.characters.asset_root / manifest_dir
        if not manifest_dir.exists():
            report.missing_images.append(f"{label}:rig")
            return
        try:
            rig = RigProjectRepository().load(manifest_dir)
            errors = RigProjectRepository().validate(rig)
            if errors:
                report.invalid_images.append(f"{label}:rig")
            for part in rig.parts:
                if part.image_path:
                    self._check_image(part.image_path, report, f"{label}:rig:{part.part_id}")
        except Exception:
            report.invalid_images.append(f"{label}:rig")

    def _check_image(self, relative_path: str, report: AssetProbeReport, label: str) -> None:
        if not relative_path:
            report.missing_images.append(label)
            return

        suffix = Path(relative_path).suffix.lower()
        if suffix not in IMAGE_EXTENSIONS:
            report.unsupported_extensions.append(f"{label}:{suffix or 'none'}")

        resolved = self.bundle.characters.resolve_path(relative_path)
        if not resolved.exists():
            report.missing_images.append(label)
            return
        if suffix == ".png" and not self._is_valid_png(resolved):
            report.invalid_images.append(label)
            return
        report.existing_images.append(label)

    @staticmethod
    def _is_valid_png(path: Path) -> bool:
        try:
            head = path.read_bytes()[:8]
            if head != b"\x89PNG\r\n\x1a\n":
                return False
            width, height, bit_depth, color_type = struct.unpack(">IIBB", path.read_bytes()[16:26])
            return width > 0 and height > 0 and bit_depth == 8 and color_type in {0, 2, 3, 4, 6}
        except (OSError, struct.error, ValueError):
            return False
