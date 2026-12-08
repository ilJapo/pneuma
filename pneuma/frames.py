"""Axis conversion between Design (Z-up) and solver (Y-up), CONTRACTS C1. numpy-only."""
import numpy as np


def to_solver(v):
    v = np.asarray(v, dtype=np.float64)
    return np.stack([v[..., 0], v[..., 2], -v[..., 1]], axis=-1)


def from_solver(v):
    v = np.asarray(v, dtype=np.float64)
    return np.stack([v[..., 0], -v[..., 2], v[..., 1]], axis=-1)
