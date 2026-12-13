"""工程级 25 部件提取流水线。

对照参考仓库 ``scripts/build_rig_assets.py`` 的 ``main()``：把分层绿幕 sheet 按
几何 + 颜色规则拆成部件，复用 :mod:`galgame_toolkit.rig.extract` 里的通用像素原语，
计算锚点与腮红 UV，并产出部件清单与 QA 重组图。

边界说明：参考脚本里的解剖盒、颜色阈值、几何位置是针对单张角色手写的标定值。
本模块把这些规则提为 :class:`ReferenceRigConfig` 配置字段，默认值对齐参考标定，
工程层可按角色覆盖；核心提取原语本身不绑定特定角色名或素材。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from . import extract as ex
from .parts import CharacterRig, RigPart

# 参考工程的 10 张分层 sheet 文件名（不带扩展名）。
REFERENCE_SHEETS: list[str] = [
    "00_master_portrait",
    "01_body_clean",
    "02_back_hair",
    "03_whale_tail",
    "04_front_hair",
    "05_headdress_ears",
    "06_head_clean",
    "07_face_closed_eyes",
    "08_face_open_mouth",
    "09_face_blank_skin",
]


@dataclass(frozen=True)
class LayerSpec:
    """单个输出部件的工程规格（对齐参考 ``layer_specs`` 一项）。"""

    part_id: str
    label: str
    file: str
    part_kind: str
    grid: tuple[int, int] = (12, 12)
    explode_z: float = 0.0
    wire_color: list[float] = field(default_factory=lambda: [0.35, 0.85, 1.0, 0.42])
    hide_in_list: bool = False
    linked_ids: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class HeaddressEarsRule:
    """头饰 / 双耳三类拆分的颜色与几何规则（默认对齐参考标定）。"""

    lace_lum_min: float = 195.0
    lace_neutral: float = 35.0
    lace_y_max: int = 365
    bow_x_min: int = 965
    bow_x_max: int = 1105
    bow_y_min: int = 265
    bow_y_max: int = 365
    bow_b_min: float = 165.0
    bow_g_min: float = 128.0
    bow_r_max: float = 145.0
    ear_side_offset: float = 125.0
    ear_left_y_min: int = 335
    ear_right_y_min: int = 330
    protect_dilate: int = 11
    refine_max: int = 5
    refine_min: int = 5


@dataclass
class ReferenceRigConfig:
    """参考工程提取配置。

    ``face_boxes`` 以像素坐标 ``(x0, y0, x1, y1)`` 给出眉/眼/嘴解剖盒；缺省时按
    脸底包围盒比例推算。颜色与几何规则集中在 ``headdress_ears``。
    """

    character_id: str = "reference"
    sheets: Sequence[str] = field(default_factory=lambda: list(REFERENCE_SHEETS))
    sheet_dir: str = "raw_flow"
    parts_subdir: str = "parts"
    brow_left_box: tuple[int, int, int, int] | None = None
    brow_right_box: tuple[int, int, int, int] | None = None
    eye_left_box: tuple[int, int, int, int] | None = None
    eye_right_box: tuple[int, int, int, int] | None = None
    mouth_box: tuple[int, int, int, int] | None = None
    interior_erode: int = 3
    pad: int = 10
    headdress_ears: HeaddressEarsRule = field(default_factory=HeaddressEarsRule)
    layers: list[LayerSpec] = field(default_factory=list)


# ---------- 角色级拆分原语 ----------


def split_ahoge_pinched(
    front_arr: Any,
    scan_lo: int = 40,
    scan_hi: int = 170,
    feather: float = 6.0,
) -> tuple[Any, Any, int, float]:
    """沿行扫描找呆毛与发顶之间最窄颈部 ``pinch_y``，上下 6px 羽化拆分。

    返回 ``(ahoge_arr, front_hair_arr, pinch_y, ahoge_root_x)``，坐标为画布像素。
    对照参考脚本 04_front_hair 拆分段。
    """

    np = ex._require_np()
    front_arr = ex._as_uint8_rgba(front_arr, "split_ahoge_pinched")
    H, W = front_arr.shape[:2]
    ys, xs = np.where(front_arr[..., 3] > 20)
    if len(xs) == 0:
        raise RuntimeError("前发 alpha 为空，无法拆分呆毛")
    y_top = int(ys.min())

    row_widths: list[tuple[int, int, int]] = []
    for y in range(y_top + scan_lo, min(y_top + scan_hi, H)):
        xs_row = np.where(front_arr[y, :, 3] > 30)[0]
        w_row = int(xs_row.max() - xs_row.min()) if len(xs_row) > 0 else 9999
        row_widths.append((y, w_row, len(xs_row)))
    if not row_widths:
        raise RuntimeError("前发扫描区间内没有有效像素")
    pinch_y, _, pinch_cnt = min(row_widths, key=lambda t: t[2])
    xs_pinch = np.where(front_arr[pinch_y, :, 3] > 30)[0]
    ahoge_root_x = float(np.mean(xs_pinch)) if len(xs_pinch) else W * 0.46

    yy_full = np.arange(H)[:, None]
    ahoge_mask = np.clip((pinch_y + 4 - yy_full) / feather, 0.0, 1.0)
    ahoge_arr = front_arr.copy()
    ahoge_arr[..., 3] = np.clip(ahoge_arr[..., 3].astype(np.float32) * ahoge_mask, 0, 255).astype(np.uint8)
    front_hair_arr = front_arr.copy()
    front_hair_arr[..., 3] = np.clip(
        front_hair_arr[..., 3].astype(np.float32) * (1.0 - ahoge_mask), 0, 255
    ).astype(np.uint8)
    return ahoge_arr, front_hair_arr, pinch_y, ahoge_root_x


def split_headdress_ears(
    he_arr: Any,
    rule: HeaddressEarsRule | None = None,
) -> tuple[Any, Any, Any]:
    """把头饰 sheet 拆成 maid_headdress / ear_left / ear_right 三类掩码。

    白色蕾丝头饰与天蓝蝴蝶结先保护（膨胀），剩余左右两侧为鲸鳍耳；掩码做
    Max/Min 平滑。返回 ``(headdress, ear_left, ear_right)`` 全画布 RGBA。
    对照参考脚本 05_headdress_ears 拆分段。
    """

    np = ex._require_np()
    Image, ImageFilter = ex._require_pil()
    rule = rule or HeaddressEarsRule()
    he_arr = ex._as_uint8_rgba(he_arr, "split_headdress_ears")
    H, W = he_arr.shape[:2]

    ys, xs = np.where(he_arr[..., 3] > 20)
    if len(xs) == 0:
        raise RuntimeError("头饰 alpha 为空，无法拆分双耳")
    he_cx = 0.5 * (xs.min() + xs.max())

    hr = he_arr[..., 0].astype(np.float32)
    hg = he_arr[..., 1].astype(np.float32)
    hb = he_arr[..., 2].astype(np.float32)
    ha = he_arr[..., 3]
    hlum = 0.299 * hr + 0.587 * hg + 0.114 * hb
    yy, xx = np.mgrid[0:H, 0:W]

    white_lace = (
        (ha > 30)
        & (hlum > rule.lace_lum_min)
        & (np.abs(hr - hb) < rule.lace_neutral)
        & (yy < rule.lace_y_max)
    )
    sky_bow = (
        (ha > 30)
        & (xx > rule.bow_x_min)
        & (xx < rule.bow_x_max)
        & (yy > rule.bow_y_min)
        & (yy < rule.bow_y_max)
        & (hb > rule.bow_b_min)
        & (hg > rule.bow_g_min)
        & (hr < rule.bow_r_max)
    )
    protect_raw = white_lace | sky_bow
    protect = np.array(
        Image.fromarray((protect_raw * 255).astype(np.uint8)).filter(
            ImageFilter.MaxFilter(rule.protect_dilate)
        )
    ) > 128

    is_left_ear = (ha > 15) & (xx < he_cx - rule.ear_side_offset) & (yy > rule.ear_left_y_min) & (~protect)
    is_right_ear = (ha > 15) & (xx > he_cx + rule.ear_side_offset) & (yy > rule.ear_right_y_min) & (~protect)

    def refine(mask: Any) -> Any:
        im = Image.fromarray((mask * 255).astype(np.uint8))
        im = im.filter(ImageFilter.MaxFilter(rule.refine_max)).filter(ImageFilter.MinFilter(rule.refine_min))
        return np.array(im) > 128

    m_ear_l = refine(is_left_ear)
    m_ear_r = refine(is_right_ear)
    m_headdress = (ha > 15) & (~m_ear_l) & (~m_ear_r)

    ear_l_arr = he_arr.copy()
    ear_l_arr[~m_ear_l] = 0
    ear_r_arr = he_arr.copy()
    ear_r_arr[~m_ear_r] = 0
    headdress_arr = he_arr.copy()
    headdress_arr[~m_headdress] = 0
    return headdress_arr, ear_l_arr, ear_r_arr


# ---------- 参考工程 25 层规格 ----------


def default_reference_layers() -> list[LayerSpec]:
    """对齐参考仓库 ``layer_specs`` 的 25 层规格（网格/深度/关联/隐藏）。"""

    eye_links = ["iris", "lid", "lash", "closed"]
    eye_suffix = {"iris": "iris", "lid": "lid", "lash": "lash", "closed": "closed"}
    layers: list[LayerSpec] = [
        LayerSpec("whale_tail", "Whale Tail", "whale_tail.png", "body", (24, 24), -3.4, [0.30, 0.72, 1.0, 0.45], False, [],
                  {"spring": {"segment": "tail_base"}}),
        LayerSpec("back_hair", "Back Wavy Hair", "back_hair.png", "hair", (28, 32), -2.3, [0.38, 0.78, 1.0, 0.40], False, [],
                  {"spring": {"segment": "back_hair"}}),
        LayerSpec("body", "Maid Dress & Body", "body.png", "body", (30, 36), -1.2, [0.60, 0.85, 1.0, 0.36], False, [],
                  {"spring": {"segment": "chest_y"}}),
        LayerSpec("ear_left", "Left Whale Ear", "ear_left.png", "ear", (14, 14), -0.4, [0.35, 0.90, 0.95, 0.50], False, [],
                  {"spring": {"segment": "ear_left"}}),
        LayerSpec("ear_right", "Right Whale Ear", "ear_right.png", "ear", (14, 14), -0.4, [0.35, 0.90, 0.95, 0.50], False, [],
                  {"spring": {"segment": "ear_right"}}),
        LayerSpec("maid_headdress", "Maid Headdress", "maid_headdress.png", "headgear", (22, 16), 0.2, [0.92, 0.94, 1.0, 0.45], False),
        LayerSpec("face_base", "Face Skin Base", "face_base.png", "face", (32, 32), 0.8, [1.0, 0.65, 0.78, 0.45], False),
    ]
    for side in ("left", "right"):
        suffix = "L" if side == "left" else "R"
        prefix = f"eye_{side}"
        links = [f"{prefix}_{eye_links[i]}" for i in range(4)]
        layers.append(
            LayerSpec(f"{prefix}_sclera", f"Eye {suffix}", f"{prefix}_sclera.png", "eye", (14, 14), 1.45,
                      [0.95, 0.50, 0.80, 0.50], False, links)
        )
        for sub in ("iris", "lid", "lash", "closed"):
            layers.append(
                LayerSpec(f"{prefix}_{sub}", f"Eye {suffix} {sub}", f"{prefix}_{sub}.png", "eye",
                          (14, 12) if sub != "iris" else (12, 12),
                          {"iris": 1.50, "lid": 1.53, "lash": 1.55, "closed": 1.55}[sub],
                          {"iris": [0.25, 0.85, 1.0, 0.65], "lid": [1.0, 0.70, 0.80, 0.40],
                           "lash": [0.95, 0.50, 0.80, 0.50], "closed": [0.95, 0.50, 0.80, 0.50]}[sub],
                          True)
            )
    layers.extend([
        LayerSpec("brow_left", "Left Eyebrow", "brow_left.png", "brow", (12, 8), 2.55, [0.75, 0.85, 1.0, 0.50], True),
        LayerSpec("brow_right", "Right Eyebrow", "brow_right.png", "brow", (12, 8), 2.55, [0.75, 0.85, 1.0, 0.50], True),
        LayerSpec("mouth_closed", "Mouth", "mouth_closed.png", "mouth", (12, 8), 1.60, [1.0, 0.55, 0.72, 0.55], False,
                  ["mouth_open", "mouth_pout", "mouth_surprised"]),
        LayerSpec("mouth_open", "Mouth Open", "mouth_open.png", "mouth", (12, 10), 1.60, [1.0, 0.55, 0.72, 0.55], True),
        LayerSpec("mouth_pout", "Mouth Pout", "mouth_pout.png", "mouth", (12, 8), 1.60, [1.0, 0.55, 0.72, 0.55], True),
        LayerSpec("mouth_surprised", "Mouth Surprised", "mouth_surprised.png", "mouth", (12, 10), 1.60, [1.0, 0.55, 0.72, 0.55], True),
        LayerSpec("front_hair", "Front Hair & Bangs", "front_hair.png", "hair", (30, 30), 2.4, [0.25, 0.90, 1.0, 0.48], False, [],
                  {"spring": {"segment": "bangs_x"}}),
        LayerSpec("ahoge", "Ahoge (Cowlick)", "ahoge.png", "hair", (16, 16), 3.1, [0.40, 0.95, 1.0, 0.55], False, [],
                  {"spring": {"segment": "ahoge"}}),
    ])
    return layers


def _centroid(arr: Any) -> tuple[float, float] | None:
    if arr is None:
        return None
    np = ex._require_np()
    ys, xs = np.where(arr[..., 3] > 20)
    if len(xs) == 0:
        return None
    return float(np.mean(xs)), float(np.mean(ys))


def _face_boxes(blank: Any, config: ReferenceRigConfig) -> dict[str, tuple[int, int, int, int]]:
    """眉/眼/嘴解剖盒；配置缺省时按脸底包围盒比例推算。"""

    np = ex._require_np()
    blank = ex._as_uint8_rgba(blank, "_face_boxes blank")
    ys, xs = np.where(blank[..., 3] > 30)
    if len(xs) == 0:
        raise RuntimeError("空白脸底 alpha 为空，无法推算解剖盒")
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    hcx = 0.5 * (x0 + x1)
    box = config.brow_left_box or (x0 + 4, int(y0 + 0.30 * (y1 - y0)), int(hcx - 4), int(y0 + 0.39 * (y1 - y0)))
    return {
        "brow_left": box,
        "brow_right": config.brow_right_box or (int(hcx + 4), int(y0 + 0.30 * (y1 - y0)), x1 - 4, int(y0 + 0.37 * (y1 - y0))),
        "eye_left": config.eye_left_box or (x0 + 2, int(y0 + 0.38 * (y1 - y0)), int(hcx - 2), int(y0 + 0.56 * (y1 - y0))),
        "eye_right": config.eye_right_box or (int(hcx + 2), int(y0 + 0.36 * (y1 - y0)), x1 - 2, int(y0 + 0.56 * (y1 - y0))),
        "mouth": config.mouth_box or (int(hcx - 0.28 * (x1 - x0)), int(y0 + 0.58 * (y1 - y0)), int(hcx + 0.28 * (x1 - x0)), int(y0 + 0.70 * (y1 - y0))),
    }


def compute_anchors(
    parts_arr: dict[str, Any],
    px_boxes: dict[str, tuple[int, int, int, int]],
    canvas: tuple[int, int],
    ahoge_root: float,
    pinch_y: int,
) -> dict[str, Any]:
    """按部件质心与像素盒计算归一化锚点、眨眼落点差与腮红 UV。

    对照参考脚本锚点段；缺像素的部件跳过，不补默认猜测值。
    """

    np = ex._require_np()
    W, H = canvas
    anchors: dict[str, Any] = {}

    def norm(px: float, py: float) -> tuple[float, float]:
        return (px / W, py / H)

    mouth = _centroid(parts_arr.get("mouth_closed"))
    if mouth:
        anchors["mouth"] = list(norm(*mouth))

    for side, pid in (("L", "eye_left"), ("R", "eye_right")):
        ctr = _centroid(parts_arr.get(f"{pid}_sclera") or parts_arr.get(pid))
        if ctr:
            anchors[f"eye{side}"] = list(norm(*ctr))
        closed_c = _centroid(parts_arr.get(f"{pid}_closed"))
        lash_c = _centroid(parts_arr.get(f"{pid}_lash"))
        if closed_c and lash_c:
            anchors[f"eye{side}LashDrop"] = float((closed_c[1] - lash_c[1]) * 2.0)

    for side, pid in (("L", "brow_left"), ("R", "brow_right")):
        ctr = _centroid(parts_arr.get(pid))
        if ctr:
            anchors[f"brow{side}"] = list(norm(*ctr))

    for side, pid in (("L", "ear_left"), ("R", "ear_right")):
        box = px_boxes.get(pid)
        if box:
            x0, y0, x1, y1 = box
            px = (x1 - 18) / W if side == "L" else (x0 + 18) / W
            py = (y0 + 0.35 * (y1 - y0)) / H
            anchors[f"ear{side}"] = [px, py]

    tail = px_boxes.get("whale_tail")
    if tail:
        x0, y0, x1, y1 = tail
        anchors["tailRoot"] = [((x0 + 65) / W), ((y0 + 0.72 * (y1 - y0)) / H)]

    head = px_boxes.get("face_base")
    if head:
        x0, y0, x1, y1 = head
        anchors["neck"] = [((x0 + x1) / 2) / W, ((y1 + 12) / H)]
        anchors["headCenter"] = [((x0 + x1) / 2) / W, ((y0 + y1) / 2) / H]
        anchors["faceRadius"] = [((x1 - x0) * 0.5) / W, ((y1 - y0) * 0.5) / H]

    body = px_boxes.get("body")
    if body:
        x0, y0, x1, y1 = body
        anchors["waist"] = [((x0 + x1) / 2) / W, ((y0 + 0.25 * (y1 - y0)) / H)]

    anchors["ahoge"] = [ahoge_root / W, pinch_y / H]

    # 腮红 UV：脸底裁剪 UV 空间内左右两点 + 半径。
    blush_uv: dict[str, Any] = {"left": [0.35, 0.72], "right": [0.65, 0.72], "radius": [0.16, 0.085]}
    fb = px_boxes.get("face_base")
    eye_l = anchors.get("eyeL")
    eye_r = anchors.get("eyeR")
    if fb and eye_l and eye_r:
        fx0, fy0, fx1, fy1 = fb
        fb_w, fb_h = fx1 - fx0, fy1 - fy0
        blush_uv["left"] = [((eye_l[0] * W - 6) - fx0) / fb_w, ((eye_l[1] * H + 42) - fy0) / fb_h]
        blush_uv["right"] = [((eye_r[0] * W + 6) - fx0) / fb_w, ((eye_r[1] * H + 42) - fy0) / fb_h]

    return {"anchors": anchors, "blush_uv": blush_uv}


def build_reference_rig(
    config: ReferenceRigConfig,
    source_dir: str | Path,
    output_dir: str | Path,
) -> CharacterRig:
    """按参考工程流程提取 25 部件、计算锚点/腮红 UV 并落盘。

    ``source_dir`` 内放分层绿幕 sheet（文件名见 :data:`REFERENCE_SHEETS`）；
    ``output_dir`` 下生成部件目录与 rig 清单 JSON。缺 sheet 或缺解剖盒时给出明确错误，
    不静默产出全透明部件。
    """

    np = ex._require_np()
    Image, _ = ex._require_pil()
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    parts_dir = output_dir / config.parts_subdir
    parts_dir.mkdir(parents=True, exist_ok=True)

    sheets: dict[str, Any] = {}
    for name in config.sheets:
        image = Image.open(source_dir / f"{name}.png").convert("RGBA")
        sheets[name] = ex.clean_alpha_specks(ex.chroma_key_green(image))
    master = sheets.get("00_master_portrait")
    if master is None:
        raise RuntimeError("缺少 00_master_portrait 主立绘，无法确定画布尺寸")
    H, W = master.shape[:2]

    head_open = sheets["06_head_clean"]
    head_closed = sheets["07_face_closed_eyes"]
    head_mouth = sheets["08_face_open_mouth"]
    head_blank = sheets["09_face_blank_skin"]

    interior = ex._build_interior_mask(head_blank, config.interior_erode)
    boxes = _face_boxes(head_blank, config)

    # 前发 / 呆毛拆分；头饰 / 双耳拆分。
    ahoge_arr, front_hair_arr, pinch_y, ahoge_root_x = split_ahoge_pinched(sheets["04_front_hair"])
    headdress_arr, ear_l_arr, ear_r_arr = split_headdress_ears(sheets["05_headdress_ears"], config.headdress_ears)

    brow_l = ex.clean_brow_ink(
        ex.extract_diff_feature(head_open, head_blank, boxes["brow_left"], interior, 14, 34)
    )
    brow_r = ex.clean_brow_ink(
        ex.extract_diff_feature(head_open, head_blank, boxes["brow_right"], interior, 14, 34)
    )

    (
        el_sclera, el_iris, el_lid, el_lash, el_ctr, el_lash_cy,
    ) = ex.split_eye_components(head_open, head_blank, boxes["eye_left"], interior)
    (
        er_sclera, er_iris, er_lid, er_lash, er_ctr, er_lash_cy,
    ) = ex.split_eye_components(head_open, head_blank, boxes["eye_right"], interior)

    eye_l_closed = ex.keep_main_strokes(
        ex.extract_diff_feature(head_closed, head_blank, boxes["eye_left"], interior, 16, 40),
        min_area=12,
        max_dist_from_main=46.0,
    )
    eye_r_closed = ex.keep_main_strokes(
        ex.extract_diff_feature(head_closed, head_blank, boxes["eye_right"], interior, 16, 40),
        min_area=12,
        max_dist_from_main=46.0,
    )

    mouth_closed = ex.extract_diff_feature(head_open, head_blank, boxes["mouth"], interior, 12, 34)
    mouth_open = ex.extract_diff_feature(head_mouth, head_blank, boxes["mouth"], interior, 14, 36)
    mouth_c = _centroid(mouth_closed) or (W * 0.5, H * 0.64)
    mouth_pout, mouth_surp = ex.make_anime_pout_and_surprised_mouths(W, H, mouth_c[0], mouth_c[1])

    parts_arr: dict[str, Any] = {
        "whale_tail": sheets["03_whale_tail"],
        "back_hair": sheets["02_back_hair"],
        "body": sheets["01_body_clean"],
        "ear_left": ear_l_arr,
        "ear_right": ear_r_arr,
        "maid_headdress": headdress_arr,
        "face_base": head_blank,
        "eye_left_sclera": el_sclera,
        "eye_left_iris": el_iris,
        "eye_left_lid": el_lid,
        "eye_left_lash": el_lash,
        "eye_left_closed": eye_l_closed,
        "eye_right_sclera": er_sclera,
        "eye_right_iris": er_iris,
        "eye_right_lid": er_lid,
        "eye_right_lash": er_lash,
        "eye_right_closed": eye_r_closed,
        "brow_left": brow_l,
        "brow_right": brow_r,
        "mouth_closed": mouth_closed,
        "mouth_open": mouth_open,
        "mouth_pout": mouth_pout,
        "mouth_surprised": mouth_surp,
        "front_hair": front_hair_arr,
        "ahoge": ahoge_arr,
    }

    px_boxes: dict[str, tuple[int, int, int, int]] = {}
    parts: list[RigPart] = []
    for spec in config.layers:
        arr = parts_arr[spec.part_id]
        pixel_box, norm_bbox = ex.tight_crop_bbox(arr, pad=config.pad)
        crop = ex.bleed_rgb_into_transparent(
            arr[pixel_box[1]:pixel_box[3], pixel_box[0]:pixel_box[2]], iters=3
        )
        Image.fromarray(crop, "RGBA").save(parts_dir / spec.file)
        px_boxes[spec.part_id] = pixel_box
        parts.append(
            RigPart(
                part_id=spec.part_id,
                name=spec.label,
                part_kind=spec.part_kind,
                image_path=f"{config.parts_subdir}/{spec.file}",
                pivot=None,
                bbox=norm_bbox,
                explode_z=spec.explode_z,
                linked_ids=spec.linked_ids,
                hide_in_list=spec.hide_in_list,
                grid=spec.grid,
                meta=spec.meta,
            )
        )

    anchor_data = compute_anchors(parts_arr, px_boxes, (W, H), ahoge_root_x, pinch_y)
    return CharacterRig(
        character_id=config.character_id,
        model_format="rig2d",
        parts=parts,
        canvas_size=(W, H),
        anchors=anchor_data["anchors"],
        blush_uv=anchor_data["blush_uv"],
        meta={"source": "reference_pipeline"},
    )


# ---------- QA 产物 ----------


def render_contact_sheet(
    parts_dir: str | Path,
    layers: Sequence[LayerSpec],
    cell: int = 240,
    cols: int = 5,
) -> Any:
    """把部件 PNG 拼成深色棋盘接触表，便于离线核对拆分是否干净。"""

    Image, _ = ex._require_pil()
    from PIL import ImageDraw

    parts_dir = Path(parts_dir)
    rows = math.ceil(len(layers) / cols) if layers else 1
    sheet = Image.new("RGB", (cell * cols, cell * rows), (18, 24, 38))
    draw = ImageDraw.Draw(sheet)
    for idx, spec in enumerate(layers):
        im = Image.open(parts_dir / spec.file).convert("RGBA")
        im.thumbnail((cell - 24, cell - 40), Image.Resampling.LANCZOS)
        gx = (idx % cols) * cell
        gy = (idx // cols) * cell
        draw.rectangle(
            [gx + 4, gy + 4, gx + cell - 5, gy + cell - 5],
            fill=(28, 38, 58),
            outline=(65, 95, 145),
        )
        px = gx + (cell - im.width) // 2
        py = gy + 26 + (cell - 32 - im.height) // 2
        sheet.paste(im, (px, py), im)
        draw.text((gx + 10, gy + 8), f"{idx + 1}. {spec.part_id}", fill=(180, 225, 255))
    return sheet


def reassemble_state(
    rig: CharacterRig,
    parts_dir: str | Path,
    visible_ids: Sequence[str],
    bg: tuple[int, int, int, int] = (14, 22, 38, 255),
) -> Any:
    """按给定可见部件 id 把部件贴回原画布，重组单一表情/姿态用于 QA 核对。"""

    Image, _ = ex._require_pil()
    parts_dir = Path(parts_dir)
    W, H = rig.canvas_size or (1, 1)
    canvas = Image.new("RGBA", (W, H), bg)
    by_id = {part.part_id: part for part in rig.parts}
    for pid in visible_ids:
        part = by_id.get(pid)
        if part is None:
            continue
        im = Image.open(parts_dir / part.image_path).convert("RGBA")
        if part.bbox:
            x0, y0, _, _ = part.bbox
            tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            tmp.paste(im, (int(x0 * W), int(y0 * H)))
            canvas = Image.alpha_composite(canvas, tmp)
        else:
            canvas = Image.alpha_composite(canvas, im)
    return canvas
