"""Axis conversion between Design (Z-up) and solver (Y-up), CONTRACTS C1. numpy-only."""
import numpy as np


def to_solver(v):
    v = np.asarray(v, dtype=np.float64)
    return np.stack([v[..., 0], v[..., 2], -v[..., 1]], axis=-1)


def from_solver(v):
    v = np.asarray(v, dtype=np.float64)
    return np.stack([v[..., 0], -v[..., 2], v[..., 1]], axis=-1)


# --- Additions by A00 (contracts_v1): matrices and homogeneous transforms -------------------------
#
# ``to_solver``/``from_solver`` above keep their original behaviour (float64 output, any array-like of
# shape (..., 3)): the simulation core and the UI bridge depend on it. The conversion is the proper
# rotation of -90 degrees about X (det = +1):  to_solver(x, y, z) = (x, z, -y).

#: Rotation taking Z-up coordinates to Y-up coordinates (rows: new x, new y, new z).
R_TO_SOLVER = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]])
R_FROM_SOLVER = R_TO_SOLVER.T.copy()


def mat_to_solver(m):
    """Transform 3x3 matrices ``(..., 3, 3)`` (rotation, tensor) from Z-up to Y-up: ``R M R^T``."""
    m = np.asarray(m, dtype=np.float64)
    if m.shape[-2:] != (3, 3):
        raise ValueError(f"expected (..., 3, 3), got {m.shape}")
    return R_TO_SOLVER @ m @ R_TO_SOLVER.T


def mat_from_solver(m):
    """Inverse of :func:`mat_to_solver`."""
    m = np.asarray(m, dtype=np.float64)
    if m.shape[-2:] != (3, 3):
        raise ValueError(f"expected (..., 3, 3), got {m.shape}")
    return R_FROM_SOLVER @ m @ R_FROM_SOLVER.T


def transform_to_solver(t):
    """Transform a 4x4 homogeneous matrix (Z-up) into the solver frame (Y-up)."""
    t = np.asarray(t, dtype=np.float64)
    if t.shape != (4, 4):
        raise ValueError(f"expected (4, 4), got {t.shape}")
    out = np.eye(4)
    out[:3, :3] = mat_to_solver(t[:3, :3])
    out[:3, 3] = R_TO_SOLVER @ t[:3, 3]
    return out
