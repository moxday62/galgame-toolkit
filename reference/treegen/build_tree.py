# -*- coding: utf-8 -*-
"""
Procedural broadleaf tree for Blender 5.x
==========================================
Pipeline
  1. skeleton  : space-colonization growth inside an irregular crown envelope
  2. thickness : pipe model (da Vinci rule) r_parent^n = sum(r_child^n)
  3. bark mesh : per-chain tubes, parallel-transport frames, Catmull-Rom resampling,
                 trunk root-flare + surface roots, seamless 3D "bark" texture coords
  4. twigs     : short shoots on the outer wood
  5. foliage   : real leaf blades (serrated outline, midrib fold, curl, edge wave,
                 petiole) - merged mesh, no spheres / no alpha cards
  6. scene     : ground, fallen leaves, grass blades, sun + sky, 3 cameras

Usage
  blender -b --factory-startup --python build_tree.py -- [key=value ...]
    seed=21            random seed
    blend=tree.blend   output .blend
    render=full,leaf,trunk   which views to render ("" = none)
    samples=160        cycles samples
    scale=1.0          resolution scale
    grass=1            build grass blades (0/1)
"""

import bpy, sys, os, math, time
import numpy as np
from mathutils import Vector, kdtree

T0 = time.time()
ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(k, d):
    for a in ARGV:
        if a.startswith(k + "="):
            return a.split("=", 1)[1]
    return d


HERE = os.path.dirname(os.path.abspath(__file__))
SEED = int(arg("seed", "21"))
OUT_BLEND = os.path.join(HERE, arg("blend", "tree.blend"))
RENDER = [s for s in arg("render", "").split(",") if s]
SAMPLES = int(arg("samples", "160"))
RES_SCALE = float(arg("scale", "1.0"))
WITH_GRASS = arg("grass", "1") == "1"

rng = np.random.default_rng(SEED)
TAU = 2.0 * math.pi
UP = np.array([0.0, 0.0, 1.0])
DOWN = -UP

# ----------------------------------------------------------------- parameters
CROWN_C = np.array([0.15, -0.10, 5.55])     # crown centre
CROWN_R = np.array([3.95, 3.95, 2.95])      # crown radii
N_ATTRACT = 3600                            # attraction points
N_CLUSTER = 14                              # sub-crowns (lobes)
SEG = 0.17                                  # growth step
INFLUENCE = 1.45                            # attraction radius
KILL = 0.30                                 # kill radius
PIPE_EXP = 2.3                              # pipe model exponent
TIP_R = 0.0105                              # radius of a terminal twig
MIN_BRANCH_Z = 2.05                         # nothing grows below this
SHOOT_LEN = 1.00                            # outer wood that carries shoots
SHOOT_MAX_R = 0.020
LEAF_LEN = (0.130, 0.215)                   # leaf length range (m)
LEAF_TARGET = 32000                         # approximate number of leaves


def log(*a):
    print("[tree %6.1fs]" % (time.time() - T0), *a)
    sys.stdout.flush()


def normalize(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-9)


