"""离线部件提取：绿幕去背、去溢色、差分特征、紧裁剪归一化与清单导出。

本模块只提供可复用的像素原语和配置驱动的组装入口；参考仓库里针对单张角色手写的
眼四层拆分、嘴型绘制、锚点定位等规则属于角色专属规则，应在工程层组合调用，
阈值通过参数传入，不写死进核心流程。

依赖：numpy 与 Pillow（可选 ``image`` 依赖）。未安装时在调用具体提取函数时给出明确错误。
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from .parts import CharacterRig, RigPart

_logger = logging.getLogger("galgame_toolkit.rig.extract")


def _require_np():
    try:
        import numpy as np
    except ImportError as exc:  # pragma: no cover - 依赖缺失时的兜底
        raise RuntimeError("离线部件提取需要 numpy，请安装可选依赖 image。") from exc
    return np


def _require_pil():
    try:
        from PIL import Image, ImageFilter
    except ImportError as exc:  # pragma: no cover - 依赖缺失时的兜底
        raise RuntimeError("离线部件提取需要 Pillow，请安装可选依赖 image。") from exc
    return Image, ImageFilter


def _as_uint8_rgba(arr: Any, name: str) -> Any:
    """把 PIL Image 或 ndarray 统一成 ``(H, W, 4)`` uint8 RGBA。

    float 数组按取值范围自动升位：0~1 归一化数组乘 255，0~255 浮点直接截断；
    非 uint8 且无法判定范围时按 0~255 截断。形状不符给出明确 TypeError，
    避免传错 dtype 时静默返回全透明结果。
    """

    np = _require_np()
    from PIL import Image

    if isinstance(arr, Image.Image):
        arr = np.array(arr.convert("RGBA"))
    if not isinstance(arr, np.ndarray):
        raise TypeError(f"{name} 需要 np.ndarray 或 PIL Image，收到 {type(arr).__name__}")
    if arr.ndim != 3 or arr.shape[2] not in (3, 4):
        raise TypeError(f"{name} 形状必须为 (H,W,3) 或 (H,W,4)，收到 {arr.shape}")

    if arr.dtype == np.uint8:
        out = arr
    elif np.issubdtype(arr.dtype, np.floating):
        scale = 255.0 if float(arr.max()) <= 1.0 else 1.0
        out = np.clip(arr * scale, 0, 255).astype(np.uint8)
    else:
        out = np.clip(arr, 0, 255).astype(np.uint8)

    if out.shape[2] == 3:
        alpha = np.full(out.shape[:2] + (1,), 255, dtype=np.uint8)
        out = np.concatenate([out, alpha], axis=2)
    return out


def _build_interior_mask(arr: Any, erode: int = 3) -> Any:
    """构建脸底内部区域掩码：先闭运算填小空洞，再轻腐蚀去边缘外溢。

    合成图常有 1px 透明接缝；大核 MinFilter 会把接缝膨胀成宽空洞、削掉五官。
    核边长取奇数（默认 3），先 MaxFilter 填洞再 MinFilter 收回，避免内部被掏空。
    """

    np = _require_np()
    Image, ImageFilter = _require_pil()
    erode = max(1, int(erode) | 1)
    solid = Image.fromarray(((arr[..., 3] > 200) * 255).astype(np.uint8))
    filled = solid.filter(ImageFilter.MaxFilter(erode))
    eroded = filled.filter(ImageFilter.MinFilter(erode))
    return np.array(eroded) > 128


# ---------- 像素原语 ----------


def chroma_key_green(img: Any, low: float = 14.0, high: float = 82.0) -> Any:
    """绿幕去背：按绿色超额量做平滑 alpha，边界去绿溢色并反预乘。

    返回 ``(H, W, 4)`` uint8 RGBA ndarray。完全透明区域 RGB 清零，避免线性纹理过滤漏绿边。
    """

    np = _require_np()
    rgba = _as_uint8_rgba(img, "chroma_key_green").astype(np.float32)
    r, g, b = rgba[..., 0], rgba[..., 1], rgba[..., 2]
    rb_max = np.maximum(r, b)
    green_excess = g - rb_max

    alpha = 1.0 - np.clip((green_excess - low) / (high - low), 0.0, 1.0)
    alpha = np.where(alpha < 0.04, 0.0, alpha)
    alpha = np.where(alpha > 0.97, 1.0, alpha)

    spill = np.maximum(0.0, g - rb_max)
    g_clean = g - spill

    edge = (alpha > 0.04) & (alpha < 0.97)
    safe_a = np.where(edge, np.maximum(alpha, 0.22), 1.0)
    r_out = np.where(edge, np.clip(r / safe_a, 0, 255), r)
    b_out = np.where(edge, np.clip(b / safe_a, 0, 255), b)
    g_out = np.where(edge, np.minimum(g_clean / safe_a, np.maximum(r_out, b_out)), g_clean)

    vis = alpha > 0.0
    out = np.zeros_like(rgba, dtype=np.uint8)
    out[..., 0] = np.where(vis, np.clip(r_out, 0, 255), 0).astype(np.uint8)
    out[..., 1] = np.where(vis, np.clip(g_out, 0, 255), 0).astype(np.uint8)
    out[..., 2] = np.where(vis, np.clip(b_out, 0, 255), 0).astype(np.uint8)
    out[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return out


def clean_alpha_specks(arr: Any, min_alpha: int = 12) -> Any:
    """清零低 alpha 小噪点（JPEG 振铃残留）。"""

    arr = _as_uint8_rgba(arr, "clean_alpha_specks")
    out = arr.copy()
    out[out[..., 3] < min_alpha] = 0
    return out


def bleed_rgb_into_transparent(arr: Any, iters: int = 3) -> Any:
    """把有效像素 RGB 向 0-alpha 四邻域扩散，消除暗边/绿边接缝。"""

    np = _require_np()
    arr = _as_uint8_rgba(arr, "bleed_rgb_into_transparent")
    out = arr.copy()
    rgb = out[..., :3].astype(np.float32)
    a = out[..., 3] > 20
    for _ in range(iters):
        up_a = np.pad(a[:-1, :], ((1, 0), (0, 0)), constant_values=False)
        dn_a = np.pad(a[1:, :], ((0, 1), (0, 0)), constant_values=False)
        lt_a = np.pad(a[:, :-1], ((0, 0), (1, 0)), constant_values=False)
        rt_a = np.pad(a[:, 1:], ((0, 0), (0, 1)), constant_values=False)

        cnt = up_a.astype(np.float32) + dn_a + lt_a + rt_a
        fill = (~a) & (cnt > 0)
        if not np.any(fill):
            break
        acc = np.zeros_like(rgb)
        acc += np.pad(rgb[:-1, :], ((1, 0), (0, 0), (0, 0))) * up_a[..., None]
        acc += np.pad(rgb[1:, :], ((0, 1), (0, 0), (0, 0))) * dn_a[..., None]
        acc += np.pad(rgb[:, :-1], ((0, 0), (1, 0), (0, 0))) * lt_a[..., None]
        acc += np.pad(rgb[:, 1:], ((0, 0), (0, 1), (0, 0))) * rt_a[..., None]
        rgb[fill] = acc[fill] / cnt[fill, None]
        a = a | fill
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    return out


def keep_main_strokes(arr: Any, min_area: int = 16, max_dist_from_main: float = 42.0) -> Any:
    """8 连通域去碎点：保留最大主笔触及距离主笔触足够近的连通块。"""

    np = _require_np()
    Image, ImageFilter = _require_pil()
    arr = _as_uint8_rgba(arr, "keep_main_strokes")
    out = arr.copy()
    mask = out[..., 3] > 22
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return out
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    sub = mask[y0:y1, x0:x1]
    sh, sw = sub.shape
    visited = np.zeros((sh, sw), dtype=bool)
    comps: list[list[tuple[int, int]]] = []
    for r in range(sh):
        for c in range(sw):
            if sub[r, c] and not visited[r, c]:
                stack = [(r, c)]
                visited[r, c] = True
                pts: list[tuple[int, int]] = []
                while stack:
                    cr, cc = stack.pop()
                    pts.append((cr, cc))
                    for dr in (-1, 0, 1):
                        for dc in (-1, 0, 1):
                            nr, nc = cr + dr, cc + dc
                            if 0 <= nr < sh and 0 <= nc < sw and sub[nr, nc] and not visited[nr, nc]:
                                visited[nr, nc] = True
                                stack.append((nr, nc))
                comps.append(pts)
    if not comps:
        return out
    comps.sort(key=len, reverse=True)
    main_pts = np.array(comps[0])
    m_cy, m_cx = main_pts[:, 0].mean(), main_pts[:, 1].mean()
    keep = np.zeros((sh, sw), dtype=bool)
    for idx, pts in enumerate(comps):
        if idx == 0:
            for r, c in pts:
                keep[r, c] = True
            continue
        if len(pts) < min_area:
            continue
        arr_p = np.array(pts)
        cy, cx = arr_p[:, 0].mean(), arr_p[:, 1].mean()
        d = math.hypot(cx - m_cx, cy - m_cy)
        span_x = arr_p[:, 1].max() - arr_p[:, 1].min() + 1
        span_y = arr_p[:, 0].max() - arr_p[:, 1].min() + 1
        if d <= max_dist_from_main and not (span_y > span_x * 2.4 and len(pts) < 90):
            for r, c in pts:
                keep[r, c] = True
    keep_im = Image.fromarray((keep * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))
    keep_dil = np.array(keep_im) > 128
    sub_out = out[y0:y1, x0:x1]
    sub_out[~keep_dil] = 0
    out[y0:y1, x0:x1] = sub_out
    return out


def clean_brow_ink(
    arr: Any,
    min_area: int = 20,
    max_dist_from_main: float = 28.0,
    ink: tuple[int, int, int] = (42, 62, 108),
    boost: float = 1.15,
) -> Any:
    """眉笔清洗：去碎点后把混肤光晕 RGB 替换为柔深蓝动漫眉墨。

    对照参考脚本 ``clean_brow_ink``；不做生硬贴纸厚度，仅小幅提升可读对比度。
    """

    np = _require_np()
    out = keep_main_strokes(arr, min_area=min_area, max_dist_from_main=max_dist_from_main)
    a = out[..., 3].astype(np.float32) / 255.0
    a_boost = np.clip(a * boost, 0.0, 1.0)
    vis = a_boost > 0.04
    out[..., 0] = np.where(vis, ink[0], 0).astype(np.uint8)
    out[..., 1] = np.where(vis, ink[1], 0).astype(np.uint8)
    out[..., 2] = np.where(vis, ink[2], 0).astype(np.uint8)
    out[..., 3] = np.clip(a_boost * 255.0, 0, 255).astype(np.uint8)
    return out


def extract_diff_feature(
    src: Any,
    blank: Any,
    box: tuple[int, int, int, int],
    interior_mask: Any | None = None,
    diff_lo: float = 14.0,
    diff_hi: float = 42.0,
    feather: int = 6,
) -> Any:
    """按 src 与空白底图的 RGB 欧氏距离提取面部特征，框边羽化。

    ``box`` 为像素坐标 ``(x0, y0, x1, y1)``；``interior_mask`` 为脸底内部区域掩码，
    防止下巴/脸颊外轮廓差异漏进眉眼嘴。返回 ``(H, W, 4)`` uint8 RGBA。
    """

    np = _require_np()
    src = _as_uint8_rgba(src, "extract_diff_feature")
    blank = _as_uint8_rgba(blank, "extract_diff_feature")
    x0, y0, x1, y1 = box
    H, W = src.shape[:2]
    out = np.zeros((H, W, 4), dtype=np.uint8)
    s = src[y0:y1, x0:x1].astype(np.float32)
    b = blank[y0:y1, x0:x1].astype(np.float32)
    valid = interior_mask[y0:y1, x0:x1] if interior_mask is not None else np.ones(s.shape[:2], dtype=bool)
    dist = np.sqrt(np.sum((s[..., :3] - b[..., :3]) ** 2, axis=-1))
    alpha = np.clip((dist - diff_lo) / (diff_hi - diff_lo), 0.0, 1.0) * valid.astype(np.float32)

    bh, bw = y1 - y0, x1 - x0
    yy, xx = np.mgrid[0:bh, 0:bw]
    edge_fade = np.minimum(
        np.minimum(xx / feather, (bw - 1 - xx) / feather),
        np.minimum(yy / feather, (bh - 1 - yy) / feather),
    )
    alpha *= np.clip(edge_fade, 0.0, 1.0)
    alpha = np.where(alpha < 0.08, 0.0, alpha)

    sub = np.zeros((bh, bw, 4), dtype=np.uint8)
    sub[..., :3] = s[..., :3].astype(np.uint8)
    sub[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    out[y0:y1, x0:x1] = sub
    return out


def split_eye_components(
    head: Any,
    blank: Any,
    eye_box: tuple[int, int, int, int],
    interior_mask: Any | None = None,
    iris_blue: float = 16.0,
    iris_lum: float = 32.0,
    iris_min_seed: int = 20,
) -> tuple[Any, Any, Any, Any, tuple[float, float], float]:
    """把一只睁眼在眼框内拆成 sclera / iris / lid / lash 四层 Live2D 部件。

    对照参考脚本 ``split_eye_components``：按亮度、蓝相与虹膜椭圆几何分层——
    虹膜含瞳孔与高光、上眼睑皮肤按睫毛拱二次曲线拟合、睫毛排除虹膜蓝影与外圈。
    返回 ``(sclera, iris, lid, lash, iris_center, lash_center_y)``，后两项为归一化画布坐标。
    阈值带默认值并对齐参考标定；角色专属规则在工程层组合时按需覆盖。
    """

    np = _require_np()
    Image, ImageFilter = _require_pil()
    head = _as_uint8_rgba(head, "split_eye_components head")
    blank = _as_uint8_rgba(blank, "split_eye_components blank")
    x0, y0, x1, y1 = eye_box
    H, W = head.shape[:2]
    s = head[y0:y1, x0:x1].astype(np.float32)
    b = blank[y0:y1, x0:x1].astype(np.float32)
    if interior_mask is None:
        valid = np.ones(s.shape[:2], dtype=bool)
    else:
        valid = interior_mask[y0:y1, x0:x1]
    bh, bw = y1 - y0, x1 - x0

    r, g, bl = s[..., 0], s[..., 1], s[..., 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * bl
    dist = np.sqrt(np.sum((s[..., :3] - b[..., :3]) ** 2, axis=-1)) * valid.astype(np.float32)

    eye_a = np.clip((dist - 15.0) / 36.0, 0.0, 1.0) * valid.astype(np.float32)
    eye_mask = eye_a > 0.25

    blue_chroma = bl - r
    iris_seed = eye_mask & (blue_chroma > iris_blue) & (lum > iris_lum)
    iy, ix = np.where(iris_seed)
    # 自适应瞳色：蓝相种子不足时，回退用眼框内较暗、有一定饱和度的像素作种子，
    # 不再只认蓝瞳；仍不足则抛出明确的标定不匹配提示。
    if len(ix) < iris_min_seed:
        chroma = np.maximum(np.maximum(r, g), bl) - np.minimum(np.minimum(r, g), bl)
        alt_seed = eye_mask & (lum < 150.0) & (chroma > 18.0)
        ay, ax = np.where(alt_seed)
        if len(ax) >= iris_min_seed:
            iris_seed = alt_seed
            iy, ix = ay, ax
    if len(ix) < iris_min_seed:
        raise RuntimeError(
            f"眼框 {eye_box} 内检测不到虹膜：当前瞳色与默认蓝相标定不匹配，"
            "请核对眼框位置，或在工程层放宽 iris_blue/iris_lum 阈值"
        )
    icx = float(np.median(ix))
    icy = float(np.median(iy))
    rx = max(14.0, (np.percentile(ix, 97) - np.percentile(ix, 3)) * 0.56)
    ry = max(14.0, (np.percentile(iy, 97) - np.percentile(iy, 3)) * 0.57)

    yy, xx = np.mgrid[0:bh, 0:bw]
    iris_r = np.sqrt(((xx - icx) / (rx * 1.02)) ** 2 + ((yy - icy) / (ry * 1.04)) ** 2)

    # 睫毛：仅取暖色暗墨上睫毛拱 + 外翼 + 眼褶，排除虹膜蓝影与外圈。
    is_iris_blue = (blue_chroma > 9.0) & (yy > icy - ry * 0.95)
    inside_iris_rim = (iris_r < 1.08) & (yy > icy - ry * 0.80)
    lash_ink = (
        np.clip((64.0 - lum) / 28.0, 0.0, 1.0)
        * eye_a
        * (~is_iris_blue).astype(np.float32)
        * (~inside_iris_rim).astype(np.float32)
    )
    upper_lash_zone = (yy < icy - ry * 0.30) | (
        (np.abs(xx - icx) > rx * 1.16) & (yy < icy + ry * 0.14)
    )
    lash_alpha = np.where(upper_lash_zone, lash_ink, 0.0)
    crease_zone = (
        (yy < icy - ry * 0.82)
        & (yy > icy - ry * 1.38)
        & (dist > 16.0)
        & (lum < 180.0)
        & (np.abs(xx - icx) < rx * 1.52)
    )
    lash_alpha = np.maximum(lash_alpha, np.where(crease_zone, eye_a * 0.72, 0.0))
    lash_alpha = np.where(lash_alpha < 0.12, 0.0, lash_alpha)

    lash_tmp = np.zeros((bh, bw, 4), dtype=np.uint8)
    lash_tmp[..., :3] = s[..., :3].astype(np.uint8)
    lash_tmp[..., 3] = np.clip(lash_alpha * 255.0, 0, 255).astype(np.uint8)
    lash_tmp = keep_main_strokes(lash_tmp, min_area=12, max_dist_from_main=46.0)
    lash_alpha = lash_tmp[..., 3].astype(np.float32) / 255.0

    # 虹膜：干净椭圆，含瞳孔与高光；顶部暗部用蓝宝石中位色回填。
    iris_disk = np.clip(1.0 - (iris_r - 0.86) / 0.16, 0.0, 1.0)
    iris_alpha = iris_disk * np.maximum(eye_a, (iris_r < 0.82).astype(np.float32))
    iris_rgb = s[..., :3].copy()
    top_dark = (iris_r < 0.96) & (yy < icy - ry * 0.35) & (lum < 58.0) & (blue_chroma < 14.0)
    if np.any(top_dark):
        sapphire_px = iris_rgb[(iris_r < 0.85) & (yy < icy) & (blue_chroma > 22.0)]
        fill_col = (
            np.median(sapphire_px, axis=0)
            if len(sapphire_px) > 10
            else np.array([34.0, 58.0, 118.0])
        )
        iris_rgb[top_dark] = fill_col
    iris_alpha = np.where(iris_alpha < 0.06, 0.0, iris_alpha)

    # 眼白：杏仁形孔径，膨胀填洞再轻腐蚀，高斯平滑后压出上睑冷阴影。
    sclera_region = (
        eye_mask & (yy >= icy - ry * 1.10) & (yy <= icy + ry * 1.08)
    ) | (iris_r < 0.96)
    sclera_region = sclera_region & valid
    sm_img = Image.fromarray((sclera_region * 255).astype(np.uint8))
    sm_img = sm_img.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(7))
    sm_img = sm_img.filter(ImageFilter.GaussianBlur(1.0))
    sclera_alpha = (np.array(sm_img, dtype=np.float32) / 255.0) * valid.astype(np.float32)
    sclera_alpha = np.where(
        sclera_alpha < 0.16, 0.0, np.clip((sclera_alpha - 0.16) / 0.64, 0.0, 1.0)
    )

    sclera_rgb = np.zeros((bh, bw, 3), dtype=np.float32)
    top_shade = np.clip((icy - ry * 0.16 - yy) / (ry * 0.85), 0.0, 1.0)
    sclera_rgb[..., 0] = 252.0 - top_shade * 26.0
    sclera_rgb[..., 1] = 252.0 - top_shade * 20.0
    sclera_rgb[..., 2] = 255.0 - top_shade * 8.0

    # 上眼睑皮肤：沿睫毛拱拟合二次曲线，向上 32px 成带状羽化盖。
    lid_skin_full = np.zeros((H, W, 4), dtype=np.uint8)
    arch_xs: list[float] = []
    arch_ys: list[float] = []
    for col in range(bw):
        ys_col = np.where((lash_alpha[:, col] > 0.35) & (yy[:, col] < icy))[0]
        if len(ys_col) > 0:
            y_mid = float(np.percentile(ys_col, 72))
            arch_xs.append(float(col))
            arch_ys.append(y_mid)
    lid_alpha = np.zeros((bh, bw), dtype=np.float32)
    if len(arch_xs) >= 12:
        ax_arr = np.array(arch_xs)
        ay_arr = np.array(arch_ys)
        coeffs = np.polyfit(ax_arr, ay_arr, 2)
        x_lo, x_hi = ax_arr.min() - 3.0, ax_arr.max() + 3.0
        for col in range(bw):
            if x_lo <= col <= x_hi:
                y_curve = float(np.polyval(coeffs, col))
                h_fade = min(1.0, (col - x_lo) / 6.0, (x_hi - col) / 6.0)
                v_bot = np.clip((y_curve + 1.5 - yy[:, col]) / 2.2, 0.0, 1.0)
                v_top = np.clip((yy[:, col] - (y_curve - 32.0)) / 13.0, 0.0, 1.0)
                lid_alpha[:, col] = v_bot * v_top * h_fade
        lid_alpha *= valid.astype(np.float32)
        lid_alpha = np.where(lid_alpha < 0.03, 0.0, lid_alpha)

    lid_skin_full[y0:y1, x0:x1, :3] = b[..., :3].astype(np.uint8)
    lid_skin_full[y0:y1, x0:x1, 3] = np.clip(lid_alpha * 255.0, 0, 255).astype(np.uint8)

    sclera_full = np.zeros((H, W, 4), dtype=np.uint8)
    sclera_full[y0:y1, x0:x1, :3] = sclera_rgb.astype(np.uint8)
    sclera_full[y0:y1, x0:x1, 3] = np.clip(sclera_alpha * 255.0, 0, 255).astype(np.uint8)

    iris_full = np.zeros((H, W, 4), dtype=np.uint8)
    iris_full[y0:y1, x0:x1, :3] = iris_rgb.astype(np.uint8)
    iris_full[y0:y1, x0:x1, 3] = np.clip(iris_alpha * 255.0, 0, 255).astype(np.uint8)

    lash_full = np.zeros((H, W, 4), dtype=np.uint8)
    lash_full[y0:y1, x0:x1] = lash_tmp

    ly_px, _ = np.where(lash_alpha > 0.35)
    lash_cy = (
        (y0 + float(np.mean(ly_px))) / H
        if len(ly_px)
        else (y0 + icy - ry * 0.5) / H
    )
    iris_center = ((x0 + icx) / W, (y0 + icy) / H)

    # 层像素下限告警：0 像素/几像素的眼皮、睫毛层不静默产出，明确提示标定或检出问题。
    lid_px = int((lid_alpha > 0.1).sum())
    lash_px = int((lash_alpha > 0.1).sum())
    if lid_px < 24:
        _logger.warning(
            "上眼睑层仅 %d px（眼框 %s）：可能眼框/睫毛未检出，或瞳色与阈值标定不匹配",
            lid_px, eye_box,
        )
    if lash_px < 12:
        _logger.warning(
            "睫毛层仅 %d px（眼框 %s）：可能睫毛压在虹膜内，或睫毛暗部阈值过严",
            lash_px, eye_box,
        )

    return sclera_full, iris_full, lid_skin_full, lash_full, iris_center, lash_cy


def _paste_box(full: Any, small: Any, x0: int, y0: int, width: int, height: int) -> None:
    """把小图贴回画布，越界部分裁剪，避免切片形状不符。"""

    np = _require_np()
    x0 = max(0, x0)
    y0 = max(0, y0)
    x1 = min(width, x0 + small.width)
    y1 = min(height, y0 + small.height)
    if x1 <= x0 or y1 <= y0:
        return
    crop = small.crop((0, 0, x1 - x0, y1 - y0))
    full[y0:y1, x0:x1] = np.array(crop)


def make_anime_pout_and_surprised_mouths(
    width: int,
    height: int,
    mouth_cx: float,
    mouth_cy: float,
    box: tuple[int, int] = (96, 72),
    supersample: int = 4,
) -> tuple[Any, Any]:
    """4x 超采样绘制噘嘴（'︿'）与惊讶嘴（'o'）两张全画布差分。

    对照参考脚本 ``make_anime_pout_and_surprised_mouths``：噘嘴为下弯弧线 + 唇色阴影，
    惊讶嘴为竖椭圆分层（外描边 / 珊瑚内腔 / 舌面高光 / 齿痕）。返回 ``(pout, surprised)``。
    """

    np = _require_np()
    from PIL import Image, ImageDraw

    bw, bh = box
    s = max(1, int(supersample))
    x0 = int(round(mouth_cx - bw / 2))
    y0 = int(round(mouth_cy - bh / 2))

    # 噘嘴：下弯 tsundere 弧线 + 下唇柔粉阴影。
    p_im = Image.new("RGBA", (bw * s, bh * s), (0, 0, 0, 0))
    pd = ImageDraw.Draw(p_im)
    cx, cy = (bw * s) / 2.0, (bh * s) / 2.0
    pd.ellipse([cx - 26, cy + 4, cx + 26, cy + 28], fill=(238, 168, 166, 90))
    pts: list[tuple[float, float]] = []
    for i in range(41):
        u = (i / 40.0) * 2.0 - 1.0
        px = cx + u * 54.0
        py = cy - 6.0 + (u * u) * 22.0 - math.exp(-u * u * 6.0) * 5.0
        pts.append((px, py))
    pd.line(pts, fill=(92, 56, 62, 245), width=9, joint="curve")
    pd.line(pts[10:31], fill=(74, 42, 48, 255), width=10, joint="curve")
    p_small = p_im.resize((bw, bh), Image.Resampling.LANCZOS)
    pout_full = np.zeros((height, width, 4), dtype=np.uint8)
    _paste_box(pout_full, p_small, x0, y0, width, height)

    # 惊讶嘴：竖椭圆分层描边 / 珊瑚内腔 / 舌面高光 / 顶部齿痕。
    o_im = Image.new("RGBA", (bw * s, bh * s), (0, 0, 0, 0))
    od = ImageDraw.Draw(o_im)
    rx, ry = 40.0, 50.0
    oy = cy + 8.0
    od.ellipse([cx - rx - 7, oy - ry - 7, cx + rx + 7, oy + ry + 7], fill=(82, 48, 56, 255))
    od.ellipse([cx - rx, oy - ry, cx + rx, oy + ry], fill=(196, 92, 102, 255))
    od.ellipse(
        [cx - rx * 0.78, oy - ry * 0.12, cx + rx * 0.78, oy + ry * 0.92],
        fill=(246, 152, 158, 255),
    )
    od.ellipse(
        [cx - rx * 0.40, oy + ry * 0.15, cx + rx * 0.40, oy + ry * 0.65],
        fill=(255, 190, 192, 175),
    )
    od.pieslice(
        [cx - rx * 0.68, oy - ry * 0.96, cx + rx * 0.68, oy - ry * 0.25],
        start=195,
        end=345,
        fill=(255, 250, 248, 210),
    )
    o_small = o_im.resize((bw, bh), Image.Resampling.LANCZOS)
    surp_full = np.zeros((height, width, 4), dtype=np.uint8)
    _paste_box(surp_full, o_small, x0, y0, width, height)

    return pout_full, surp_full


def tight_crop_bbox(arr: Any, pad: int = 12) -> tuple[tuple[int, int, int, int], tuple[float, float, float, float]]:
    """紧裁剪有效像素并返回像素包围盒与归一化包围盒。

    归一化坐标相对原图画布，保证部件贴回原位时对齐。
    """

    np = _require_np()
    arr = _as_uint8_rgba(arr, "tight_crop_bbox")
    H, W = arr.shape[:2]
    ys, xs = np.where(arr[..., 3] > 10)
    if len(xs) == 0:
        raise RuntimeError("部件 alpha 为空，无法裁剪")
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(W, int(xs.max()) + 1 + pad)
    y1 = min(H, int(ys.max()) + 1 + pad)
    norm = (x0 / W, y0 / H, x1 / W, y1 / H)
    return (x0, y0, x1, y1), norm


# ---------- 配置驱动组装 ----------


@dataclass
class PartExtractSpec:
    """单个部件的提取配置。"""

    part_id: str
    name: str
    part_kind: str
    source: str
    image_path: str | None = None
    parent_id: str | None = None
    linked_ids: list[str] = field(default_factory=list)
    hide_in_list: bool = False
    explode_z: float = 0.0
    grid: tuple[int, int] = (1, 1)
    pivot: tuple[float, float] | None = None
    # 差分提取：与哪张空白底图做差分、特征框（像素坐标）
    diff_blank: str | None = None
    diff_box: tuple[int, int, int, int] | None = None
    diff_lo: float = 14.0
    diff_hi: float = 42.0
    interior_mask: bool = True
    interior_erode: int = 3
    clean_specks: bool = True
    keep_strokes: bool = False
    bleed_iters: int = 3
    pad: int = 12
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "part_id": self.part_id,
            "name": self.name,
            "part_kind": self.part_kind,
            "source": self.source,
            "image_path": self.image_path,
            "parent_id": self.parent_id,
            "linked_ids": list(self.linked_ids),
            "hide_in_list": self.hide_in_list,
            "explode_z": self.explode_z,
            "grid": list(self.grid),
            "pivot": list(self.pivot) if self.pivot else None,
            "diff_blank": self.diff_blank,
            "diff_box": list(self.diff_box) if self.diff_box else None,
            "diff_lo": self.diff_lo,
            "diff_hi": self.diff_hi,
            "interior_mask": self.interior_mask,
            "interior_erode": self.interior_erode,
            "clean_specks": self.clean_specks,
            "keep_strokes": self.keep_strokes,
            "bleed_iters": self.bleed_iters,
            "pad": self.pad,
            "meta": self.meta,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PartExtractSpec":
        grid = data.get("grid", (1, 1))
        diff_box = data.get("diff_box")
        return cls(
            part_id=data.get("part_id", ""),
            name=data.get("name", ""),
            part_kind=data.get("part_kind", ""),
            source=data.get("source", ""),
            image_path=data.get("image_path"),
            parent_id=data.get("parent_id"),
            linked_ids=list(data.get("linked_ids", [])),
            hide_in_list=bool(data.get("hide_in_list", False)),
            explode_z=float(data.get("explode_z", 0.0)),
            grid=(int(grid[0]), int(grid[1])) if grid else (1, 1),
            pivot=tuple(data["pivot"]) if data.get("pivot") else None,
            diff_blank=data.get("diff_blank"),
            diff_box=tuple(diff_box) if diff_box else None,
            diff_lo=float(data.get("diff_lo", 14.0)),
            diff_hi=float(data.get("diff_hi", 42.0)),
            interior_mask=bool(data.get("interior_mask", True)),
            interior_erode=int(data.get("interior_erode", 3)),
            clean_specks=bool(data.get("clean_specks", True)),
            keep_strokes=bool(data.get("keep_strokes", False)),
            bleed_iters=int(data.get("bleed_iters", 3)),
            pad=int(data.get("pad", 12)),
            meta=data.get("meta", {}),
        )


@dataclass
class RigExtractConfig:
    """一次提取工程的画布、锚点与腮红配置。"""

    character_id: str
    model_format: str = "rig2d"
    canvas_size: tuple[int, int] | None = None
    anchors: dict[str, tuple[float, float]] = field(default_factory=dict)
    blush_uv: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)


def _load_sheet(image: Any, key_green: bool) -> Any:
    np = _require_np()
    arr = chroma_key_green(image) if key_green else np.array(image.convert("RGBA"), dtype=np.uint8)
    return arr


def extract_project(
    specs: Sequence[PartExtractSpec],
    source_dir: str | Path,
    output_dir: str | Path,
    config: RigExtractConfig,
    parts_subdir: str = "parts",
) -> CharacterRig:
    """按配置把绿幕 sheet / 差分特征提取成部件 PNG，并组装成 `CharacterRig`。

    ``source_dir`` 内放分层 sheet；``output_dir`` 下生成 ``parts_subdir`` 部件目录与 rig 清单 JSON。
    """

    np = _require_np()
    Image, _ = _require_pil()
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    parts_dir = output_dir / parts_subdir
    parts_dir.mkdir(parents=True, exist_ok=True)

    sheets: dict[str, Any] = {}
    blanks: dict[str, Any] = {}

    def ensure_sheet(name: str) -> Any:
        if name not in sheets:
            image = Image.open(source_dir / name).convert("RGBA")
            sheets[name] = _load_sheet(image, key_green=True)
        return sheets[name]

    parts: list[RigPart] = []
    for spec in specs:
        src_arr = ensure_sheet(spec.source)
        if spec.diff_blank and spec.diff_box:
            if spec.diff_blank not in blanks:
                blank_image = Image.open(source_dir / spec.diff_blank).convert("RGBA")
                blanks[spec.diff_blank] = _load_sheet(blank_image, key_green=True)
            interior = None
            if spec.interior_mask:
                interior = _build_interior_mask(blanks[spec.diff_blank], spec.interior_erode)
            arr = extract_diff_feature(
                src_arr,
                blanks[spec.diff_blank],
                spec.diff_box,
                interior_mask=interior,
                diff_lo=spec.diff_lo,
                diff_hi=spec.diff_hi,
            )
        else:
            arr = src_arr.copy()

        if spec.clean_specks:
            arr = clean_alpha_specks(arr)
        if spec.keep_strokes:
            arr = keep_main_strokes(arr)

        pixel_box, norm_bbox = tight_crop_bbox(arr, pad=spec.pad)
        crop = bleed_rgb_into_transparent(arr[pixel_box[1]:pixel_box[3], pixel_box[0]:pixel_box[2]], iters=spec.bleed_iters)

        filename = spec.image_path or f"{spec.part_id}.png"
        Image.fromarray(crop, "RGBA").save(parts_dir / filename)

        part = RigPart(
            part_id=spec.part_id,
            name=spec.name,
            part_kind=spec.part_kind,
            image_path=f"{parts_subdir}/{filename}",
            parent_id=spec.parent_id,
            pivot=spec.pivot,
            bbox=norm_bbox,
            explode_z=spec.explode_z,
            linked_ids=spec.linked_ids,
            hide_in_list=spec.hide_in_list,
            grid=spec.grid,
            meta=spec.meta,
        )
        parts.append(part)

    return CharacterRig(
        character_id=config.character_id,
        model_format=config.model_format,
        parts=parts,
        canvas_size=config.canvas_size,
        anchors=config.anchors,
        blush_uv=config.blush_uv,
        meta=config.meta,
    )


# ---------- 外部参考清单双向转换 ----------


def manifest_to_rig(data: dict[str, Any], character_id: str | None = None) -> CharacterRig:
    """把参考仓库风格的 ``rig_manifest.json`` 转成内部 `CharacterRig`。"""

    parts: list[RigPart] = []
    for layer in data.get("layers", []):
        grid = (layer.get("cols", 1), layer.get("rows", 1))
        part = RigPart(
            part_id=layer.get("id", ""),
            name=layer.get("label", layer.get("id", "")),
            part_kind="layer",
            image_path=layer.get("file"),
            bbox=tuple(layer["bbox"]) if layer.get("bbox") else None,
            explode_z=float(layer.get("explodeZ", 0.0)),
            linked_ids=list(layer.get("linkedIds", [])),
            hide_in_list=bool(layer.get("hideInList", False)),
            grid=(int(grid[0]), int(grid[1])),
        )
        parts.append(part)
    canvas = None
    if data.get("canvasW") and data.get("canvasH"):
        canvas = (int(data["canvasW"]), int(data["canvasH"]))
    return CharacterRig(
        character_id=character_id or data.get("character_id", "imported"),
        model_format="rig2d",
        parts=parts,
        canvas_size=canvas,
        anchors={k: tuple(v) for k, v in data.get("anchors", {}).items()},
        blush_uv=data.get("blushUV", {}),
    )


def rig_to_manifest(rig: CharacterRig) -> dict[str, Any]:
    """把内部 `CharacterRig` 导出为参考清单风格 JSON。"""

    layers: list[dict[str, Any]] = []
    for part in rig.parts:
        entry: dict[str, Any] = {
            "id": part.part_id,
            "label": part.name,
            "file": part.image_path,
            "cols": part.grid[0],
            "rows": part.grid[1],
            "explodeZ": part.explode_z,
            "bbox": list(part.bbox) if part.bbox else None,
            "hideInList": part.hide_in_list,
        }
        if part.linked_ids:
            entry["linkedIds"] = list(part.linked_ids)
        layers.append(entry)
    manifest: dict[str, Any] = {"layers": layers}
    if rig.canvas_size:
        manifest["canvasW"], manifest["canvasH"] = rig.canvas_size
    if rig.anchors:
        manifest["anchors"] = {k: list(v) for k, v in rig.anchors.items()}
    if rig.blush_uv:
        manifest["blushUV"] = rig.blush_uv
    return manifest


def save_rig_manifest(rig: CharacterRig, path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(rig_to_manifest(rig), ensure_ascii=False, indent=2), encoding="utf-8")
    return output
