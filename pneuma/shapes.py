"""Free-form closed surfaces for ``Shell`` chambers (numpy only). All in Design space (Z-up).

Every function returns ``(V, F)``: vertices (n,3) float64 and triangles (m,3) int64. Orientation
does not matter (the compiler orients each chamber outwards). Use ``shell(...)`` to wrap a result
into a ``Shell`` entity.
"""
from __future__ import annotations

import math

import numpy as np

from .doc import Shell


def shell(id, fabric, chamber, VF, **kw) -> Shell:
    V, F = VF
    return Shell(id, fabric, chamber, vertices=np.asarray(V).tolist(), faces=np.asarray(F).tolist(), **kw)


def _grid_faces(rows, cols, wrap_cols=True):
    F = []
    cc = cols if wrap_cols else cols - 1
    for i in range(rows - 1):
        for j in range(cc):
            a, b = i * cols + j, i * cols + (j + 1) % cols
            c, d = a + cols, b + cols
            F += [(a, b, c), (b, d, c)]
    return F


def loft(sections, caps=True):
    """Closed surface through a sequence of closed sections (each a (M,3) polyline, same M for all).
    Caps are fans to the section centroid. This is the most general 'free-form' generator: any
    outline (ellipse, rounded rectangle, airfoil, ...) swept along any path, changing on the way."""
    S = [np.asarray(s, np.float64) for s in sections]
    M = len(S[0])
    if any(len(s) != M for s in S):
        raise ValueError("all sections need the same number of points")
    V = np.concatenate(S)
    F = _grid_faces(len(S), M)
    if caps:
        c0 = len(V)
        c1 = c0 + 1
        V = np.concatenate([V, S[0].mean(0, keepdims=True), S[-1].mean(0, keepdims=True)])
        last = (len(S) - 1) * M
        for j in range(M):
            F.append((c0, (j + 1) % M, j))
            F.append((c1, last + j, last + (j + 1) % M))
    return V, np.array(F, np.int64)


def revolve(profile, n=24, center=(0, 0, 0)):
    """Surface of revolution around the Z axis. ``profile`` = [(r, z), ...] from bottom to top;
    end points with r == 0 become poles, otherwise the ends are closed with flat fans."""
    P = np.asarray(profile, np.float64)
    th = 2 * math.pi * np.arange(n) / n
    rings, poles = [], [None, None]
    for k, (r, z) in enumerate(P):
        if r <= 1e-12 and k in (0, len(P) - 1):
            poles[0 if k == 0 else 1] = np.array([0, 0, z])
            continue
        rings.append(np.stack([r * np.cos(th), r * np.sin(th), np.full(n, z)], 1))
    V = np.concatenate(rings)
    F = _grid_faces(len(rings), n)
    extra = []
    for side, ring0 in ((0, 0), (1, (len(rings) - 1) * n)):
        p = poles[side] if poles[side] is not None else rings[0 if side == 0 else -1].mean(0)
        idx = len(V) + len(extra)
        extra.append(p)
        for j in range(n):
            a, b = ring0 + j, ring0 + (j + 1) % n
            F.append((idx, b, a) if side == 0 else (idx, a, b))
    V = np.concatenate([V, np.array(extra)]) + np.asarray(center, np.float64)
    return V, np.array(F, np.int64)


def ellipsoid(center=(0, 0, 0), radii=(1, 1, 1), n=24):
    """Ellipsoid (UV sphere scaled per axis)."""
    m = max(3, n // 2)
    phis = np.linspace(-math.pi / 2, math.pi / 2, m + 1)
    V, F = revolve([(math.cos(p), math.sin(p)) for p in phis], n)
    V = V * np.asarray(radii, np.float64) + np.asarray(center, np.float64)
    return V, F


def superellipsoid(center=(0, 0, 0), radii=(1, 1, 1), e=0.3, n=24):
    """Pillow/cushion-like shapes: e -> 0 gives a box with rounded edges, e = 1 an ellipsoid."""
    V, F = ellipsoid((0, 0, 0), (1, 1, 1), n)
    s = lambda x: np.sign(x) * np.abs(x) ** e
    cphi = np.hypot(V[:, 0], V[:, 1])
    safe = np.maximum(cphi, 1e-12)
    X = np.stack([cphi ** e * s(V[:, 0] / safe), cphi ** e * s(V[:, 1] / safe), s(V[:, 2])], 1)
    return X * np.asarray(radii, np.float64) + np.asarray(center, np.float64), F


def torus(center=(0, 0, 0), R=1.0, r=0.25, n_major=32, n_minor=12):
    """Ring-shaped chamber around the Z axis."""
    u = 2 * math.pi * np.arange(n_major) / n_major
    v = 2 * math.pi * np.arange(n_minor) / n_minor
    U, Vv = np.meshgrid(u, v, indexing="ij")
    X = np.stack([(R + r * np.cos(Vv)) * np.cos(U), (R + r * np.cos(Vv)) * np.sin(U), r * np.sin(Vv)], -1)
    V = X.reshape(-1, 3) + np.asarray(center, np.float64)
    F = []
    for i in range(n_major):
        for j in range(n_minor):
            a = i * n_minor + j
            b = i * n_minor + (j + 1) % n_minor
            c = ((i + 1) % n_major) * n_minor + j
            d = ((i + 1) % n_major) * n_minor + (j + 1) % n_minor
            F += [(a, c, b), (b, c, d)]
    return V, np.array(F, np.int64)


def ellipse_section(center, normal, up, a, b, M=16):
    """Closed elliptical section (M points) centred at ``center`` in the plane normal to ``normal``."""
    n = np.asarray(normal, np.float64)
    n /= np.linalg.norm(n)
    u = np.asarray(up, np.float64)
    u = u - n * np.dot(u, n)
    u /= np.linalg.norm(u)
    w = np.cross(n, u)
    t = 2 * math.pi * np.arange(M) / M
    return np.asarray(center) + a * np.cos(t)[:, None] * w + b * np.sin(t)[:, None] * u


def subdivide(V, F, max_edge):
    """Midpoint subdivision (1 -> 4) until every edge is <= max_edge. Keeps the shape's facets."""
    V = np.asarray(V, np.float64)
    F = np.asarray(F, np.int64)
    for _ in range(8):
        e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
        if np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1).max() <= max_edge:
            break
        key = np.sort(e, 1)
        uniq, inv = np.unique(key, axis=0, return_inverse=True)
        mid = len(V) + inv.reshape(3, -1).T          # (m,3) midpoint index of edges 01, 12, 20
        V = np.concatenate([V, 0.5 * (V[uniq[:, 0]] + V[uniq[:, 1]])])
        a, b, c = F.T
        m01, m12, m20 = mid.T
        F = np.concatenate([np.stack([a, m01, m20], 1), np.stack([m01, b, m12], 1),
                            np.stack([m20, m12, c], 1), np.stack([m01, m12, m20], 1)])
    return V, F


def load_obj(path):
    """Triangles (and quads/polygons as fans) from a Wavefront OBJ file. Must be a closed surface."""
    V, F = [], []
    with open(path) as fh:
        for line in fh:
            p = line.split()
            if not p:
                continue
            if p[0] == "v":
                V.append([float(x) for x in p[1:4]])
            elif p[0] == "f":
                idx = [int(q.split("/")[0]) for q in p[1:]]
                idx = [i - 1 if i > 0 else len(V) + i for i in idx]
                for k in range(1, len(idx) - 1):
                    F.append((idx[0], idx[k], idx[k + 1]))
    return np.array(V, np.float64), np.array(F, np.int64)