def perp_with_angle(t, ang):
    t = normalize(t)
    a = np.array([0.0, 0.0, 1.0]) if abs(t[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    p = normalize(np.cross(t, a))
    q = np.cross(t, p)
    return p * math.cos(ang) + q * math.sin(ang)


# ================================================================= 1. skeleton
def _crown_point(d, f):
    az = math.atan2(d[1], d[0])
    el = math.asin(np.clip(d[2], -1, 1))
    mod = (1.0 + 0.13 * math.sin(3 * az + 0.7) * math.cos(2 * el)
           + 0.07 * math.sin(5 * az + 2.1) * math.cos(3 * el + 0.4))
    p = CROWN_C + d * CROWN_R * mod * f
    if d[2] < 0:                                   # flatten the underside
        p[2] = CROWN_C[2] + (p[2] - CROWN_C[2]) * 0.72
    return p


def make_attraction_points(n):
    """Attraction points live in a handful of sub-crowns (lobes) so that the
    silhouette gets gaps and the major limbs stay visible, plus a sparse
    background fill."""
    centers, radii = [], []
    guard = 0
    while len(centers) < N_CLUSTER and guard < 4000:
        guard += 1
        d = normalize(rng.normal(size=3))
        if d[2] < -0.42:
            continue
        f = rng.uniform(0.50, 0.92)
        c = _crown_point(d, f)
        if any(np.linalg.norm(c - o) < 1.75 for o in centers):
            continue
        centers.append(c)
        radii.append(rng.uniform(0.95, 1.45) * (0.72 + 0.42 * f))
    centers = np.array(centers)
    radii = np.array(radii)
    n_cl = int(n * 0.86)
    vol = radii ** 3
    share = (vol / vol.sum() * n_cl).astype(int)
    pts = []
    for c, rc, k in zip(centers, radii, share):
        d = normalize(rng.normal(size=(k, 3)))
        f = rng.random(k) ** 0.45
        pts.append(c + d * f[:, None] * np.array([rc, rc, rc * 0.78]))
    n_bg = n - sum(share)
    bg = []
    while len(bg) < n_bg:
        d = normalize(rng.normal(size=3))
        bg.append(_crown_point(d, rng.random() ** 0.4))
    pts.append(np.array(bg))
    return np.concatenate(pts)


def grow_skeleton():
    pos, par = [], []
    zs = np.linspace(-0.30, 2.45, 17)                  # seed trunk: gentle lean + S-curve
    for i, z in enumerate(zs):
        pos.append(np.array([0.10 * z + 0.22 * math.sin(z * 0.9 + 0.5),
                             -0.06 * z + 0.16 * math.sin(z * 0.75 + 2.0), z]))
        par.append(i - 1)

    ap = make_attraction_points(N_ATTRACT)
    alive = np.ones(len(ap), bool)
    for it in range(500):
        kd = kdtree.KDTree(len(pos))
        for i, p in enumerate(pos):
            kd.insert((p[0], p[1], p[2]), i)
        kd.balance()

        pull = {}
        for j in np.nonzero(alive)[0]:
            co, idx, dist = kd.find(ap[j])
            if dist < INFLUENCE and pos[idx][2] >= MIN_BRANCH_Z - 0.6:
                pull[idx] = pull.get(idx, 0) + (ap[j] - pos[idx]) / max(dist, 1e-6)
        if not pull:
            break

        added = 0
        for idx, d in pull.items():
            d = normalize(d + np.array([0, 0, 0.10]) + rng.normal(0, 0.08, 3))
            npnt = pos[idx] + d * SEG
            if npnt[2] < MIN_BRANCH_Z:
                continue
            co, j, dist = kd.find(npnt)
            if dist < SEG * 0.45:
                continue
            pos.append(npnt)
            par.append(idx)
            added += 1

        for j in np.nonzero(alive)[0]:
            co, idx, dist = kd.find(ap[j])
            if dist < KILL:
                alive[j] = False
        if added == 0:
            break
    log("skeleton: %d nodes, %d attraction points left" % (len(pos), int(alive.sum())))
    return np.array(pos), np.array(par)


def smooth_and_measure(P, par):
    n = len(P)
    children = [[] for _ in range(n)]
    for i in range(1, n):
        children[par[i]].append(i)

    for _ in range(3):                                  # laplacian smoothing
        Q = P.copy()
        for i in range(1, n):
            nb = [par[i]] + children[i]
            Q[i] = P[i] + 0.5 * (P[nb].mean(axis=0) - P[i])
        P = Q

    seglen = np.linalg.norm(P[1:] - P[par[1:]], axis=1)
    r = np.zeros(n)
    dtip = np.zeros(n)
    for i in range(n - 1, -1, -1):
        ch = children[i]
        if not ch:
            r[i] = TIP_R
            dtip[i] = 0.0
        else:
            r[i] = (sum(r[c] ** PIPE_EXP for c in ch)) ** (1.0 / PIPE_EXP)
            dtip[i] = min(dtip[c] + np.linalg.norm(P[c] - P[i]) for c in ch)
    tips = [i for i in range(n) if not children[i]]
    # the pipe model alone gives a thin pole: give the main axis a little extra girth
    cur = 0
    while children[cur]:
        cur = max(children[cur], key=lambda c: r[c])
        r[cur] *= 1.0 + 0.45 * math.exp(-max(P[cur][2], 0.0) / 2.2)
    r[0] *= 1.45
    log("tips=%d  trunk base radius=%.3f m  height=%.2f m" % (len(tips), r[0], P[:, 2].max()))
    return P, children, r, dtip, seglen


# ================================================================= mesh utils
def build_mesh(name, V, quads=None, tris=None, uv=None, attrs=None):
    V = np.asarray(V, np.float32)
    nq = 0 if quads is None else len(quads)
    nt = 0 if tris is None else len(tris)
    loops = []
    if nq:
        loops.append(np.asarray(quads, np.int32).ravel())
    if nt:
        loops.append(np.asarray(tris, np.int32).ravel())
    loops = np.concatenate(loops)
    starts = np.concatenate([np.arange(nq, dtype=np.int32) * 4,
                             nq * 4 + np.arange(nt, dtype=np.int32) * 3])
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V))
    me.vertices.foreach_set("co", V.ravel())
    me.loops.add(len(loops))
    me.loops.foreach_set("vertex_index", loops)
    me.polygons.add(nq + nt)
    me.polygons.foreach_set("loop_start", starts)
    try:
        me.polygons.foreach_set("loop_total",
                                np.concatenate([np.full(nq, 4, np.int32), np.full(nt, 3, np.int32)]))
    except Exception:
        pass
    me.update(calc_edges=True)
    if uv is not None:
        uvl = me.uv_layers.new(name="UVMap")
        uvl.data.foreach_set("uv", np.asarray(uv, np.float32).ravel())
    for k, (typ, arr) in (attrs or {}).items():
        a = me.attributes.new(name=k, type=typ, domain='POINT')
        a.data.foreach_set("vector" if typ == 'FLOAT_VECTOR' else "value",
                           np.asarray(arr, np.float32).ravel())
    try:
        me.shade_smooth()
    except Exception:
        me.polygons.foreach_set("use_smooth", np.ones(nq + nt, bool))
    me.validate(verbose=False)
    return me


class MeshBuf:
    def __init__(self):
        self.V, self.Q, self.T, self.QUV, self.TUV, self.BK = [], [], [], [], [], []
        self.nv = 0

    def add(self, V, quads, tris, quv, tuv, bark):
        self.V.append(V)
        self.Q.append(quads + self.nv)
        self.QUV.append(quv.reshape(-1, 2))
        self.BK.append(bark)
        if tris is not None:
            self.T.append(tris + self.nv)
            self.TUV.append(tuv.reshape(-1, 2))
        self.nv += len(V)

    def build(self, name):
        V = np.concatenate(self.V)
        Q = np.concatenate(self.Q)
        T = np.concatenate(self.T) if self.T else None
        uv = np.concatenate(self.QUV + (self.TUV if self.TUV else []))
        return build_mesh(name, V, Q, T, uv, {"bark": ('FLOAT_VECTOR', np.concatenate(self.BK))})


