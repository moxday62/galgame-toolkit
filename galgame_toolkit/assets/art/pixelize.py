"""像素素材后处理：裁边、降采样、白底渐隐、锁定色板量化。

纯本地变换，不依赖 ComfyUI 服务或在线模型。与抠图（matting）分层清晰：
matting 负责把主体从背景里分出来，本模块负责把已有素材整理成像素游戏可用的
小尺寸、限色板、透明边缘图片。

依赖 Pillow 与 numpy（可选依赖 `image` 分组）；未安装时调用处按缺失依赖降级，
不把模型或素材随核心包携带。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence, TYPE_CHECKING

# numpy / Pillow 属于可选依赖（`image` extra）。模块导入期不加载，
# 只有真正调用像素化函数时才在函数内导入；未安装 image extra 的环境
# 仍能正常导入本模块（含规格/结果类型），调用处按缺失依赖降级。
if TYPE_CHECKING:  # pragma: no cover - 仅用于静态类型标注
    import numpy as np
    from PIL import Image


@dataclass(frozen=True)
class PixelizeResult:
    """单次像素化后处理结果。"""

    source_path: str | Path | None
    output_path: str | Path | None = None
    size: tuple[int, int] = (0, 0)
    transparent: bool = False
    palette_size: int = 0
    warnings: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_path": str(self.source_path) if self.source_path else None,
            "output_path": str(self.output_path) if self.output_path else None,
            "size": list(self.size),
            "transparent": self.transparent,
            "palette_size": self.palette_size,
            "warnings": self.warnings,
            "meta": self.meta,
        }


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    """把 `#RRGGBB` 十六进制色转成 0~255 的 RGB 三元组。"""

    v = int(h.lstrip("#"), 16)
    return (v >> 16) & 255, (v >> 8) & 255, v & 255


def _load_palette(palette: Sequence[str] | None) -> "np.ndarray | None":
    import numpy as np

    if not palette:
        return None
    colors = [hex_to_rgb(str(h)) for h in palette]
    return np.array(colors, dtype=np.float32)


def pixelize_array(
    image: "Image.Image",
    size: int,
    crop_bottom: float = 0.0,
    white_bg: bool = False,
    threshold: int = 243,
    keep_aspect: bool = False,
    palette: Sequence[str] | None = None,
) -> tuple["np.ndarray", tuple[int, int]]:
    """对 PIL 图做像素化变换，返回 RGBA numpy 数组与最终尺寸。

    - ``crop_bottom``：按比例裁掉底部一条（用于去平台水印条），0 表示不裁；
    - ``white_bg``：把接近纯白的背景按亮度渐隐成透明，避免硬抠出白边；
    - ``threshold``：白底阈值（0~255），越高越保守，只抠更白的像素；
    - ``keep_aspect``：保持原宽高比，否则压到正方形；
    - ``palette``：锁定色板（十六进制列表），传入后每个像素取最近色，不引入新颜色；
      不传则跳过量化，保留原图 RGB。
    """

    import numpy as np
    from PIL import Image

    if size < 1:
        raise ValueError("像素化尺寸必须为正整数")
    if not 0.0 <= crop_bottom < 1.0:
        raise ValueError("底部裁切比例必须在 0~1 之间")
    if not 0 <= threshold <= 255:
        raise ValueError("白底阈值必须在 0~255 之间")

    img = image.convert("RGBA")
    w, h = img.size

    if crop_bottom > 0:
        cut = int(h * crop_bottom)
        img = img.crop((0, 0, w, h - cut))
        h = img.height

    if keep_aspect:
        ratio = w / h
        target = (int(size * ratio), size) if ratio >= 1 else (size, int(size / ratio))
    else:
        target = (size, size)
    img = img.resize(target, Image.Resampling.BOX)

    arr = np.asarray(img).astype(np.float32)
    rgb, alpha = arr[:, :, :3], arr[:, :, 3]

    if white_bg:
        whiteness = rgb.min(axis=2)
        denom = max(1, 255 - threshold)
        fade = np.clip((255 - whiteness) / denom, 0, 1) * 255
        alpha = np.minimum(alpha, fade)

    palette_arr = _load_palette(palette)
    if palette_arr is not None:
        flat = rgb.reshape(-1, 3)
        dist = ((flat[:, None, :] - palette_arr[None, :, :]) ** 2).sum(axis=2)
        idx = dist.argmin(axis=1)
        rgb = palette_arr[idx].reshape(rgb.shape)

    rgb = rgb.astype(np.uint8)
    alpha = np.clip(alpha, 0, 255).astype(np.uint8)
    out = np.dstack([rgb, alpha])
    return out, target


def pixelize_image(
    source: str | Path,
    destination: str | Path,
    size: int,
    crop_bottom: float = 0.0,
    white_bg: bool = False,
    threshold: int = 243,
    keep_aspect: bool = False,
    palette: Sequence[str] | None = None,
) -> PixelizeResult:
    """读取源图、做像素化后处理并落盘，返回结果对象。

    源图不存在时返回带警告的失败结果，不伪装成功；目标目录自动创建。
    """

    src = Path(source)
    dst = Path(destination)
    warnings: list[str] = []

    from PIL import Image

    if not src.exists():
        return PixelizeResult(
            source_path=src,
            transparent=white_bg,
            palette_size=len(palette) if palette else 0,
            warnings=[f"输入图片不存在：{src}"],
            meta={"pixel_processed": False},
        )

    img = Image.open(src)
    out, target = pixelize_array(
        img,
        size=size,
        crop_bottom=crop_bottom,
        white_bg=white_bg,
        threshold=threshold,
        keep_aspect=keep_aspect,
        palette=palette,
    )

    dst.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out, "RGBA").save(dst)

    palette_size = len(palette) if palette else 0
    return PixelizeResult(
        source_path=src,
        output_path=dst,
        size=target,
        transparent=white_bg,
        palette_size=palette_size,
        warnings=warnings,
        meta={
            "pixel_processed": True,
            "keep_aspect": keep_aspect,
            "crop_bottom": crop_bottom,
        },
    )
