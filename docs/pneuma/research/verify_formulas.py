"""Numerical sanity checks for formulas that the plan will state as facts.

1. Chamber volume V(x) = 1/6 * sum_f x_a . (x_b x x_c) is AFFINE in each single vertex,
   so d2V/dx_i2 = 0 and dV/dx_i = 1/6 * sum_{f containing i} (x_b x x_c) (cyclic order).
2. Isothermal gas energy E(V) = -n R T ln V + p_atm V  ->  force on vertex i = (p - p_atm) dV/dx_i,
   and the 3x3 diagonal Hessian block is (n R T / V^2) g g^T  (PSD, rank 1).
3. Orifice flow constants for air (gamma = 1.4, R = 287.05).
"""
import numpy as np


def icosphere(subdiv=2, r=1.0):
    t = (1 + 5 ** 0.5) / 2
    v = np.array([[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t],
                  [0, -1, -t], [0, 1, -t], [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]], float)
    f = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4],
                  [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8],
                  [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]])
    v = v / np.linalg.norm(v, axis=1, keepdims=True)
    for _ in range(subdiv):
        cache, verts, faces = {}, list(v), []

        def mid(a, b):
            k = (min(a, b), max(a, b))
            if k not in cache:
                m = (verts[a] + verts[b]) / 2
                verts.append(m / np.linalg.norm(m))
                cache[k] = len(verts) - 1
            return cache[k]

        for a, b, c in f:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            faces += [[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]]
        v, f = np.array(verts), np.array(faces)
    return v * r, f


def volume(x, f):
    a, b, c = x[f[:, 0]], x[f[:, 1]], x[f[:, 2]]
    return np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0


def dvolume(x, f):
    g = np.zeros_like(x)
    a, b, c = x[f[:, 0]], x[f[:, 1]], x[f[:, 2]]
    np.add.at(g, f[:, 0], np.cross(b, c) / 6.0)
    np.add.at(g, f[:, 1], np.cross(c, a) / 6.0)
    np.add.at(g, f[:, 2], np.cross(a, b) / 6.0)
    return g


rng = np.random.default_rng(1)
x, f = icosphere(2, 0.5)
x = x + rng.normal(0, 0.01, x.shape)          # perturb so nothing is symmetric
V = volume(x, f)
print(f"icosphere r=0.5: verts={len(x)} faces={len(f)} V={V:.5f} (4/3 pi r^3 = {4/3*np.pi*0.5**3:.5f})")

# 1) gradient vs finite differences, and exact affinity in a single vertex
g = dvolume(x, f)
i, h = 7, 1e-6
fd = np.zeros(3)
for k in range(3):
    xp, xm = x.copy(), x.copy()
    xp[i, k] += h
    xm[i, k] -= h
    fd[k] = (volume(xp, f) - volume(xm, f)) / (2 * h)
print("dV/dx_i analytic :", g[i], "\n          FD     :", fd, "\n   max abs err   :", np.abs(g[i] - fd).max())

H = np.zeros((3, 3))
h2 = 1e-3
for k in range(3):
    for l in range(3):
        def Vs(sk, sl):
            xx = x.copy()
            xx[i, k] += sk * h2
            xx[i, l] += sl * h2
            return volume(xx, f)
        H[k, l] = (Vs(1, 1) - Vs(1, -1) - Vs(-1, 1) + Vs(-1, -1)) / (4 * h2 * h2)
print("FD Hessian block d2V/dx_i2 (should be ~0):\n", np.round(H, 8), "\n   max |H| =", np.abs(H).max())

# 2) gas energy gradient and Hessian block
nRT, patm = 2.0, 0.3
E = lambda xx: -nRT * np.log(volume(xx, f)) + patm * volume(xx, f)
p = nRT / V
force_i = (p - patm) * g[i]
fdE = np.zeros(3)
for k in range(3):
    xp, xm = x.copy(), x.copy()
    xp[i, k] += h
    xm[i, k] -= h
    fdE[k] = -(E(xp) - E(xm)) / (2 * h)
print("gas force on vertex i  analytic:", force_i, " FD:", fdE, " err:", np.abs(force_i - fdE).max())

Hfd = np.zeros((3, 3))
for k in range(3):
    for l in range(3):
        def Es(sk, sl):
            xx = x.copy()
            xx[i, k] += sk * h2
            xx[i, l] += sl * h2
            return E(xx)
        Hfd[k, l] = (Es(1, 1) - Es(1, -1) - Es(-1, 1) + Es(-1, -1)) / (4 * h2 * h2)
Han = (nRT / V ** 2) * np.outer(g[i], g[i])
print("gas Hessian block  analytic rank-1 PSD vs FD  max err:", np.abs(Han - Hfd).max(),
      "| eigenvalues(analytic):", np.round(np.linalg.eigvalsh(Han), 6))

# 3) orifice constants for air
gam, R = 1.4, 287.05
crit = (2 / (gam + 1)) ** (gam / (gam - 1))
choked = np.sqrt(gam / R) * (2 / (gam + 1)) ** ((gam + 1) / (2 * (gam - 1)))
print(f"critical pressure ratio p_b/p0 = {crit:.4f};  choked mdot = {choked:.4f} * Aeff * p0 / sqrt(T0)")

# 4) closed-end cylinder / sphere membrane tensions per unit length
p_, r_ = 1.0, 1.0
print(f"thin shell: sphere T = p r/2 = {p_*r_/2}, cylinder hoop T = p r = {p_*r_}, axial T = p r/2 = {p_*r_/2}")
print(f"airbeam: wrinkling M = pi p r^3 / 2 = {np.pi*p_*r_**3/2:.4f}, collapse M = pi p r^3 = {np.pi*p_*r_**3:.4f} (p=r=1)")