def add_tube(buf, pts, radii, nseg, mod=None, cap=True):
    pts = np.asarray(pts, float)
    radii = np.asarray(radii, float)
    m = len(pts)
    T = np.empty_like(pts)
    T[1:-1] = pts[2:] - pts[:-2]
    T[0] = pts[1] - pts[0]
    T[-1] = pts[-1] - pts[-2]
    T = normalize(T)
    N = np.empty_like(pts)
    N[0] = perp_with_angle(T[0], 0.0)
    for i in range(1, m):
        v = N[i - 1] - np.dot(N[i - 1], T[i]) * T[i]
        N[i] = v / max(np.linalg.norm(v), 1e-9)
    Bv = np.cross(T, N)
    th = np.arange(nseg) * TAU / nseg
    ct, st = np.cos(th), np.sin(th)
    dirs = ct[None, :, None] * N[:, None, :] + st[None, :, None] * Bv[:, None, :]
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    r = np.repeat(radii[:, None], nseg, axis=1)
    V = pts[:, None, :] + dirs * r[:, :, None]
    if mod is not None:
        r = mod(V, pts, r, s)
        V = pts[:, None, :] + dirs * r[:, :, None]
    bark = np.stack([r * ct[None, :], r * st[None, :], np.repeat(s[:, None], nseg, axis=1)], axis=-1)

    u = np.arange(nseg + 1) / nseg
    uv = np.stack([np.repeat(u[None, :], m, 0), np.repeat((s / 0.5)[:, None], nseg + 1, 1)], -1)
    i = np.arange(m - 1)[:, None]
    k = np.arange(nseg)[None, :]
    k1 = (k + 1) % nseg
    quads = np.stack([i * nseg + k, i * nseg + k1, (i + 1) * nseg + k1, (i + 1) * nseg + k], -1).reshape(-1, 4)
    quv = np.stack([uv[i, k], uv[i, k + 1], uv[i + 1, k + 1], uv[i + 1, k]], -2).reshape(-1, 4, 2)
    tris = tuv = None
    if cap:
        apex = pts[-1] + T[-1] * radii[-1] * 1.3
        V = np.concatenate([V.reshape(-1, 3), apex[None]], 0)
        bark = np.concatenate([bark.reshape(-1, 3), [[0.0, 0.0, s[-1] + radii[-1]]]], 0)
        ai = m * nseg
        last = (m - 1) * nseg
        tris = np.stack([last + k, last + k1, np.full_like(k, ai)], -1).reshape(-1, 3)
        ap_uv = np.stack([np.full(nseg, 0.5), np.full(nseg, (s[-1] + radii[-1]) / 0.5)], -1)
        tuv = np.stack([uv[m - 1, k], uv[m - 1, k + 1], ap_uv[None]], -2).reshape(-1, 3, 2)
    buf.add(V.reshape(-1, 3), quads, tris, quv, tuv, bark.reshape(-1, 3))


def resample_chain(P, R, step_fn):
    """Catmull-Rom through the node polyline, sampled with an adaptive step."""
    P = np.asarray(P, float)
    R = np.asarray(R, float)
    m = len(P)
    if m == 2:
        dense = np.linspace(P[0], P[1], 9)
        dr = np.linspace(R[0], R[1], 9)
    else:
        dense, dr = [], []
        for i in range(m - 1):
            p0 = P[max(i - 1, 0)]
            p1, p2 = P[i], P[i + 1]
            p3 = P[min(i + 2, m - 1)]
            for t in np.linspace(0, 1, 7, endpoint=False):
                q = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                           + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)
                dense.append(q)
                dr.append(R[i] + (R[i + 1] - R[i]) * t)
        dense.append(P[-1])
        dr.append(R[-1])
        dense, dr = np.array(dense), np.array(dr)
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1))])
    keep = [0]
    acc = 0.0
    last = 0.0
    for i in range(1, len(dense)):
        acc += s[i] - s[i - 1]
        if acc >= step_fn(s[i], dr[i]) or i == len(dense) - 1:
            keep.append(i)
            acc = 0.0
    return dense[keep], dr[keep]


# ================================================================= 2. wood
def build_wood(P, par, children, r):
    n = len(P)
    wood = MeshBuf()

    # ---- chains: follow the thickest child, branch off the others
    chains = []

    def walk(start, first=None):
        chain = [start] if first is None else [first, start]
        cur = start
        while True:
            ch = children[cur]
            if not ch:
                break
            if len(ch) == 1:
                cur = ch[0]
            else:
                cur = max(ch, key=lambda c: r[c])
                for c in ch:
                    if c != cur:
                        walk(c, cur)
            chain.append(cur)
        chains.append(chain)

    walk(0)

    # ---- surface roots
    R0 = r[0]
    root_angles = []
    nroot = 7
    base_a = rng.uniform(0, TAU)
    for j in range(nroot):
        a0 = base_a + j * TAU / nroot + rng.normal(0, 0.22)
        root_angles.append((a0, rng.uniform(0.6, 1.0)))
        L = rng.uniform(1.3, 2.5)
        pts, rad = [], []
        ph = rng.uniform(0, TAU)
        wob = rng.uniform(0.15, 0.45)
        for k in range(9):
            t = k / 8.0
            a = a0 + wob * math.sin(t * 3.0 + ph) * t
            dist = 0.30 * R0 + L * t
            z = 0.30 * (1 - t) ** 1.6 - 0.16 * t
            pts.append([dist * math.cos(a), dist * math.sin(a), z])
            rad.append(R0 * 0.46 * (1 - t) ** 1.25 + 0.018)
        pts = np.array(pts)
        pts[:, 0] += P[0, 0]
        pts[:, 1] += P[0, 1]
        pp, rr = resample_chain(pts, np.array(rad), lambda s, q: 0.06)
        add_tube(wood, pp, rr, 14, cap=True)

    _lump_rng = np.random.default_rng(SEED + 5)
    _lumps = [(5, 1.1, 0.045), (9, 2.3, 0.028), (11, 4.1, 0.016)]

    def trunk_mod(V, pts, rr, s):
        z = np.maximum(pts[:, 2], 0.0)[:, None]
        az = np.arctan2(V[..., 1] - pts[:, 1:2], V[..., 0] - pts[:, 0:1])
        flare = 1.0 + 0.95 * np.exp(-z / 0.36)
        lobes = np.zeros_like(az)
        for a0, w in root_angles:
            d = np.angle(np.exp(1j * (az - a0)))
            lobes += w * np.exp(-(d / 0.33) ** 2)
        flare = flare * (1.0 + 0.60 * np.exp(-z / 0.60) * lobes)
        big = np.clip((rr - 0.02) / 0.05, 0.0, 1.0)
        ridge = np.ones_like(az)
        for fq, fs, amp in _lumps:                         # real geometric lumps in the silhouette
            ridge += amp * np.sin(fq * az + _lump_rng.uniform(0, TAU) + fs * s[:, None])
        return rr * flare * (1.0 + (ridge - 1.0) * big)

    for ci, chain in enumerate(chains):
        cp = P[chain]
        cr = r[chain]
        rmax = cr.max()
        if ci == 0:
            nseg = 48
            step = lambda s, q: 0.04 if s < 2.6 else 0.085
            pp, rr = resample_chain(cp, cr, step)
            add_tube(wood, pp, rr, nseg, mod=trunk_mod, cap=True)
        else:
            nseg = 40 if rmax > 0.10 else 24 if rmax > 0.05 else 14 if rmax > 0.02 else 9 if rmax > 0.008 else 6
            pp, rr = resample_chain(cp, cr, lambda s, q: float(np.clip(q * 0.9, 0.05, 0.17)))
            add_tube(wood, pp, rr, nseg, cap=True)

    me = wood.build("Tree_Wood")
    log("wood: %d verts, %d chains" % (len(me.vertices), len(chains)))
    return me


