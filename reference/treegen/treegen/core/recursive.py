# -*- coding: utf-8 -*-
"""递归分叉骨架：可控的层级结构 + 分段决策弯曲。

与空间殖民互补的另一条路线。空间殖民让枝条"抢"空间，形态自然但难精确控制；
递归分叉按规则长，参数和结果之间的因果是直接的，但容易长得太规整。

这里把它做成与空间殖民**完全相同的数据结构**（节点坐标 + 父节点索引），
这样管道模型、拉普拉斯平滑、枝干网格、叶片挂载全部可以复用，
两种路线才能在同一棵树里混用。

关键机制：
  * 方位角 + 俯仰角控制三维分叉，方位角按黄金角展开，避免共面
  * 分段决策弯曲：每过一段长度重抽"直/弯"和弯曲程度，枝条有节奏感
  * 末端小枝保持短直，留给叶片挂载
  * 向光性与密度梯度作为确定性环境场叠加
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from . import field
from .skeleton import TAU, UP, normalize, perp_with_angle

GOLDEN_ANGLE = 2.399963229728653          # 137.5°，植物叶序常用的展开角


@dataclass
class RecursiveParams:
    """递归骨架参数。默认值对应一棵典型阔叶乔木。"""
    # —— 总体 ——
    trunk_height: float = 2.6            # 主干裸长（m），此高度以下不抽侧枝
    trunk_nodes: int = 15                # 主干采样节点数
    trunk_lean: float = 0.10             # 主干倾斜量
    trunk_wander: float = 0.16           # 主干蜿蜒幅度

    # —— 分叉 ——
    max_depth: int = 2                   # 递归深度（0=主干）。默认 2：只出主干和主枝，
                                         # 细枝交给空间殖民去竞争。纯递归模式应调大到 4~5。
    n_children: tuple = (2, 3)           # 每个分叉点的子枝数范围
    child_prob: float = 0.82             # 分叉点抽枝概率（随深度衰减）
    branch_angle: float = 46.0           # 子枝相对母枝的张开角（度）
    angle_jitter: float = 0.18           # 张开角相对抖动
    up_bias: float = 0.16                # 向上偏置（负趋光/背地性）
    length_decay: float = 0.72           # 子枝长度相对母枝的比例
    length_jitter: float = 0.22          # 长度相对抖动
    min_length: float = 0.55             # 短于此不再分叉

    # —— 分段决策弯曲 ——
    seg: float = 0.26                    # 骨架节点间距。故意比殖民步长（0.17）大，
                                         # 给后续的殖民生长留出空间，避免节点过密互相嵌套
    decision_len: float = 0.55           # 每隔多长重抽一次直/弯
    bend_prob: float = 0.62              # 抽中弯曲的概率
    bend_range: tuple = (0.10, 0.40)     # 弯曲程度重抽区间
    terminal_straight: bool = True       # 末端小枝保持短直

    # —— 环境场（确定性，不吃随机）——
    light: tuple = None                  # 指向光源的方向 (x,y,z)
    phototropism: float = 0.0            # 向光强度 0~1
    light_reach: float = 0.0             # 向光作用半径，0 表示全场均匀
    gradient_axis: int = 2               # 密度梯度轴（2=竖直向上）
    gradient_strength: float = 0.0       # 密度梯度强度 0~1
    gradient_reverse: bool = False
    gradient_curve: float = 1.0

    # —— 树冠 ——
    crown_c: tuple = (0.15, -0.10, 5.55)
    crown_r: tuple = (3.95, 3.95, 2.95)
    confine_to_crown: bool = True        # 是否把骨架限制在树冠椭球内。
                                         # 混合模式下必须开（伸出去的枝没有吸引点可抢）；
                                         # 纯递归模式要关（骨架自己就得长满）。


def _bezier_span(pos, direction, span, bend, rng, step=0.17):
    """一段二次贝塞尔轨迹。返回 (采样点, 末端方向)。"""
    side = perp_with_angle(direction, rng.uniform(0.0, TAU))
    end = pos + direction * span
    if bend <= 0.0:
        return [pos, end], direction
    control = pos + direction * (span * 0.5) + side * (span * bend)
    pts = []
    n = max(2, int(round(span / step)))
    for k in range(n + 1):
        t = k / n
        pts.append((1 - t) ** 2 * pos + 2 * (1 - t) * t * control + t ** 2 * end)
    end_dir = normalize(end - control)
    return pts, end_dir


def _reach(pos, direction, rp, frac=0.85):
    """从 pos 沿 direction 出发，到树冠椭球面的距离乘 frac。

    枝条不能伸出树冠外——伸出去的枝没有吸引点可抢，会光秃秃地戳在外面。
    """
    cc = np.asarray(rp.crown_c, float)
    cr = np.asarray(rp.crown_r, float)
    o = pos - cc
    d = normalize(direction)
    a = float(np.sum((d / cr) ** 2))
    b = 2.0 * float(np.sum(o * d / (cr ** 2)))
    c = float(np.sum((o / cr) ** 2)) - 1.0
    disc = b * b - 4 * a * c
    if a < 1e-9 or disc <= 0:
        return float(cr.min()) * frac
    return max(0.25, (-b + math.sqrt(disc)) / (2 * a) * frac)


def _grow_branch(pos, direction, length, depth, rng, rp, bounds, out_pos, out_par, parent):
    """沿一条枝生长并递归分叉。直接往 out_pos / out_par 里追加节点。

    parent 是这条枝起点的节点索引。必须显式传，不能用"当前最后一个节点"——
    同一分叉点的多根子枝起点相同，靠长度推算父节点会把它们串成一条链。
    返回这条枝末端的节点索引。
    """
    cur, d = pos.copy(), normalize(direction)
    remaining = length
    span_len = max(rp.decision_len, 1e-3)
    cur_idx = parent

    # —— 分段决策：每过一段重抽直/弯与弯曲程度 ——
    is_terminal = rp.terminal_straight and depth >= rp.max_depth
    while remaining > 1e-3:
        span = min(span_len, remaining)
        bend = 0.0
        if not is_terminal and rng.random() < rp.bend_prob:
            bend = rng.uniform(*rp.bend_range)
        pts, d_next = _bezier_span(cur, d, span, bend, rng, step=rp.seg)
        # 逐段约束：分段弯曲会让枝条偏离初始方向，可能甩出树冠外。
        # 一旦接近树冠边界就停止生长——伸出去的枝没有吸引点可抢，会变成光秃秃的棍子。
        # 纯递归模式下没有殖民算法兜底，骨架本身就要长满，所以不约束。
        if rp.confine_to_crown and _reach(cur, d, rp, 1.0) < span * 1.5:
            break
        for p in pts[1:]:
            out_par.append(cur_idx)
            out_pos.append(p.copy())
            cur_idx = len(out_pos) - 1
        cur, d = pts[-1], d_next
        remaining -= span

    if depth >= rp.max_depth or length < rp.min_length:
        return cur_idx

    # —— 分叉 ——
    # 密度梯度：沿轴调整抽枝概率
    prob = rp.child_prob ** (0.55 + 0.45 * depth)
    if rp.gradient_strength > 0.0:
        t = field.gradient_t(cur, rp.gradient_axis, bounds[0], bounds[1])
        prob *= field.density_factor(t, rp.gradient_strength,
                                     rp.gradient_reverse, rp.gradient_curve)
    if depth > 1:
        # depth=1（主干顶端的主分叉）无条件分叉：主枝是树的基本结构，
        # 全靠概率的话运气差就会长成一根光秃主干。梯度只影响更深的层级。
        if rng.random() > prob:
            return cur_idx

    lo, hi = rp.n_children
    n_child = lo + int(rng.integers(0, hi - lo + 1))
    base_az = rng.uniform(0.0, TAU)
    child_len_base = length * rp.length_decay

    for i in range(n_child):
        az = base_az + i * GOLDEN_ANGLE + rng.normal(0.0, 0.28)
        ang = math.radians(rp.branch_angle * (1.0 + rng.uniform(-rp.angle_jitter, rp.angle_jitter)))
        lateral = perp_with_angle(d, az)
        cd = normalize(math.cos(ang) * d + math.sin(ang) * lateral + rp.up_bias * UP)

        # 向光偏置：确定性环境场
        bias = field.phototropic_bias(cur, rp.light, rp.phototropism, rp.light_reach)
        if bias.any():
            cd = normalize(cd + bias)

        cl = child_len_base * (1.0 + rng.uniform(-rp.length_jitter, rp.length_jitter))
        # 子枝同样不能伸出树冠外，否则没有吸引点可抢，会变成光秃秃的棍子
        if rp.confine_to_crown:
            cl = min(cl, _reach(cur, cd, rp))
        _grow_branch(cur, cd, cl, depth + 1, rng, rp, bounds, out_pos, out_par, cur_idx)
    return cur_idx


def grow_recursive(rng, rp, progress=1.0, callback=None):
    """生成递归骨架。

    返回 (P, par)。progress 只控制"长到多长"，骨架结构不变——
    这样逐帧渲染生长动画时枝条不会闪烁跳变。

    callback(轮数, 节点数) 可选，用于进度上报。
    """
    ax = int(rp.gradient_axis)
    bounds = (rp.crown_c[ax] - rp.crown_r[ax], rp.crown_c[ax] + rp.crown_r[ax])
    out_pos, out_par = [], []

    # —— 主干：倾斜 + 蜿蜒 ——
    zs = np.linspace(-0.30, rp.trunk_height, rp.trunk_nodes)
    ph1, ph2 = rng.uniform(0, TAU), rng.uniform(0, TAU)
    for i, z in enumerate(zs):
        out_pos.append(np.array([
            rp.trunk_lean * z + rp.trunk_wander * math.sin(z * 0.9 + ph1),
            -0.06 * z + rp.trunk_wander * 0.8 * math.sin(z * 0.75 + ph2),
            z,
        ]))
        out_par.append(i - 1)

    trunk_tip = out_pos[-1].copy()
    trunk_dir = normalize(out_pos[-1] - out_pos[-2])

    # —— 主干顶端的主分叉 ——
    # 保留一根延续主轴的枝（让树有"贯穿的主干"），其余按黄金角展开
    n_main = rp.n_children[1] + 1
    base_az = rng.uniform(0.0, TAU)

    for i in range(n_main):
        if i == 0:
            # 主轴延续：略微偏一点，不完全笔直
            cd = normalize(trunk_dir + rng.normal(0.0, 0.10, 3))
            cl = _reach(trunk_tip, cd, rp, rng.uniform(0.62, 0.80))
        else:
            az = base_az + i * GOLDEN_ANGLE + rng.normal(0.0, 0.25)
            ang = math.radians(rp.branch_angle * (1.0 + rng.uniform(-rp.angle_jitter, rp.angle_jitter)))
            lateral = perp_with_angle(trunk_dir, az)
            cd = normalize(math.cos(ang) * trunk_dir + math.sin(ang) * lateral + rp.up_bias * UP)
            cl = _reach(trunk_tip, cd, rp, rng.uniform(0.55, 0.78))
        if not rp.confine_to_crown:
            # 约束关闭时 _reach 仍按树冠算，这里直接给它一个确定的长度上限，
            # 否则主轴会一路长到天上去
            cl = min(cl, rp.crown_r[2] * 1.05)
        bias = field.phototropic_bias(trunk_tip, rp.light, rp.phototropism, rp.light_reach)
        if bias.any():
            cd = normalize(cd + bias)
        _grow_branch(trunk_tip, cd, cl, 1, rng, rp, bounds, out_pos, out_par,
                      len(out_pos) - 1)

    P = np.array(out_pos)
    par = np.array(out_par)

    # —— progress：按到根的路径长度裁剪，骨架结构不变 ——
    if progress < 1.0:
        P, par = _truncate(P, par, progress)

    if callback is not None:
        callback(1, len(P))
    return P, par


def truncate_skeleton(P, par, progress):
    """公开入口：按到根的路径长度裁剪骨架。供其他生长模式复用。"""
    return _truncate(P, par, progress)


def _truncate(P, par, progress):
    """按"到根的路径长度"裁剪骨架，模拟生长过程。

    每根枝按自己的路径长度等比伸长，所以先干后枝，层级越深越晚长出来。
    """
    n = len(P)
    if n == 0:
        return P, par
    # 到根的路径长度
    depth_len = np.zeros(n)
    for i in range(1, n):
        depth_len[i] = depth_len[par[i]] + np.linalg.norm(P[i] - P[par[i]])
    # 每根枝的"出生时间" = 它起点处的路径长度 / 全树最大路径长度
    tmax = max(depth_len.max(), 1e-6)
    # 归一化后按进度裁剪：保留出生时间 <= progress 的节点
    keep = depth_len / tmax <= progress
    keep[0] = True
    # 重新编号
    remap = -np.ones(n, np.int64)
    remap[keep] = np.arange(keep.sum())
    newP = P[keep]
    newpar = np.array([remap[par[i]] if par[i] >= 0 else -1
                       for i in np.nonzero(keep)[0]], np.int64)
    return newP, newpar
