"""Micro-benchmark: how fast is a cloth-like gradient kernel on Warp's CPU backend?
Run with:  python warp_cpu_bench.py
Uses a regular grid mesh and a Neo-Hookean-like triangle energy gradient with
atomic scatter (the same access pattern as NEDO's `elasticity_gradient`), then a
VBD-like gather kernel (per-vertex loop over incident triangles) for comparison.
"""
import time

import numpy as np
import warp as wp

wp.config.quiet = True
wp.init()


@wp.kernel
def tri_gradient_scatter(
    x: wp.array(dtype=wp.vec3),
    faces: wp.array2d(dtype=wp.int32),
    dm_inv: wp.array(dtype=wp.mat22),
    area: wp.array(dtype=float),
    mu: float,
    kappa: float,
    grad: wp.array(dtype=wp.vec3),
):
    f = wp.tid()
    i = faces[f, 0]
    j = faces[f, 1]
    k = faces[f, 2]
    a = x[j] - x[i]
    b = x[k] - x[i]
    d = dm_inv[f]
    f0 = a * d[0, 0] + b * d[1, 0]
    f1 = a * d[0, 1] + b * d[1, 1]
    c = wp.cross(f0, f1)
    J = wp.sqrt(wp.max(wp.dot(c, c), 1.0e-20))
    deriv = (kappa * (J - 1.0) - mu) / (2.0 * J)
    p0 = area[f] * (mu * f0 + 2.0 * deriv * wp.cross(f1, c))
    p1 = area[f] * (mu * f1 + 2.0 * deriv * wp.cross(c, f0))
    g1 = p0 * d[0, 0] + p1 * d[0, 1]
    g2 = p0 * d[1, 0] + p1 * d[1, 1]
    wp.atomic_add(grad, j, g1)
    wp.atomic_add(grad, k, g2)
    wp.atomic_add(grad, i, -(g1 + g2))


@wp.kernel
def vertex_gather_gradient(
    x: wp.array(dtype=wp.vec3),
    row_ptr: wp.array(dtype=wp.int32),
    inc_face: wp.array(dtype=wp.int32),
    faces: wp.array2d(dtype=wp.int32),
    dm_inv: wp.array(dtype=wp.mat22),
    area: wp.array(dtype=float),
    mu: float,
    kappa: float,
    grad: wp.array(dtype=wp.vec3),
):
    v = wp.tid()
    acc = wp.vec3(0.0, 0.0, 0.0)
    for e in range(row_ptr[v], row_ptr[v + 1]):
        f = inc_face[e]
        i = faces[f, 0]
        j = faces[f, 1]
        k = faces[f, 2]
        a = x[j] - x[i]
        b = x[k] - x[i]
        d = dm_inv[f]
        f0 = a * d[0, 0] + b * d[1, 0]
        f1 = a * d[0, 1] + b * d[1, 1]
        c = wp.cross(f0, f1)
        J = wp.sqrt(wp.max(wp.dot(c, c), 1.0e-20))
        deriv = (kappa * (J - 1.0) - mu) / (2.0 * J)
        p0 = area[f] * (mu * f0 + 2.0 * deriv * wp.cross(f1, c))
        p1 = area[f] * (mu * f1 + 2.0 * deriv * wp.cross(c, f0))
        g1 = p0 * d[0, 0] + p1 * d[0, 1]
        g2 = p0 * d[1, 0] + p1 * d[1, 1]
        if v == j:
            acc += g1
        elif v == k:
            acc += g2
        else:
            acc -= g1 + g2
    grad[v] = acc


def grid(n):
    u = np.linspace(0.0, 1.0, n, dtype=np.float32)
    X, Z = np.meshgrid(u, u, indexing="ij")
    pos = np.stack([X, np.zeros_like(X), Z], -1).reshape(-1, 3)
    idx = np.arange(n * n).reshape(n, n)
    a = idx[:-1, :-1].ravel()
    b = a + n
    t1 = np.stack([a, b + 1, b], 1)
    t2 = np.stack([a, a + 1, b + 1], 1)
    faces = np.concatenate([t1, t2]).astype(np.int32)
    return pos, faces


def main():
    for n in (50, 100, 150):
        pos, faces = grid(n)
        pos = pos + np.random.default_rng(0).normal(0, 1e-3, pos.shape).astype(np.float32)
        # rest 2D frame per triangle (axis-aligned right triangles)
        rest = grid(n)[0]
        e1 = rest[faces[:, 1]] - rest[faces[:, 0]]
        e2 = rest[faces[:, 2]] - rest[faces[:, 0]]
        D = np.stack([np.stack([e1[:, 0], e2[:, 0]], -1), np.stack([e1[:, 2], e2[:, 2]], -1)], -2)
        dm = np.linalg.inv(D).astype(np.float32)
        area = (0.5 * np.abs(np.linalg.det(D))).astype(np.float32)
        # incident-face CSR for the gather kernel
        counts = np.bincount(faces.ravel(), minlength=len(pos))
        row_ptr = np.concatenate([[0], np.cumsum(counts)]).astype(np.int32)
        order = np.argsort(faces.ravel(), kind="stable")
        inc_face = (order // 3).astype(np.int32)

        x = wp.array(pos, dtype=wp.vec3, device="cpu")
        fw = wp.array(faces, dtype=wp.int32, device="cpu")
        dmw = wp.array(dm, dtype=wp.mat22, device="cpu")
        aw = wp.array(area, dtype=float, device="cpu")
        g = wp.zeros(len(pos), dtype=wp.vec3, device="cpu")
        rp = wp.array(row_ptr, dtype=wp.int32, device="cpu")
        inc = wp.array(inc_face, dtype=wp.int32, device="cpu")

        def run_scatter():
            g.zero_()
            wp.launch(tri_gradient_scatter, dim=len(faces), inputs=[x, fw, dmw, aw, 10.0, 20.0, g], device="cpu")

        def run_gather():
            wp.launch(vertex_gather_gradient, dim=len(pos), inputs=[x, rp, inc, fw, dmw, aw, 10.0, 20.0, g], device="cpu")

        t = time.perf_counter()
        run_scatter()
        run_gather()
        wp.synchronize()
        jit = time.perf_counter() - t
        res = {}
        for name, fn in (("scatter", run_scatter), ("gather", run_gather)):
            fn()
            wp.synchronize()
            t = time.perf_counter()
            for _ in range(50):
                fn()
            wp.synchronize()
            res[name] = (time.perf_counter() - t) / 50 * 1e3
        print(f"grid {n}x{n}: verts={len(pos):6d} tris={len(faces):6d} | first-call(JIT)={jit:5.2f}s | "
              f"scatter={res['scatter']:7.3f} ms/eval  gather={res['gather']:7.3f} ms/eval")


if __name__ == "__main__":
    main()