# ================================================================= 3. twigs + leaves
def build_twigs_and_leaves(P, par, r, dtip):
    n = len(P)
    twigs = MeshBuf()
    LO, LA, LD = [], [], []
    shoot = [i for i in range(1, n) if dtip[i] < SHOOT_LEN and r[i] < SHOOT_MAX_R]
    log("shoot nodes: %d" % len(shoot))
    p_extra = float(np.clip((LEAF_TARGET / (len(shoot) * 1.85) - 4.0) / 3.0, 0.05, 0.9))
    for i in shoot:
        T = normalize(P[i] - P[par[i]])
        ntw = 1 + int(rng.random() < 0.60) + int(rng.random() < 0.25)
        base_a = rng.uniform(0, TAU)
        for t in range(ntw):
            ang = base_a + t * 2.39996 + rng.normal(0, 0.3)
            rad = perp_with_angle(T, ang)
            d = normalize(0.45 * T + 0.90 * rad + 0.35 * UP + rng.normal(0, 0.15, 3))
            L = rng.uniform(0.18, 0.52)
            pts = [P[i].copy()]
            dd = d
            for k in range(3):
                dd = normalize(dd + 0.12 * DOWN + 0.18 * rad + rng.normal(0, 0.12, 3))
                pts.append(pts[-1] + dd * (L / 3.0))
            pts = np.array(pts)
            rr = np.linspace(max(0.0034, r[i] * 0.55), 0.0017, 4)
            add_tube(twigs, pts, rr, 5, cap=True)
            for k in range(1, 4):
                for _ in range(1 + int(rng.random() < p_extra)):
                    radk = perp_with_angle(dd, rng.uniform(0, TAU))
                    LO.append(pts[k])
                    LA.append(normalize(0.85 * radk + 0.65 * dd + 0.25 * UP))
                    LD.append(rng.uniform(0.25, 1.0))
            LO.append(pts[3])
            LA.append(normalize(dd + 0.2 * UP))
            LD.append(rng.uniform(0.1, 0.5))
        if rng.random() < 0.4:
            radk = perp_with_angle(T, rng.uniform(0, TAU))
            LO.append(P[i])
            LA.append(normalize(0.8 * radk + 0.6 * T + 0.2 * UP))
            LD.append(rng.uniform(0.3, 0.9))
    tw_me = twigs.build("Tree_Twigs")
    log("twigs: %d verts, leaves: %d" % (len(tw_me.vertices), len(LO)))
    return tw_me, np.array(LO), np.array(LA), np.array(LD)


# ---- leaf blade template -----------------------------------------------------
TB = np.array([0.05, 0.20, 0.36, 0.52, 0.68, 0.84, 0.95])
ROWS_T = np.concatenate([[0.0, 0.11], 0.12 + 0.88 * TB, [1.0]])
_w = 2.6 * TB ** 0.6 * (1 - TB) ** 1.1 / 0.863
ROWS_HW = np.concatenate([[0.012, 0.010], 0.27 * _w, [0.0015]])
TOOTH = np.array([0, 0, 1, -1, 1, -1, 1, -1, 1, 0], float)      # serration, per row
COLS_W = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])
NR, NC = len(ROWS_T), len(COLS_W)
_edge = (np.abs(COLS_W) == 1.0)[None, :]
_tb = np.clip((ROWS_T - 0.12) / 0.88, 0.0, 1.0)
LX = ROWS_T[:, None] + _edge * (TOOTH[:, None] > 0) * 0.035
LY = COLS_W[None, :] * ROWS_HW[:, None] * (1.0 + _edge * TOOTH[:, None] * 0.11)
LZF = np.abs(COLS_W)[None, :] * ROWS_HW[:, None]
LZC = -(_tb ** 2) * 0.5
LZW = ROWS_HW[:, None] * np.abs(COLS_W)[None, :] * np.sin(_tb[:, None] * 3.0 * math.pi)
LZW2 = ROWS_HW[:, None] * np.abs(COLS_W)[None, :] * np.cos(_tb[:, None] * 3.0 * math.pi)
LEAF_UV = np.stack([np.repeat(((COLS_W + 1) / 2)[None, :], NR, 0), np.repeat(ROWS_T[:, None], NC, 1)], -1)
_qi, _qk = np.meshgrid(np.arange(NR - 1), np.arange(NC - 1), indexing='ij')
# winding chosen so the face normal is +N (upper side of the blade)
LEAF_QUADS = np.stack([_qi * NC + _qk, (_qi + 1) * NC + _qk, (_qi + 1) * NC + _qk + 1, _qi * NC + _qk + 1], -1).reshape(-1, 4)
LEAF_QUV = np.stack([LEAF_UV[_qi, _qk], LEAF_UV[_qi + 1, _qk], LEAF_UV[_qi + 1, _qk + 1], LEAF_UV[_qi, _qk + 1]], -2).reshape(-1, 2)


