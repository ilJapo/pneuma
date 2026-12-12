"""Shared contracts (subset of CONTRACTS.md v0.1-draft needed by the phase-1 core). numpy-only.

Only what the simulation core uses today lives here; the rest of CONTRACTS.md (PSP, Session
commands, golden registry) is still owned by A00 and not implemented yet.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np

VERSION = "0.1-draft"

# Physical constants (CONTRACTS C1)
R_GAS = 8.314462618          # J/(mol K)
M_AIR = 0.0289647            # kg/mol
P_ATM = 101325.0             # Pa
GAMMA_AIR = 1.4

# Columns of ReadBuffers.chambers (proposal Q9)
CHAMBER_COLUMNS = ("p_gauge", "V", "n", "T", "mdot")


@dataclass(frozen=True)
class Tier:
    """Quality tier (C8). Values are starting points from PLAN §4.6, to be re-measured."""
    name: Literal["draft", "interactive", "reference"]
    target_fps: float
    max_vertices: int
    substeps: int
    iterations: int
    tol: float | None
    ring_segments: int
    edge_length_scale: float
    optimizer: str = "vbd"
    aero: str = "off"
    gas: str = "isothermal"
    self_collision: bool = False


TIERS = {
    "draft": Tier("draft", 60, 5_000, 2, 8, None, 8, 1.5),
    "interactive": Tier("interactive", 30, 20_000, 5, 15, None, 12, 1.0),
    "reference": Tier("reference", 0, 200_000, 10, 60, 1e-6, 24, 0.6),
}


@dataclass
class SolverConfig:
    tier: Tier = field(default_factory=lambda: TIERS["interactive"])
    dt: float = 1.0 / 300.0          # substep length used when step() is called with substeps=None
    seed: int = 0
    device: str = "auto"             # "auto" | "cpu" | "cuda" | "cuda:0"
    backend: str = "vbd-warp"
    # Efficiency knobs (ASSUMPTION: defaults chosen for stability, not calibrated)
    rayleigh_beta: float = 0.002     # stiffness-proportional damping [s]
    air_damping: float = 0.5         # mass-proportional damping [1/s]
    contact_k: float = 2.0e4         # ground penalty stiffness [N/m]
    max_step: float = 0.02           # max vertex move per VBD update [m]
    gas_alpha: float = 0.5           # coherent-mode gas stiffness in the local Hessian (see kernels_wp)
    use_cuda_graph: bool = True      # only on CUDA; falls back silently if capture fails


@dataclass
class StepStats:
    sim_time: float
    wall_ms: float
    iterations: int
    residual: float
    max_strain: float
    volume_error: dict = field(default_factory=dict)


@dataclass
class StateSnapshot:
    """Restorable state of a backend, solver frame (Q11; same fields as ``contracts_v1.StateSnapshot``)."""
    positions: np.ndarray                      # (N,3) f32
    velocities: np.ndarray                     # (N,3) f32
    sim_time: float = 0.0
    chamber_n: np.ndarray | None = None        # (C,) f64 moles of gas per chamber
    extra: dict = field(default_factory=dict)


@dataclass
class Controls:
    """Controls (proposal Q5): dotted C6 names -> float. Latest wins."""
    values: dict = field(default_factory=dict)
    pin_targets: np.ndarray | None = None


@dataclass
class ReadBuffers:
    positions: np.ndarray                      # (N,3) f32, Y-up
    velocities: np.ndarray | None = None
    face_strain: np.ndarray | None = None      # (F,) max principal stretch, >=1 = elongation
    face_tension: np.ndarray | None = None     # (F,2) principal tensions N/m
    chambers: np.ndarray | None = None         # (C, len(CHAMBER_COLUMNS)) f64
