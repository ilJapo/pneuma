"""float64 NumPy reference of every energy used by the VBD kernels.

Used by tests (finite differences, gradient parity with the Warp kernels) and as documentation of
the exact formulas. Not used in the hot loop.

Energies (solver space, SI):
- membrane (orthotropic St.Venant–Kirchhoff, no Poisson coupling, per face):
      W = A0 * ( 1/2 kw' E11^2 + 1/2 kf' E22^2 + 2 ks E12^2 ),  E = 1/2 (F^T F - I)
  with F = [x1-x0, x2-x0] Dm^-1 (3x2) in a rest frame whose first axis is the warp direction,
  kw' = kw * buckling_ratio when E11 < 0 (same for kf'). ks = k/2 gives an isotropic, Poisson-0 film.
- hinge bending: 1/2 k_h (theta - theta0)^2,  k_h = bend * 3 l0^2 / (A1 + A2) (discrete shells weight)
- stitch: 1/2 k |x_i - (x_j + r (x_k - x_j))|^2
- gas (isothermal, per chamber): -n R T ln V + p_atm V  =>  force p_gauge * dV/dx
"""
from __future__ import annotations

import numpy as np

from ..contracts import R_GAS


def membrane_energy(model, x, fabric_scale=None):
    x = np.asarray(x, np.float64)
    F = model.faces
    Dinv = model.face_dminv.astype(np.float64)
    e1 = x[F[:, 1]] - x[F[:, 0]]
    e2 = x[F[:, 2]] - x[F[:, 0]]
    F1 = e1 * Dinv[:, 0, 0, None] + e2 * Dinv[:, 1, 0, None]
    F2 = e1 * Dinv[:, 0, 1, None] + e2 * Dinv[:, 1, 1, None]
    E11 = 0.5 * (np.einsum("ij,ij->i", F1, F1) - 1)
    E22 = 0.5 * (np.einsum("ij,ij->i", F2, F2) - 1)
    E12 = 0.5 * np.einsum("ij,ij->i", F1, F2)
    k = model.fabric_k.astype(np.float64)[model.face_fabric]
    s = 1.0 if fabric_scale is None else np.asarray(fabric_scale)[model.face_fabric]
    kw = k[:, 0] * s * np.where(E11 < 0, k[:, 3], 1.0)
    kf = k[:, 1] * s * np.where(E22 < 0, k[:, 3], 1.0)
    ks = k[:, 2] * s
    W = model.face_area0 * (0.5 * kw * E11**2 + 0.5 * kf * E22**2 + 2 * ks * E12**2)
    return W.sum()


def hinge_theta(x0, x1, x2, x3):
    e = x3 - x2
    n1 = np.cross(x2 - x0, x3 - x0)
    n2 = np.cross(x3 - x1, x2 - x1)
    n1h = n1 / np.linalg.norm(n1, axis=-1, keepdims=True)
    n2h = n2 / np.linalg.norm(n2, axis=-1, keepdims=True)
    eh = e / np.linalg.norm(e, axis=-1, keepdims=True)
    return np.arctan2(np.einsum("...i,...i", np.cross(n1h, n2h), eh), np.einsum("...i,...i", n1h, n2h))


def hinge_energy(model, x):
    if not len(model.hinge_idx):
        return 0.0
    x = np.asarray(x, np.float64)
    h = model.hinge_idx
    th = hinge_theta(x[h[:, 0]], x[h[:, 1]], x[h[:, 2]], x[h[:, 3]])
    d = np.angle(np.exp(1j * (th - model.hinge_rest)))
    return 0.5 * (model.hinge_k * d * d).sum()


def stitch_energy(model, x):
    if not len(model.stitch_idx):
        return 0.0
    x = np.asarray(x, np.float64)
    i, j, k = model.stitch_idx.T
    r = model.stitch_r[:, None].astype(np.float64)
    d = x[i] - (x[j] + r * (x[k] - x[j]))
    return 0.5 * (model.stitch_k * np.einsum("ij,ij->i", d, d)).sum()


def gas_energy(model, x, n_mol):
    V = model.chamber_volumes(x)
    return float((-np.asarray(n_mol) * R_GAS * model.chamber_T * np.log(V) + model.p_atm * V).sum())


def elastic_energy(model, x, n_mol=None):
    E = membrane_energy(model, x) + hinge_energy(model, x) + stitch_energy(model, x)
    if n_mol is not None:
        E += gas_energy(model, x, n_mol)
    return E


def fd_gradient(fun, x, idx, eps=1e-6):
    """Central finite-difference gradient of scalar fun(x) w.r.t. the vertices in idx -> (len(idx),3)."""
    x = np.asarray(x, np.float64).copy()
    g = np.zeros((len(idx), 3))
    for a, i in enumerate(idx):
        for d in range(3):
            old = x[i, d]
            x[i, d] = old + eps
            ep = fun(x)
            x[i, d] = old - eps
            em = fun(x)
            x[i, d] = old
            g[a, d] = (ep - em) / (2 * eps)
    return g