def build_leaves(name, O, A, Nn, sizes, rnd, dry):
    n = len(O)
    A = normalize(A)
    Nn = normalize(Nn - (Nn * A).sum(-1, keepdims=True) * A)
    Sd = np.cross(Nn, A)
    M = np.stack([A, Sd, Nn], axis=-1)
    fold = rng.uniform(0.06, 0.36, n)
    curl = rng.uniform(0.05, 0.55, n)
    wamp = rng.uniform(0.0, 0.10, n)
    ph = rng.uniform(0, TAU, n)
    local = np.empty((n, NR, NC, 3))
    local[..., 0] = LX[None] * sizes[:, None, None]
    local[..., 1] = LY[None] * sizes[:, None, None]
    local[..., 2] = (fold[:, None, None] * LZF[None] + curl[:, None, None] * LZC[None, :, None]
                     + wamp[:, None, None] * (LZW[None] * np.sin(ph)[:, None, None]
                                              + LZW2[None] * np.cos(ph)[:, None, None])) * sizes[:, None, None]
    W = O[:, None, None, :] + np.einsum('nrcj,nij->nrci', local, M)
    quads = (LEAF_QUADS[None] + (np.arange(n) * NR * NC)[:, None, None]).reshape(-1, 4)
    uv = np.tile(LEAF_QUV, (n, 1))
    attrs = {"leaf_rand": ('FLOAT', np.repeat(rnd, NR * NC)),
             "leaf_dry": ('FLOAT', np.repeat(dry, NR * NC))}
    return build_mesh(name, W.reshape(-1, 3), quads, None, uv, attrs)


def leaf_frames(A, droop):
    A = normalize(A)
    up = UP[None, :] + rng.normal(0, 0.28, A.shape)
    Nn = normalize(up - (up * A).sum(-1, keepdims=True) * A)
    c, s = np.cos(droop)[:, None], np.sin(droop)[:, None]
    A2 = normalize(A * c - Nn * s)             # tip hangs down
    N2 = Nn * c + A * s
    roll = rng.uniform(-0.45, 0.45, len(A))[:, None]
    N3 = normalize(N2 * np.cos(roll) + np.cross(A2, N2) * np.sin(roll))
    return A2, N3


# ================================================================= materials
def _link(nt, a, b):
    nt.links.new(a, b)


def _math(nt, op, a, b=None, c=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            _link(nt, v, n.inputs[i])
    return n.outputs[0]


def _mix(nt, fac, a, b, blend='MIX'):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = 'RGBA'
    n.blend_type = blend
    n.clamp_factor = True
    for idx, v in ((0, fac), (6, a), (7, b)):
        if isinstance(v, (int, float)):
            n.inputs[idx].default_value = v
        elif isinstance(v, tuple):
            n.inputs[idx].default_value = (v[0], v[1], v[2], 1.0)
        else:
            _link(nt, v, n.inputs[idx])
    return n.outputs[2]


def _ramp(nt, fac, stops):
    n = nt.nodes.new("ShaderNodeValToRGB")
    cr = n.color_ramp
    cr.elements[0].position = stops[0][0]
    cr.elements[0].color = (*stops[0][1], 1.0)
    cr.elements[1].position = stops[-1][0]
    cr.elements[1].color = (*stops[-1][1], 1.0)
    for p, c in stops[1:-1]:
        e = cr.elements.new(p)
        e.color = (*c, 1.0)
    _link(nt, fac, n.inputs[0])
    return n.outputs["Color"]


def _smooth(nt, v, lo, hi):
    n = nt.nodes.new("ShaderNodeMapRange")
    n.interpolation_type = 'SMOOTHSTEP'
    n.inputs["From Min"].default_value = lo
    n.inputs["From Max"].default_value = hi
    _link(nt, v, n.inputs["Value"])
    return n.outputs["Result"]


def _noise(nt, vec, scale, detail=8.0, rough=0.6, distortion=0.0):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    n.inputs["Distortion"].default_value = distortion
    if vec is not None:
        _link(nt, vec, n.inputs["Vector"])
    return n


def _vmath(nt, op, a, b=None, scale=None):
    n = nt.nodes.new("ShaderNodeVectorMath")
    n.operation = op
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, tuple):
            n.inputs[i].default_value = v
        else:
            _link(nt, v, n.inputs[i])
    if scale is not None:
        n.inputs["Scale"].default_value = scale
    return n.outputs[0]


