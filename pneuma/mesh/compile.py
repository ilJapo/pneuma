"""Compile a ``Design`` into flat solver arrays (``SimModel``, CONTRACTS C3).

Everything here is numpy, float64 while building, float32/int32 in the result.
Geometry is generated in Design space (Z-up) and converted to solver space (Y-up) at the end.

Phase-1 ASSUMPTIONS (marked so A02 can revisit them):
- Each tube/shell is its own closed mesh (no shared vertices between components). Flaps and
  membranes attach with non-conforming barycentric stitches ``x_i = w0 x_a + w1 x_b + w2 x_c``
  (point on triangle; point on edge when w2 = 0, as in nedo).
- Rest shape of a tube/shell = its given (inflated) geometry; rest shape of a flap/membrane
  = the flat strip unrolled from its initial ruled surface, widened by ``ease``.
- Hinge rest angle: initial angle for tubes, 0 (flat) for flaps.
- Every face belongs to at most two chambers (slot arrays ``face_ch``/``face_sign``).
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

import numpy as np

from ..contracts import TIERS, Tier
from ..doc import Design, Tube
from ..errors import PneumaError
from ..frames import to_solver

log = logging.getLogger("pneuma.mesh")


@dataclass
class SimModel:
    x0: np.ndarray            # (N,3) f32 Y-up
    mass: np.ndarray          # (N,) f32
    pinned: np.ndarray        # (N,) bool
    faces: np.ndarray         # (F,3) i32, CCW seen from outside of chambers
    face_fabric: np.ndarray   # (F,) i32
    face_dminv: np.ndarray    # (F,2,2) f32, rest frame aligned with the warp (grain) direction
    face_area0: np.ndarray    # (F,) f32
    face_ch: np.ndarray       # (F,2) i32 chamber slots, -1 = none
    face_sign: np.ndarray     # (F,2) f32 +1/-1
    hinge_idx: np.ndarray     # (H,4) i32 (opposite1, opposite2, edge_a, edge_b)
    hinge_k: np.ndarray       # (H,) f32  bend * 3 l0^2/(A1+A2)
    hinge_rest: np.ndarray    # (H,) f32
    stitch_idx: np.ndarray    # (S,4) i32: i, a, b, c
    stitch_w: np.ndarray      # (S,3) f32 barycentric weights of the target point on (a, b, c)
    stitch_k: np.ndarray      # (S,) f32
    fabric_k: np.ndarray      # (K,4) f32 k_warp, k_weft, k_shear, buckling_ratio
    fabric_names: list
    chamber_names: list
    chamber_T: np.ndarray     # (C,) f64
    chamber_p0: np.ndarray    # (C,) f64 initial gauge pressure
    color: np.ndarray         # (N,) i32
    color_groups: list        # list of int32 arrays of vertex ids
    # per-vertex adjacency (CSR) for the VBD gather
    vf_ptr: np.ndarray
    vf_face: np.ndarray
    vf_loc: np.ndarray
    vh_ptr: np.ndarray
    vh_hinge: np.ndarray
    vh_loc: np.ndarray
    vs_ptr: np.ndarray
    vs_stitch: np.ndarray
    vs_loc: np.ndarray
    entity_vertices: dict = field(default_factory=dict)   # entity id -> vertex ids (ModelMap-lite)
    entity_faces: dict = field(default_factory=dict)
    gravity: np.ndarray = field(default_factory=lambda: np.array([0, -9.81, 0], np.float32))
    p_atm: float = 101325.0
    ground: bool = True
    ground_y: float = 0.0
    friction: float = 0.6
    design: Design | None = None

    @property
    def n_vertices(self):
        return len(self.x0)

    @property
    def n_faces(self):
        return len(self.faces)

    def chamber_volumes(self, x=None) -> np.ndarray:
        x = self.x0 if x is None else x
        x = np.asarray(x, np.float64)
        f = self.faces
        vf = np.einsum("ij,ij->i", x[f[:, 0]], np.cross(x[f[:, 1]], x[f[:, 2]])) / 6.0
        V = np.zeros(len(self.chamber_names))
        for s in range(2):
            m = self.face_ch[:, s] >= 0
            np.add.at(V, self.face_ch[m, s], self.face_sign[m, s] * vf[m])
        return V

    def stitch_gap(self, x=None) -> np.ndarray:
        x = np.asarray(self.x0 if x is None else x, np.float64)
        if not len(self.stitch_idx):
            return np.zeros(0)
        i, a, b, c = self.stitch_idx.T
        w = self.stitch_w.astype(np.float64)
        p = w[:, :1] * x[a] + w[:, 1:2] * x[b] + w[:, 2:3] * x[c]
        return np.linalg.norm(x[i] - p, axis=1)

    def check(self):
        """Invariants of CONTRACTS C3 (subset)."""
        issues = []
        if np.any(self.face_area0 <= 1e-12):
            issues.append("E-MESH-0101 degenerate face")
        V = self.chamber_volumes()
        for c, v in zip(self.chamber_names, V):
            if v <= 0:
                issues.append(f"E-MESH-0201 chamber {c} has non-positive volume {v}")
        # closedness: every chamber edge appears with both orientations
        for ci, c in enumerate(self.chamber_names):
            m = np.any(self.face_ch == ci, axis=1)
            f = self.faces[m]
            e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
            fwd = set(map(tuple, e))
            if any((b, a) not in fwd for a, b in fwd):
                issues.append(f"E-MESH-0202 chamber {c} is not closed")
        x = self.x0.astype(np.float64)
        if len(self.stitch_idx):
            res = self.stitch_gap(x).max()
            if res > 1e-5:
                issues.append(f"E-MESH-0301 stitch rest residual {res:.2e} m")
        return issues


# ----------------------------------------------------------------------------- geometry builders

def _resample_polyline(P, n):
    P = np.asarray(P, np.float64)
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    t = np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, P[:, d]) for d in range(3)], axis=1), s[-1]


def _frames(C):
    T = np.gradient(C, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    a = np.array([0.0, 0.0, 1.0]) if abs(T[0, 2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    N = np.zeros_like(T)
    n = np.cross(T[0], a)
    n /= np.linalg.norm(n)
    for i in range(len(T)):          # parallel transport
        if i:
            n = n - T[i] * np.dot(n, T[i])
            n /= np.linalg.norm(n)
        N[i] = n
    B = np.cross(T, N)
    return T, N, B


class _Builder:
    def __init__(self):
        self.X = []          # list of (n,3) arrays
        self.nv = 0
        self.faces = []      # list of (m,3)
        self.face_fabric = []
        self.face_grain = []   # (m,3) 3D grain direction per face
        self.face_rest = []    # (m,3,2) rest 2D coords or None (=> from 3D)
        self.face_ch = []
        self.face_hinge_flat = []
        self.face_ease = []
        self.nf = 0

    def add_vertices(self, X):
        X = np.asarray(X, np.float64).reshape(-1, 3)
        base = self.nv
        self.X.append(X)
        self.nv += len(X)
        return base + np.arange(len(X))

    def add_faces(self, F, fabric, grain, ch, rest=None, flat=False, ease=0.0):
        F = np.asarray(F, np.int64).reshape(-1, 3)
        self.face_ease.append(ease)
        self.faces.append(F)
        self.face_fabric.append(np.full(len(F), fabric))
        self.face_grain.append(np.asarray(grain, np.float64).reshape(-1, 3))
        self.face_rest.append(rest)
        self.face_ch.append(np.full(len(F), ch))
        self.face_hinge_flat.append(np.full(len(F), flat))
        ids = self.nf + np.arange(len(F))
        self.nf += len(F)
        return ids


def _along(values, spine, C):
    """Per-spine-point values interpolated at the resampled ring centres (by arclength)."""
    v = np.atleast_1d(np.asarray(values, np.float64))
    if v.size == 1:
        return np.full(len(C), float(v[0]))
    s_sp = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(spine, axis=0), axis=1))])
    s_c = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))])
    s_c *= s_sp[-1] / max(s_c[-1], 1e-30)
    return np.interp(s_c, s_sp, v)


def _build_tube(b: _Builder, t: Tube, fabric_idx, ch_idx, seg, target_edge):
    spine = np.asarray(t.spine, np.float64)
    r_mean = float(np.mean(np.atleast_1d(t.radius)))
    length = np.linalg.norm(np.diff(spine, axis=0), axis=1).sum()
    e_ring = 2 * math.pi * r_mean / seg
    if length < 1e-9:                       # zero-length spine + domes = UV sphere
        if t.caps != "dome":
            raise PneumaError("E-MESH-0001", f"tube {t.id}: zero-length spine needs dome caps")
        n_cyl = 1
        C = spine[:1].copy()
        T, N, B = np.array([[0, 0, 1.0]]), np.array([[1.0, 0, 0]]), np.array([[0, 1.0, 0]])
        Rr = np.array([r_mean])
        Aa = np.array([float(np.mean(np.atleast_1d(t.aspect)))])
    else:
        n_cyl = max(2, int(round(length / e_ring)) + 1)
        C, _ = _resample_polyline(spine, n_cyl)
        T, N, B = _frames(C)
        Rr = _along(t.radius, spine, C)
        Aa = _along(t.aspect, spine, C)
    th = 2 * math.pi * np.arange(seg) / seg
    ring_pts = lambda c, n_, b_, rr, asp=1.0: c + rr * (np.cos(th)[:, None] * n_ + asp * np.sin(th)[:, None] * b_)

    m = max(2, seg // 4) if t.caps == "dome" else 0
    rings, centers = [], []
    # start cap rings (pole side first)
    r0, r1 = Rr[0], Rr[-1]
    for j in range(m - 1, 0, -1):
        phi = 0.5 * math.pi * j / m
        c = C[0] - T[0] * r0 * math.sin(phi)
        rings.append(ring_pts(c, N[0], B[0], r0 * math.cos(phi), Aa[0]))
        centers.append(c)
    cyl_start = len(rings)
    for i in range(n_cyl):
        rings.append(ring_pts(C[i], N[i], B[i], Rr[i], Aa[i]))
        centers.append(C[i])
    for j in range(1, m):
        phi = 0.5 * math.pi * j / m
        c = C[-1] + T[-1] * r1 * math.sin(phi)
        rings.append(ring_pts(c, N[-1], B[-1], r1 * math.cos(phi), Aa[-1]))
        centers.append(c)
    pole0 = C[0] - T[0] * r0 if m else C[0]
    pole1 = C[-1] + T[-1] * r1 if m else C[-1]

    ring_ids = [b.add_vertices(R) for R in rings]
    p0 = b.add_vertices(pole0)[0]
    p1 = b.add_vertices(pole1)[0]

    F, G = [], []
    k = np.arange(seg)
    k1 = (k + 1) % seg
    for a_ids, b_ids, ca, cb in zip(ring_ids[:-1], ring_ids[1:], centers[:-1], centers[1:]):
        F.append(np.stack([a_ids[k], a_ids[k1], b_ids[k]], 1))
        F.append(np.stack([a_ids[k1], b_ids[k1], b_ids[k]], 1))
        g = (cb - ca) / np.linalg.norm(cb - ca)
        G.append(np.repeat(g[None], 2 * seg, 0))
    F.append(np.stack([np.full(seg, p0), ring_ids[0][k1], ring_ids[0][k]], 1))
    G.append(np.repeat(((centers[0] - pole0) / (np.linalg.norm(centers[0] - pole0) + 1e-30))[None], seg, 0))
    F.append(np.stack([ring_ids[-1][k], ring_ids[-1][k1], np.full(seg, p1)], 1))
    G.append(np.repeat(((pole1 - centers[-1]) / (np.linalg.norm(pole1 - centers[-1]) + 1e-30))[None], seg, 0))
    F = np.concatenate(F)
    G = np.concatenate(G)
    if t.caps == "flat":   # grain on flat caps: any in-plane direction
        G[-2 * seg:] = N[[0]].repeat(2 * seg, 0)
    X = np.concatenate(b.X)
    vol = np.einsum("ij,ij->", X[F[:, 0]], np.cross(X[F[:, 1]], X[F[:, 2]])) / 6.0
    if vol < 0:
        F = F[:, ::-1].copy()
    fids = b.add_faces(F, fabric_idx, G, ch_idx)
    cyl = ring_ids[cyl_start:cyl_start + n_cyl]
    verts = np.concatenate(ring_ids + [[p0, p1]])
    return dict(cyl=cyl, centers=C, N=N, B=B, seg=seg, faces=fids, verts=verts, e=e_ring)


def _build_shell(b: _Builder, sh, fabric_idx, ch_idx, edge_scale):
    V = np.asarray(sh.vertices, np.float64)
    F = np.asarray(sh.faces, np.int64)
    if sh.max_edge:
        from ..shapes import subdivide
        V, F = subdivide(V, F, sh.max_edge * edge_scale)
    # drop unreferenced vertices
    used = np.unique(F)
    remap = -np.ones(len(V), np.int64)
    remap[used] = np.arange(len(used))
    V, F = V[used], remap[F]
    vol = np.einsum("ij,ij->", V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]])) / 6.0
    if vol < 0:
        F = F[:, ::-1].copy()
    ids = b.add_vertices(V)
    G = np.repeat(np.asarray(sh.grain, np.float64)[None], len(F), 0)
    fids = b.add_faces(ids[F], fabric_idx, G, ch_idx)
    e = np.linalg.norm(V[F[:, 0]] - V[F[:, 1]], axis=1).mean()
    return dict(faces=fids, verts=ids, e=e)


def _closest_on_triangles(p, A, B, C):
    """Closest point to p on each triangle (vectorised, Ericson RTCD 5.1.5). Returns (dist2, bary)."""
    ab, ac, ap = B - A, C - A, p - A
    d1, d2 = np.einsum("ij,ij->i", ab, ap), np.einsum("ij,ij->i", ac, ap)
    bp = p - B
    d3, d4 = np.einsum("ij,ij->i", ab, bp), np.einsum("ij,ij->i", ac, bp)
    cp = p - C
    d5, d6 = np.einsum("ij,ij->i", ab, cp), np.einsum("ij,ij->i", ac, cp)
    va = d3 * d6 - d5 * d4
    vb = d5 * d2 - d1 * d6
    vc = d1 * d4 - d3 * d2
    n = len(A)
    w = np.zeros((n, 3))
    done = np.zeros(n, bool)

    def put(mask, bary):
        nonlocal done
        m = mask & ~done
        w[m] = bary[m] if bary.ndim == 2 else bary
        done |= m

    one = lambda k: np.eye(3)[k]
    put((d1 <= 0) & (d2 <= 0), one(0))
    put((d3 >= 0) & (d4 <= d3), one(1))
    with np.errstate(divide="ignore", invalid="ignore"):
        v = d1 / (d1 - d3)
        put((vc <= 0) & (d1 >= 0) & (d3 <= 0), np.stack([1 - v, v, 0 * v], 1))
        put((d6 >= 0) & (d5 <= d6), one(2))
        ww = d2 / (d2 - d6)
        put((vb <= 0) & (d2 >= 0) & (d6 <= 0), np.stack([1 - ww, 0 * ww, ww], 1))
        u = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        put((va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0), np.stack([0 * u, 1 - u, u], 1))
        den = 1.0 / (va + vb + vc)
        put(np.ones(n, bool), np.stack([1 - (vb + vc) * den, vb * den, vc * den], 1))
    q = w[:, :1] * A + w[:, 1:2] * B + w[:, 2:3] * C
    return np.einsum("ij,ij->i", q - p, q - p), w


def _snap(X, F_ent, p):
    """Closest point on the surface made by faces F_ent (global ids) -> (face row, bary, point)."""
    d2, w = _closest_on_triangles(p, X[F_ent[:, 0]], X[F_ent[:, 1]], X[F_ent[:, 2]])
    k = int(np.argmin(d2))
    q = w[k, 0] * X[F_ent[k, 0]] + w[k, 1] * X[F_ent[k, 1]] + w[k, 2] * X[F_ent[k, 2]]
    return k, w[k], q


def _attach_line(info, angle, rng):
    seg = info["seg"]
    kk = int(round(angle / (2 * math.pi / seg))) % seg
    n = len(info["cyl"])
    return kk, (rng[0] * (n - 1), rng[1] * (n - 1))


def _line_point(info, kk, fi, X):
    n = len(info["cyl"])
    i0 = min(int(math.floor(fi)), n - 2)
    r = fi - i0
    j = info["cyl"][i0][kk]
    k = info["cyl"][i0 + 1][kk]
    return j, k, r, X[j] + r * (X[k] - X[j])


def _facing_angle(info, other_center):
    mid = len(info["centers"]) // 2
    d = other_center - info["centers"][mid]
    return math.atan2(np.dot(d, info["B"][mid]), np.dot(d, info["N"][mid]))


def _curve_on_surface(points, surf, Fall, X, e, n=None):
    """Resample the polyline through ``points`` every ~e metres and snap each sample to the surface.
    Returns positions (n,3) and attachment (face ids (n,3), bary (n,3)); attachment is None if free."""
    P = np.asarray(points, np.float64)
    L = np.linalg.norm(np.diff(P, axis=0), axis=1).sum()
    n = n or max(2, int(round(L / e)) + 1)
    Q, _ = _resample_polyline(P, n)
    if surf is None:
        return Q, None, None
    Fe = Fall[surf["faces"]]
    tri = np.zeros((n, 3), np.int64)
    bary = np.zeros((n, 3))
    for k in range(n):
        fi, w, q = _snap(X, Fe, Q[k])
        Q[k] = q
        tri[k] = Fe[fi]
        bary[k] = w
    return Q, tri, bary


def _attach_cols(spec, nu):
    if spec == "continuous":
        return list(range(nu))
    return sorted({int(round(float(t) * (nu - 1))) for t in spec})


def _build_membrane(b, mb, design, surfaces, Fall, X, fab_idx, tier, stitches):
    A = surfaces[mb.a]
    Bs = surfaces.get(mb.b) if mb.b is not None else None
    e = (A["e"] if Bs is None else 0.5 * (A["e"] + Bs["e"])) * tier.edge_length_scale
    pa, tri_a, w_a = _curve_on_surface(mb.curve_a, A, Fall, X, e)
    nu = len(pa)
    pb, tri_b, w_b = _curve_on_surface(mb.curve_b, Bs, Fall, X, e, n=nu)
    width = np.linalg.norm(pb - pa, axis=1)
    nv = max(3, int(round(width.mean() / e)) + 1)
    vv = np.linspace(0, 1, nv)
    grid = pa[:, None, :] + vv[None, :, None] * (pb - pa)[:, None, :]
    ids = b.add_vertices(grid.reshape(-1, 3)).reshape(nu, nv)
    # Rest shape = the initial ruled surface itself (works for curves of different lengths),
    # widened across the warp by ``ease``; warp = along the curves.
    Fq, G = [], []
    for u in range(nu - 1):
        gu = (pa[u + 1] - pa[u]) + (pb[u + 1] - pb[u])
        gu /= max(np.linalg.norm(gu), 1e-12)
        for v in range(nv - 1):
            a_, b_, c_, d_ = ids[u, v], ids[u + 1, v], ids[u + 1, v + 1], ids[u, v + 1]
            Fq += [(a_, b_, c_), (a_, c_, d_)] if (u + v) % 2 == 0 else [(a_, b_, d_), (b_, c_, d_)]
            G += [gu, gu]
    fids = b.add_faces(np.array(Fq), fab_idx[mb.fabric], np.array(G), -1, flat=True, ease=mb.ease)
    fab = design.fabrics[mb.fabric]
    kst = mb.stitch_stiffness or 2.0 * max(fab.k_warp, fab.k_weft)
    for row, tri, w, spec in ((0, tri_a, w_a, mb.attach_a), (nv - 1, tri_b, w_b, mb.attach_b)):
        if tri is None:
            continue
        for u in _attach_cols(spec, nu):
            stitches.append((ids[u, row], *tri[u], *w[u], kst))
    return dict(verts=ids.ravel(), faces=fids, e=e)


def compile_design(design: Design, tier: Tier | str = "interactive") -> SimModel:
    tier = TIERS[tier] if isinstance(tier, str) else tier
    issues = design.validate()
    if issues:
        raise PneumaError("E-DOC-0000", "; ".join(issues))
    fab_names = list(design.fabrics)
    ch_names = list(design.chambers)
    fab_idx = {n: i for i, n in enumerate(fab_names)}
    ch_idx = {n: i for i, n in enumerate(ch_names)}

    b = _Builder()
    tubes = {}
    for t in design.tubes.values():
        seg = t.segments or tier.ring_segments
        tubes[t.id] = _build_tube(b, t, fab_idx[t.fabric], ch_idx[t.chamber], seg, None)
        if t.grain == "hoop":
            gi = b.face_grain[-1]
            b.face_grain[-1] = gi  # converted below once normals are known
            tubes[t.id]["hoop"] = True
    shells = {}
    for sh in design.shells.values():
        shells[sh.id] = _build_shell(b, sh, fab_idx[sh.fabric], ch_idx[sh.chamber], tier.edge_length_scale)

    stitches = []   # (i, a, b, c, w0, w1, w2, k_stitch)
    flap_info = {}
    X = np.concatenate(b.X)
    for f in design.flaps.values():
        A, Bt = tubes[f.a], tubes[f.b]
        ang_a = f.angle_a if f.angle_a is not None else _facing_angle(A, Bt["centers"][len(Bt["centers"]) // 2])
        ang_b = f.angle_b if f.angle_b is not None else _facing_angle(Bt, A["centers"][len(A["centers"]) // 2])
        ka, (a0, a1) = _attach_line(A, ang_a, f.range_a)
        kb, (b0, b1) = _attach_line(Bt, ang_b, f.range_b)
        e = 0.5 * (A["e"] + Bt["e"]) * tier.edge_length_scale
        # sample attach lines densely to measure lengths
        ts = np.linspace(0, 1, 64)
        PA = np.array([_line_point(A, ka, a0 + t_ * (a1 - a0), X)[3] for t_ in ts])
        PB = np.array([_line_point(Bt, kb, b0 + t_ * (b1 - b0), X)[3] for t_ in ts])
        Lmid = 0.5 * (np.linalg.norm(np.diff(PA, axis=0), axis=1).sum()
                      + np.linalg.norm(np.diff(PB, axis=0), axis=1).sum())
        width = np.linalg.norm(PB - PA, axis=1).mean()
        nu = max(2, int(round(Lmid / e)) + 1)
        nv = max(3, int(round(width / e)) + 1)
        tu = np.linspace(0, 1, nu)
        stA = [_line_point(A, ka, a0 + t_ * (a1 - a0), X) for t_ in tu]
        stB = [_line_point(Bt, kb, b0 + t_ * (b1 - b0), X) for t_ in tu]
        pa = np.array([s[3] for s in stA])
        pb = np.array([s[3] for s in stB])
        vv = np.linspace(0, 1, nv)
        grid = pa[:, None, :] + vv[None, :, None] * (pb - pa)[:, None, :]      # (nu,nv,3)
        ids = b.add_vertices(grid.reshape(-1, 3)).reshape(nu, nv)
        # rest coordinates: along = mean arclength, across = local width * (1+ease)
        sa = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pa, axis=0), axis=1))])
        sb = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pb, axis=0), axis=1))])
        along = 0.5 * (sa + sb)
        wid = np.linalg.norm(pb - pa, axis=1) * (1.0 + f.ease)
        rest = np.stack([np.repeat(along[:, None], nv, 1), vv[None, :] * wid[:, None]], -1)  # (nu,nv,2)
        Fq = []
        for u in range(nu - 1):
            for v in range(nv - 1):
                a_, b_, c_, d_ = ids[u, v], ids[u + 1, v], ids[u + 1, v + 1], ids[u, v + 1]
                if (u + v) % 2 == 0:
                    Fq += [(a_, b_, c_), (a_, c_, d_)]
                else:
                    Fq += [(a_, b_, d_), (b_, c_, d_)]
        Fq = np.array(Fq)
        R2 = np.zeros((len(Fq), 3, 2))
        rest_flat = rest.reshape(-1, 2)
        R2[:] = rest_flat[Fq - ids[0, 0]]
        Xg = np.concatenate([X, grid.reshape(-1, 3)])
        grain = (Xg[ids[-1, nv // 2]] - Xg[ids[0, nv // 2]])
        grain = np.repeat((grain / np.linalg.norm(grain))[None], len(Fq), 0)
        fids = b.add_faces(Fq, fab_idx[f.fabric], grain, -1, rest=R2, flat=True)
        kst = f.stitch_stiffness or 2.0 * max(design.fabrics[f.fabric].k_warp, design.fabrics[f.fabric].k_weft)
        for u in range(nu):
            j, k, r, _ = stA[u]
            stitches.append((ids[u, 0], j, k, k, 1 - r, r, 0.0, kst))
            j, k, r, _ = stB[u]
            stitches.append((ids[u, nv - 1], j, k, k, 1 - r, r, 0.0, kst))
        flap_info[f.id] = dict(verts=ids.ravel(), faces=fids)
        X = Xg

    surfaces = {**tubes, **shells}
    Fall = np.concatenate(b.faces)
    for mb in design.membranes.values():
        info = _build_membrane(b, mb, design, surfaces, Fall, X, fab_idx, tier, stitches)
        flap_info[mb.id] = info
        X = np.concatenate(b.X)

    X = np.concatenate(b.X)
    F = np.concatenate(b.faces)
    face_fabric = np.concatenate(b.face_fabric)
    grain3 = np.concatenate(b.face_grain)
    face_ch1 = np.concatenate(b.face_ch)
    flat = np.concatenate(b.face_hinge_flat)
    # hoop grain for tubes that ask for it
    e1 = X[F[:, 1]] - X[F[:, 0]]
    e2 = X[F[:, 2]] - X[F[:, 0]]
    nrm = np.cross(e1, e2)
    area = 0.5 * np.linalg.norm(nrm, axis=1)
    nhat = nrm / (2 * area[:, None])
    for t in design.tubes.values():
        if tubes[t.id].get("hoop"):
            fi = tubes[t.id]["faces"]
            grain3[fi] = np.cross(nhat[fi], grain3[fi])

    # rest frame per face aligned with grain
    Dminv = np.zeros((len(F), 2, 2))
    area0 = np.zeros(len(F))
    off = 0
    for Fi, rest, ease in zip(b.faces, b.face_rest, b.face_ease):
        sl = slice(off, off + len(Fi))
        off += len(Fi)
        if rest is None:
            g = grain3[sl] - nhat[sl] * np.einsum("ij,ij->i", grain3[sl], nhat[sl])[:, None]
            gn = np.linalg.norm(g, axis=1)
            bad = gn < 1e-6
            g[bad] = e1[sl][bad]
            g /= np.linalg.norm(g, axis=1, keepdims=True)
            h = np.cross(nhat[sl], g)
            P = np.stack([X[Fi[:, c]] for c in range(3)], 1)       # (m,3,3)
            R = np.stack([np.einsum("mcd,md->mc", P, g), np.einsum("mcd,md->mc", P, h)], -1)  # (m,3,2)
            R[..., 1] *= 1.0 + ease          # ease/pre-tension across the warp (membranes)
        else:
            R = rest   # flap: rest coords with u axis = warp (along the flap)
        Dm = np.stack([R[:, 1] - R[:, 0], R[:, 2] - R[:, 0]], -1)   # (m,2,2) columns = edges
        Dminv[sl] = np.linalg.inv(Dm)
        area0[sl] = 0.5 * np.abs(np.linalg.det(Dm))

    N = len(X)
    mass = np.zeros(N)
    fab = design.fabrics
    dens = np.array([fab[n].density for n in fab_names])[face_fabric]
    for c in range(3):
        np.add.at(mass, F[:, c], dens * area0 / 3.0)

    # hinges
    edges = {}
    for fi, (a_, b_, c_) in enumerate(F):
        for (p, q, o) in ((a_, b_, c_), (b_, c_, a_), (c_, a_, b_)):
            key = (min(p, q), max(p, q))
            edges.setdefault(key, []).append((fi, o, p, q))
    H, Hk, Hr = [], [], []
    bend = np.array([fab[n].bend for n in fab_names])
    for key, lst in edges.items():
        if len(lst) != 2:
            continue
        (f1, o1, p, q), (f2, o2, _, _) = lst
        H.append((o1, o2, p, q))
        l0 = np.linalg.norm(X[p] - X[q])
        Hk.append(bend[face_fabric[f1]] * 3.0 * l0 * l0 / (area0[f1] + area0[f2]))
        Hr.append(0.0 if flat[f1] else _dihedral(X[o1], X[o2], X[p], X[q]))
    H = np.array(H, np.int64).reshape(-1, 4)

    S = np.array([s[:4] for s in stitches], np.int64).reshape(-1, 4)
    Sw = np.array([s[4:7] for s in stitches], np.float64).reshape(-1, 3)
    Sk = np.array([s[7] for s in stitches]).reshape(-1)

    pinned = np.zeros(N, bool)
    ent_verts = {**{k: v["verts"] for k, v in surfaces.items()}, **{k: v["verts"] for k, v in flap_info.items()}}
    for a in design.anchors.values():
        if a.point is not None:
            vid = np.asarray(ent_verts[a.entity])
            d = np.linalg.norm(X[vid] - np.asarray(a.point, np.float64), axis=1)
            pinned[vid[d <= a.radius] if a.radius > 0 else vid[[np.argmin(d)]]] = True
            continue
        if a.entity not in tubes:
            raise PneumaError("E-MESH-0501", f"anchor {a.id}: only tubes take start/end; give a point")
        info = tubes[a.entity]
        n = len(info["cyl"])
        i = 0 if a.at == "start" else n - 1 if a.at == "end" else int(round(float(a.at) * (n - 1)))
        pinned[info["cyl"][i]] = True

    face_ch = np.full((len(F), 2), -1, np.int64)
    face_ch[:, 0] = face_ch1
    face_sign = np.where(face_ch >= 0, 1.0, 0.0)

    color, groups = _color(N, F, H, S)
    vf = _csr(N, F)
    vh = _csr(N, H)
    vs = _csr(N, S)

    sc = design.scenario
    Xs = to_solver(X)
    model = SimModel(
        x0=Xs.astype(np.float32), mass=mass.astype(np.float32), pinned=pinned,
        faces=F.astype(np.int32), face_fabric=face_fabric.astype(np.int32),
        face_dminv=Dminv.astype(np.float32), face_area0=area0.astype(np.float32),
        face_ch=face_ch.astype(np.int32), face_sign=face_sign.astype(np.float32),
        hinge_idx=H.astype(np.int32), hinge_k=np.array(Hk, np.float32),
        hinge_rest=np.array(Hr, np.float32),
        stitch_idx=S.astype(np.int32), stitch_w=Sw.astype(np.float32), stitch_k=Sk.astype(np.float32),
        fabric_k=np.array([[fab[n].k_warp, fab[n].k_weft, fab[n].k_shear, fab[n].buckling_ratio]
                           for n in fab_names], np.float32),
        fabric_names=fab_names, chamber_names=ch_names,
        chamber_T=np.array([design.chambers[c].T_K for c in ch_names]),
        chamber_p0=np.array([design.chambers[c].p_gauge_init for c in ch_names]),
        color=color, color_groups=groups,
        vf_ptr=vf[0], vf_face=vf[1], vf_loc=vf[2],
        vh_ptr=vh[0], vh_hinge=vh[1], vh_loc=vh[2],
        vs_ptr=vs[0], vs_stitch=vs[1], vs_loc=vs[2],
        entity_vertices=ent_verts,
        entity_faces={**{k: v["faces"] for k, v in surfaces.items()},
                      **{k: v["faces"] for k, v in flap_info.items()}},
        gravity=to_solver(np.array(sc.gravity)).astype(np.float32),
        p_atm=float(sc.atmosphere), ground=bool(sc.ground), ground_y=float(sc.ground_z),
        friction=float(sc.friction), design=design,
    )
    log.info("compiled: %d vertices, %d faces, %d hinges, %d stitches, %d colors",
             N, len(F), len(H), len(S), len(groups))
    return model


def _dihedral(x0, x1, x2, x3):
    """Signed dihedral angle of hinge (opposite0, opposite1, edge_a, edge_b). Same convention as kernels."""
    e = x3 - x2
    n1 = np.cross(x2 - x0, x3 - x0)
    n2 = np.cross(x3 - x1, x2 - x1)
    n1 /= np.linalg.norm(n1)
    n2 /= np.linalg.norm(n2)
    en = e / np.linalg.norm(e)
    return math.atan2(np.dot(np.cross(n1, n2), en), np.dot(n1, n2))


def _csr(N, elems):
    elems = np.asarray(elems).reshape(len(elems), -1) if len(elems) else np.zeros((0, 1), np.int64)
    m, k = elems.shape
    v = elems.ravel()
    eid = np.repeat(np.arange(m), k)
    loc = np.tile(np.arange(k), m)
    order = np.argsort(v, kind="stable")
    counts = np.bincount(v, minlength=N) if len(v) else np.zeros(N, np.int64)
    ptr = np.concatenate([[0], np.cumsum(counts)])
    return ptr.astype(np.int32), eid[order].astype(np.int32), loc[order].astype(np.int32)


def _color(N, F, H, S):
    """Greedy vertex colouring: vertices sharing any element get different colours."""
    nbr = [set() for _ in range(N)]
    for E in (F, H, S):
        E = np.asarray(E)
        if not len(E):
            continue
        k = E.shape[1]
        for a in range(k):
            for c in range(k):
                if a != c:
                    for p, q in zip(E[:, a], E[:, c]):
                        if p != q:
                            nbr[p].add(q)
    order = sorted(range(N), key=lambda i: -len(nbr[i]))
    color = np.full(N, -1, np.int32)
    for i in order:
        used = {color[j] for j in nbr[i]}
        c = 0
        while c in used:
            c += 1
        color[i] = c
    groups = [np.nonzero(color == c)[0].astype(np.int32) for c in range(color.max() + 1)]
    return color, groups
