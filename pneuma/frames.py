"""Axis conversion at the boundaries only (CONTRACTS C1).

Design and Blender are **Z-up**, right-handed. The solver is **Y-up** (nedo hard-codes gravity on Y).
The conversion is a proper rotation of -90 degrees about X (det = +1)::

    to_solver(v)   = (x,  z, -y)
    from_solver(v) = (x, -z,  y)

Vectors/points use these directly; 3x3 matrices (rotations, inertia, stress) transform as
``R M R^T``. Everything here is numpy-only.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import overload

import numpy as np

#: Rotation taking Z-up coordinates to Y-up coordinates (rows: new x, new y, new z).
R_TO_SOLVER = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]])
R_FROM_SOLVER = R_TO_SOLVER.T.copy()


@overload
def to_solver(v: np.ndarray) -> np.ndarray: ...
@overload
def to_solver(v: Sequence[float]) -> tuple[float, float, float]: ...
def to_solver(v):  # type: ignore[no-untyped-def]
    """Z-up -> Y-up. Accepts a 3-sequence (returns a tuple) or an ndarray ``(..., 3)`` (same dtype)."""
    if isinstance(v, np.ndarray):
        _check_last3(v)
        return np.stack((v[..., 0], v[..., 2], -v[..., 1]), axis=-1)
    x, y, z = _as3(v)
    return (x, z, -y)


@overload
def from_solver(v: np.ndarray) -> np.ndarray: ...
@overload
def from_solver(v: Sequence[float]) -> tuple[float, float, float]: ...
def from_solver(v):  # type: ignore[no-untyped-def]
    """Y-up -> Z-up (inverse of :func:`to_solver`)."""
    if isinstance(v, np.ndarray):
        _check_last3(v)
        return np.stack((v[..., 0], -v[..., 2], v[..., 1]), axis=-1)
    x, y, z = _as3(v)
    return (x, -z, y)


def mat_to_solver(m: np.ndarray) -> np.ndarray:
    """Transform 3x3 matrices ``(..., 3, 3)`` (rotation, tensor) from Z-up to Y-up: ``R M R^T``."""
    m = np.asarray(m)
    if m.shape[-2:] != (3, 3):
        raise ValueError(f"expected (..., 3, 3), got {m.shape}")
    return R_TO_SOLVER @ m @ R_TO_SOLVER.T


def mat_from_solver(m: np.ndarray) -> np.ndarray:
    """Inverse of :func:`mat_to_solver`."""
    m = np.asarray(m)
    if m.shape[-2:] != (3, 3):
        raise ValueError(f"expected (..., 3, 3), got {m.shape}")
    return R_FROM_SOLVER @ m @ R_FROM_SOLVER.T


def transform_to_solver(t: np.ndarray) -> np.ndarray:
    """Transform a 4x4 homogeneous matrix (Z-up) into the solver frame (Y-up)."""
    t = np.asarray(t, dtype=float)
    if t.shape != (4, 4):
        raise ValueError(f"expected (4, 4), got {t.shape}")
    out = np.eye(4)
    out[:3, :3] = mat_to_solver(t[:3, :3])
    out[:3, 3] = R_TO_SOLVER @ t[:3, 3]
    return out


def _as3(v: Sequence[float]) -> tuple[float, float, float]:
    if len(v) != 3:
        raise ValueError(f"expected 3 components, got {len(v)}")
    return (v[0], v[1], v[2])


def _check_last3(v: np.ndarray) -> None:
    if v.ndim < 1 or v.shape[-1] != 3:
        raise ValueError(f"expected last dimension 3, got shape {v.shape}")