def make_bark_material(name, base_stops, bump_strength=1.0, lichen=0.35):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "bark"
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 0.20)       # stretch along the branch
    _link(nt, attr.outputs["Vector"], mp.inputs["Vector"])

    # warp the coordinates so the furrows meander instead of running dead straight
    nd = _noise(nt, mp.outputs["Vector"], 4.5, 3.0, 0.5, 0.0)
    warp = _vmath(nt, 'SCALE', _vmath(nt, 'SUBTRACT', nd.outputs["Color"], (0.5, 0.5, 0.5)), scale=0.11)
    coord = _vmath(nt, 'ADD', mp.outputs["Vector"], warp)

    vor = nt.nodes.new("ShaderNodeTexVoronoi")               # big plates / furrows
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs["Scale"].default_value = 26.0
    _link(nt, coord, vor.inputs["Vector"])
    vor2 = nt.nodes.new("ShaderNodeTexVoronoi")              # fine cracks
    vor2.feature = 'DISTANCE_TO_EDGE'
    vor2.inputs["Scale"].default_value = 62.0
    _link(nt, coord, vor2.inputs["Vector"])
    crack = _math(nt, 'SUBTRACT', 1.0, _smooth(nt, vor.outputs["Distance"], 0.0, 0.13))
    crack2 = _math(nt, 'SUBTRACT', 1.0, _smooth(nt, vor2.outputs["Distance"], 0.0, 0.10))

    n1 = _noise(nt, coord, 14.0, 10.0, 0.66, 0.8)
    fine = _noise(nt, coord, 75.0, 6.0, 0.7, 0.0)
    base = _ramp(nt, n1.outputs[0], base_stops)
    cracks = _math(nt, 'MAXIMUM', crack, _math(nt, 'MULTIPLY', crack2, 0.45))
    col = _mix(nt, _math(nt, 'MULTIPLY', cracks, 0.9), base, (0.008, 0.006, 0.005))
    col = _mix(nt, _math(nt, 'MULTIPLY', fine.outputs[0], 0.32), col, (0.150, 0.118, 0.085))

    tc = nt.nodes.new("ShaderNodeTexCoord")
    lich = _noise(nt, tc.outputs["Object"], 1.7, 6.0, 0.55, 0.3)
    lmask = _smooth(nt, lich.outputs[0], 0.60, 0.72)
    col = _mix(nt, _math(nt, 'MULTIPLY', lmask, lichen), col, (0.26, 0.29, 0.20))

    height = _math(nt, 'ADD', _math(nt, 'MULTIPLY', vor.outputs["Distance"], 0.9),
                   _math(nt, 'MULTIPLY', n1.outputs[0], 0.5))
    height = _math(nt, 'ADD', height, _math(nt, 'MULTIPLY', fine.outputs[0], 0.16))
    height = _math(nt, 'SUBTRACT', height, _math(nt, 'MULTIPLY', crack2, 0.12))
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.05
    _link(nt, height, bump.inputs["Height"])
    _link(nt, bump.outputs["Normal"], bsdf.inputs["Normal"])
    _link(nt, col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.92
    bsdf.inputs["Specular IOR Level"].default_value = 0.22
    _link(nt, bsdf.outputs[0], out.inputs["Surface"])
    return mat


def make_leaf_material():
    mat = bpy.data.materials.new("Leaf")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
    mixs = nt.nodes.new("ShaderNodeMixShader")

    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "UVMap"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    _link(nt, uvn.outputs["UV"], sep.inputs[0])
    u, v = sep.outputs["X"], sep.outputs["Y"]
    du = _math(nt, 'ABSOLUTE', _math(nt, 'SUBTRACT', u, 0.5))
    vc = _math(nt, 'SUBTRACT', _math(nt, 'MULTIPLY', v, 9.0), _math(nt, 'MULTIPLY', du, 8.0))
    vf = _math(nt, 'FRACT', vc)
    side = _math(nt, 'SUBTRACT', 1.0, _smooth(nt, vf, 0.0, 0.17))
    mid = _math(nt, 'SUBTRACT', 1.0, _smooth(nt, du, 0.0, 0.05))
    blade = _smooth(nt, v, 0.10, 0.17)
    veins = _math(nt, 'MAXIMUM', _math(nt, 'MULTIPLY', side, 0.40), mid)
    veins = _math(nt, 'MULTIPLY', veins, blade)

    a_rnd = nt.nodes.new("ShaderNodeAttribute")
    a_rnd.attribute_name = "leaf_rand"
    a_dry = nt.nodes.new("ShaderNodeAttribute")
    a_dry.attribute_name = "leaf_dry"
    base = _ramp(nt, a_rnd.outputs["Fac"], [
        (0.00, (0.010, 0.042, 0.008)),
        (0.30, (0.020, 0.080, 0.012)),
        (0.62, (0.042, 0.130, 0.018)),
        (0.86, (0.095, 0.185, 0.024)),
        (1.00, (0.180, 0.245, 0.034))])
    col = _mix(nt, _math(nt, 'MULTIPLY', veins, 0.42), base, (0.26, 0.36, 0.10))
    drycol = _ramp(nt, a_dry.outputs["Fac"], [(0.0, (0.20, 0.22, 0.03)), (0.5, (0.36, 0.22, 0.04)),
                                              (1.0, (0.20, 0.10, 0.04))])
    col = _mix(nt, a_dry.outputs["Fac"], col, drycol)
    col = _mix(nt, _math(nt, 'MULTIPLY', _math(nt, 'SUBTRACT', 1.0, blade), 0.85), col, (0.17, 0.17, 0.05))

    geo = nt.nodes.new("ShaderNodeNewGeometry")
    back = geo.outputs["Backfacing"]
    col = _mix(nt, _math(nt, 'MULTIPLY', back, 0.55), col, _mix(nt, 0.5, col, (0.22, 0.30, 0.13)))

    _link(nt, col, bsdf.inputs["Base Color"])
    _link(nt, _math(nt, 'ADD', 0.36, _math(nt, 'MULTIPLY', back, 0.25)), bsdf.inputs["Roughness"])
    bsdf.inputs["Specular IOR Level"].default_value = 0.55

    tcol = _mix(nt, 0.45, col, (0.42, 0.55, 0.06))
    _link(nt, tcol, trans.inputs["Color"])

    nz = _noise(nt, None, 260.0, 3.0, 0.5, 0.0)
    hgt = _math(nt, 'SUBTRACT', _math(nt, 'MULTIPLY', nz.outputs[0], 0.12), veins)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.004
    _link(nt, hgt, bump.inputs["Height"])
    _link(nt, bump.outputs["Normal"], bsdf.inputs["Normal"])
    _link(nt, bump.outputs["Normal"], trans.inputs["Normal"])

    mixs.inputs[0].default_value = 0.34
    _link(nt, bsdf.outputs[0], mixs.inputs[1])
    _link(nt, trans.outputs[0], mixs.inputs[2])
    _link(nt, mixs.outputs[0], out.inputs["Surface"])
    return mat


def make_ground_material():
    mat = bpy.data.materials.new("Ground")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    n1 = _noise(nt, geo.outputs["Position"], 0.45, 7.0, 0.6, 0.4)
    n2 = _noise(nt, geo.outputs["Position"], 7.0, 8.0, 0.7, 0.0)
    n3 = _noise(nt, geo.outputs["Position"], 60.0, 5.0, 0.7, 0.0)
    f = _math(nt, 'ADD', _math(nt, 'MULTIPLY', n1.outputs[0], 0.55), _math(nt, 'MULTIPLY', n2.outputs[0], 0.45))
    col = _ramp(nt, f, [(0.25, (0.010, 0.016, 0.003)), (0.50, (0.018, 0.030, 0.005)),
                        (0.75, (0.034, 0.046, 0.008))])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    _link(nt, geo.outputs["Position"], sep.inputs[0])
    flat = nt.nodes.new("ShaderNodeCombineXYZ")
    _link(nt, sep.outputs["X"], flat.inputs["X"])
    _link(nt, sep.outputs["Y"], flat.inputs["Y"])
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = 'LENGTH'
    _link(nt, flat.outputs[0], ln.inputs[0])
    soil = _math(nt, 'SUBTRACT', 1.0, _smooth(nt, ln.outputs["Value"], 0.9, 3.2))
    soil = _math(nt, 'MULTIPLY', soil, _smooth(nt, n2.outputs[0], 0.25, 0.7))
    col = _mix(nt, _math(nt, 'MULTIPLY', soil, 0.8), col, (0.055, 0.040, 0.026))
    _link(nt, col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.95
    bsdf.inputs["Specular IOR Level"].default_value = 0.05
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.05
    _link(nt, _math(nt, 'ADD', n2.outputs[0], _math(nt, 'MULTIPLY', n3.outputs[0], 0.5)), bump.inputs["Height"])
    _link(nt, bump.outputs["Normal"], bsdf.inputs["Normal"])
    _link(nt, bsdf.outputs[0], out.inputs["Surface"])
    return mat


def make_grass_material():
    mat = bpy.data.materials.new("Grass")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
    mixs = nt.nodes.new("ShaderNodeMixShader")
    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "UVMap"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    _link(nt, uvn.outputs["UV"], sep.inputs[0])
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = "grass_rand"
    col = _ramp(nt, a.outputs["Fac"], [(0.0, (0.020, 0.060, 0.010)), (0.5, (0.050, 0.120, 0.018)),
                                       (1.0, (0.130, 0.190, 0.035))])
    col = _mix(nt, _math(nt, 'MULTIPLY', sep.outputs["Y"], 0.55), col, (0.11, 0.19, 0.03))
    _link(nt, col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.5
    _link(nt, _mix(nt, 0.4, col, (0.3, 0.45, 0.06)), trans.inputs["Color"])
    mixs.inputs[0].default_value = 0.3
    _link(nt, bsdf.outputs[0], mixs.inputs[1])
    _link(nt, trans.outputs[0], mixs.inputs[2])
    _link(nt, mixs.outputs[0], out.inputs["Surface"])
    return mat


# ================================================================= extra geometry
def build_grass(n_near, n_far):
    n = n_near + n_far
    rad = np.concatenate([0.42 + 8.6 * rng.random(n_near) ** 0.9,
                          9.0 + 37.0 * rng.random(n_far) ** 1.6])
    wsc = np.concatenate([np.ones(n_near), np.full(n_far, 2.6)])
    hsc = np.concatenate([np.ones(n_near), np.full(n_far, 1.25)])
    ang = rng.uniform(0, TAU, n)
    px, py = rad * np.cos(ang), rad * np.sin(ang)
    h = rng.uniform(0.06, 0.22, n) * (1.0 - 0.35 * np.clip(rad / 12.0, 0, 1)) * hsc
    w = rng.uniform(0.005, 0.011, n) * wsc
    yaw = rng.uniform(0, TAU, n)
    lean = rng.uniform(0.0, 0.55, n) * h
    dx, dy = np.cos(yaw), np.sin(yaw)
    sx, sy = -dy, dx
    z0 = 0.0
    base = np.stack([px, py, np.full(n, z0)], -1)
    p0 = base + np.stack([-sx * w / 2, -sy * w / 2, np.zeros(n)], -1)
    p1 = base + np.stack([sx * w / 2, sy * w / 2, np.zeros(n)], -1)
    mid = base + np.stack([dx * lean * 0.35, dy * lean * 0.35, h * 0.55], -1)
    p2 = mid + np.stack([-sx * w * 0.38, -sy * w * 0.38, np.zeros(n)], -1)
    p3 = mid + np.stack([sx * w * 0.38, sy * w * 0.38, np.zeros(n)], -1)
    tip = base + np.stack([dx * lean, dy * lean, h], -1)
    V = np.stack([p0, p1, p3, p2, tip], 1).reshape(-1, 3)
    off = (np.arange(n) * 5)[:, None]
    quads = (np.array([[0, 1, 3, 2]])[None] + off[:, :, None]).reshape(-1, 4)
    tris = (np.array([[2, 3, 4]])[None] + off[:, :, None]).reshape(-1, 3)
    quv = np.tile(np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 0.55], [0.0, 0.55]]), (n, 1))
    tuv = np.tile(np.array([[0.0, 0.55], [1.0, 0.55], [0.5, 1.0]]), (n, 1))
    return build_mesh("Grass", V, quads, tris, np.concatenate([quv, tuv]),
                      {"grass_rand": ('FLOAT', np.repeat(rng.random(n), 5))})


def build_fallen_leaves(n):
    rad = 0.7 + 6.0 * rng.random(n) ** 1.5
    ang = rng.uniform(0, TAU, n)
    O = np.stack([rad * np.cos(ang), rad * np.sin(ang), np.full(n, 0.045)], -1)
    a = rng.uniform(0, TAU, n)
    A = np.stack([np.cos(a), np.sin(a), rng.normal(0, 0.12, n)], -1)
    Nn = UP[None, :] + rng.normal(0, 0.15, A.shape)
    sizes = rng.uniform(0.15, 0.22, n)
    return build_leaves("Fallen_Leaves", O, A, Nn, sizes, rng.uniform(0.45, 1.0, n), rng.uniform(0.25, 1.0, n))


# ================================================================= scene
def new_obj(name, me, coll, mat=None):
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    return ob


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def setup_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'
    coll = bpy.data.collections.new("Tree")
    sc.collection.children.link(coll)
    env = bpy.data.collections.new("Environment")
    sc.collection.children.link(env)
    return sc, coll, env


def setup_render(sc):
    sc.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    want = arg("device", "OPTIX").upper()
    ok = False
    for t in ([want] if want != "AUTO" else ["OPTIX", "CUDA"]):
        try:
            prefs.compute_device_type = t
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type == t)
            sc.cycles.device = 'GPU'
            ok = True
            log("compute device:", t)
            break
        except Exception as e:
            log("device %s unavailable: %s" % (t, e))
    if not ok:
        sc.cycles.device = 'CPU'
        log("using CPU")
    sc.cycles.samples = SAMPLES
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    try:
        sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    sc.cycles.max_bounces = 8
    sc.cycles.diffuse_bounces = 4
    sc.cycles.glossy_bounces = 3
    sc.cycles.transmission_bounces = 6
    sc.cycles.transparent_max_bounces = 8
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = 'PNG'
    try:
        sc.view_settings.view_transform = 'AgX'
        sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    sc.render.resolution_percentage = int(100 * RES_SCALE)


def setup_world(sc, sun_az, sun_el):
    w = bpy.data.worlds.new("Sky")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = 'MULTIPLE_SCATTERING'
    sky.sun_disc = False
    sky.sun_elevation = math.radians(sun_el)
    sky.sun_rotation = math.radians(sun_az - 90.0)
    try:
        sky.aerosol_density = 0.5
        sky.ozone_density = 2.0
    except Exception:
        pass
    bg.inputs["Strength"].default_value = 0.30
    _link(nt, sky.outputs[0], bg.inputs["Color"])
    _link(nt, bg.outputs[0], out.inputs["Surface"])

    sun = bpy.data.lights.new("Sun", 'SUN')
    sun.energy = 5.2
    sun.angle = math.radians(1.6)
    sun.color = (1.0, 0.955, 0.89)
    ob = bpy.data.objects.new("Sun", sun)
    sc.collection.objects.link(ob)
    S = Vector((math.cos(math.radians(sun_el)) * math.cos(math.radians(sun_az)),
                math.cos(math.radians(sun_el)) * math.sin(math.radians(sun_az)),
                math.sin(math.radians(sun_el))))
    ob.rotation_euler = S.to_track_quat('Z', 'Y').to_euler()


def make_camera(sc, name, loc, target, lens, fstop=None):
    cam = bpy.data.cameras.new(name)
    cam.lens = lens
    cam.clip_start = 0.05
    cam.clip_end = 5000
    ob = bpy.data.objects.new(name, cam)
    sc.collection.objects.link(ob)
    ob.location = loc
    look_at(ob, target)
    if fstop:
        cam.dof.use_dof = True
        cam.dof.aperture_fstop = fstop
        cam.dof.focus_distance = (Vector(target) - Vector(loc)).length
    return ob


# ================================================================= main
def main():
    sc, coll, env = setup_scene()
    setup_render(sc)

    P, par = grow_skeleton()
    P, children, r, dtip, _ = smooth_and_measure(P, par)

    wood_me = build_wood(P, par, children, r)
    bark = make_bark_material("Bark", [(0.25, (0.022, 0.014, 0.009)), (0.55, (0.085, 0.052, 0.030)),
                                      (0.85, (0.170, 0.125, 0.085))], bump_strength=1.0, lichen=0.16)
    new_obj("Tree_Trunk_Branches", wood_me, coll, bark)

    tw_me, LO, LA, LD = build_twigs_and_leaves(P, par, r, dtip)
    twig_mat = make_bark_material("TwigBark", [(0.25, (0.050, 0.036, 0.020)), (0.6, (0.120, 0.095, 0.050)),
                                               (0.9, (0.170, 0.160, 0.080))], bump_strength=0.4, lichen=0.0)
    new_obj("Tree_Twigs", tw_me, coll, twig_mat)

    n = len(LO)
    sizes = rng.uniform(LEAF_LEN[0], LEAF_LEN[1], n)
    rnd = rng.beta(2.3, 2.3, n)
    dry = np.where(rng.random(n) < 0.05, rng.uniform(0.3, 0.75, n), rng.uniform(0.0, 0.08, n))
    A, Nn = leaf_frames(LA, LD)
    leaf_me = build_leaves("Tree_Leaves", LO, A, Nn, sizes, rnd, dry)
    new_obj("Tree_Leaves", leaf_me, coll, make_leaf_material())
    log("leaf mesh: %d verts, %d faces" % (len(leaf_me.vertices), len(leaf_me.polygons)))

    fallen = build_fallen_leaves(650)
    new_obj("Fallen_Leaves", fallen, env, bpy.data.materials["Leaf"])

    gme = bpy.data.meshes.new("Ground")
    s = 1500.0
    gme.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    gme.update()
    new_obj("Ground", gme, env, make_ground_material())

    if WITH_GRASS:
        gm = build_grass(110000, 140000)
        new_obj("Grass", gm, env, make_grass_material())
        log("grass: %d verts" % len(gm.vertices))

    sun_az, sun_el = -112.0, 41.0
    setup_world(sc, sun_az, sun_el)

    cams = {}
    cams["full"] = make_camera(sc, "Cam_Full", (11.0, -17.0, 1.8), (0.2, 0.0, 4.55), 50.0)
    cams["trunk"] = make_camera(sc, "Cam_Trunk", (2.5, -3.3, 0.85), (0.05, 0.0, 0.95), 35.0, fstop=6.3)

    # close-up: outermost foliage on the sunlit flank
    sa = math.radians(sun_az + 70.0)          # side-lit: lit faces + glowing translucent edges
    back = np.array([math.cos(sa), math.sin(sa), 0.0])
    rot = math.radians(0.0)
    cd_leaf = np.array([back[0] * math.cos(rot) - back[1] * math.sin(rot),
                        back[0] * math.sin(rot) + back[1] * math.cos(rot), 0.0])
    d = LO[:, :2] - CROWN_C[:2]
    score = (d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)) @ cd_leaf[:2]
    cand = np.nonzero((LO[:, 2] > 4.2) & (LO[:, 2] < 6.2))[0]
    order = cand[np.argsort(score[cand])]
    tgt = LO[order[int(len(order) * 0.995)]]
    loc = tgt + cd_leaf * 2.6 + np.array([0.0, 0.0, -0.30])
    cams["leaf"] = make_camera(sc, "Cam_Leaf", tuple(loc), tuple(tgt), 85.0, fstop=8.0)

    sc.camera = cams["full"]
    sc["tree_info"] = "procedural broadleaf tree: %d leaves, %d skeleton nodes" % (n, len(P))

    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, compress=True)
    log("saved", OUT_BLEND)

    views = {"full": (1600, 2000), "leaf": (1920, 1280), "trunk": (1600, 1280)}
    for v in RENDER:
        if v not in cams:
            continue
        sc.camera = cams[v]
        sc.render.resolution_x, sc.render.resolution_y = views[v]
        sc.render.filepath = os.path.join(HERE, "render_%s.png" % v)
        t = time.time()
        try:
            bpy.ops.render.render(write_still=True)
        except RuntimeError as e:
            log("render failed on current device (%s), retrying on CUDA" % e)
            prefs = bpy.context.preferences.addons['cycles'].preferences
            prefs.compute_device_type = 'CUDA'
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type == 'CUDA')
            bpy.ops.render.render(write_still=True)
        log("rendered %s in %.1fs" % (v, time.time() - t))


main()
