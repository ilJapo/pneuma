"""FakeBackend: a deterministic stand-in solver for developing UI, app and tests (A00.6).

It contains **no physics of fabric**. What it does:

* Each chamber's vertices are scaled about the chamber's initial centroid; the scale relaxes to a
  target with a first-order filter (time constant :data:`TAU`).
* Gas telemetry follows the ideal gas law with the volume taken from the current geometry
  (``V = sum sign * V_face`` over the chamber-face incidence): ``p_abs = n R T / V``. The number
  of moles relaxes with the same filter so that, at rest, ``p_gauge`` reaches the target.
* ``face_strain`` is the true geometric linear stretch ``sqrt(area / area0)``; tensions are zero.

The pressure-to-scale law (:data:`SCALE_PER_PA`) is **cosmetic and not physical**.
Only ``chamber.<name>.target`` (Pa gauge) is acted upon; other C6 names are accepted and ignored.
Vertices shared by several chambers move by the average of their chambers' displacements.
"""

from __future__ import annotations

import math
import re
import threading
import time

import numpy as np

from pneuma.contracts_v1 import (
    CHAMBER_COLUMNS,
    M_AIR,
    R_GAS,
    Caps,
    Controls,
    ReadBuffers,
    SimModel,
    SolverConfig,
    StateSnapshot,
    StepStats,
)
from pneuma.errors import PneumaError, get_logger

log = get_logger("solver.fake")

#: First-order filter time constant, s (A00.6).
TAU = 0.3
#: Cosmetic map pressure -> target scale: ``s* = 1 + SCALE_PER_PA * p_gauge_target`` (NOT physical).
SCALE_PER_PA = 0.5 / 101_325.0
SCALE_RANGE = (0.5, 2.0)

_TARGET_RE = re.compile(r"^chamber\.([^.]+)\.target$")
_NAME_RE = re.compile(r"^[a-z0-9_]+(\.[a-z0-9_\-]+)+$")


class FakeBackend:
    """Implements :class:`pneuma.contracts_v1.SolverBackend` with no external dependencies."""

    name = "fake"

    def __init__(self) -> None:
        self._model: SimModel | None = None
        self._cfg = SolverConfig()
        self._lock = threading.Lock()
        self._controls = Controls()
        self._warned: set[str] = set()

    # -- lifecycle ---------------------------------------------------------------------------
    def capabilities(self) -> Caps:
        return Caps(name=self.name, device="cpu", max_vertices=10_000_000, features=("fake",))

    def load(self, model: SimModel, cfg: SolverConfig) -> None:
        issues = model.check_shapes()
        if issues:
            raise PneumaError("E-MESH-0403", field="simmodel", detail="; ".join(i.message for i in issues[:3]))
        self._model, self._cfg = model, cfg
        c = model.n_chambers
        self._x_ref = model.x0.astype(np.float32, copy=True)
        self._chamber_verts: list[np.ndarray] = []
        for ci in range(c):
            faces = model.faces[model.ch_face[model.ch_id == ci]]
            self._chamber_verts.append(np.unique(faces))
        self._centre = np.zeros((c, 3), np.float64)
        for ci, verts in enumerate(self._chamber_verts):
            if verts.size:
                self._centre[ci] = self._x_ref[verts].astype(np.float64).mean(axis=0)
        self._count = np.zeros(model.n_vertices, np.float64)
        for verts in self._chamber_verts:
            self._count[verts] += 1.0
        self._pos = np.zeros_like(self._x_ref)
        self._vel = np.zeros_like(self._x_ref)
        self._strain = np.ones(model.n_faces, np.float32)
        self._tension = np.zeros((model.n_faces, 2), np.float32)
        self._chambers = np.zeros((c, len(CHAMBER_COLUMNS)), np.float64)
        self._v0 = self._chamber_volumes(self._x_ref)
        self._closed = False
        with self._lock:
            self._controls = Controls()
        self.reset()

    def reset(self, snapshot: StateSnapshot | None = None) -> None:
        m = self._need_model()
        self._scale = np.ones(m.n_chambers, np.float64)
        self._n = np.array(m.chambers.n_mol, np.float64, copy=True)
        self._t = 0.0
        if snapshot is not None:
            scale = snapshot.extra.get("fake_scale")
            if scale is None or snapshot.chamber_n is None:
                raise PneumaError("E-SOLV-0002", field="snapshot", detail="not produced by FakeBackend.snapshot()")
            self._scale = np.array(scale, np.float64, copy=True)
            self._n = np.array(snapshot.chamber_n, np.float64, copy=True)
            self._t = float(snapshot.sim_time)
        with self._lock:
            self._controls = Controls()
        self._refresh(dt_total=0.0, n_before=self._n.copy())

    def snapshot(self) -> StateSnapshot:
        self._need_model()
        return StateSnapshot(
            self._pos.copy(), self._vel.copy(), self._t, self._n.copy(), {"fake_scale": self._scale.copy()}
        )

    def close(self) -> None:  # idempotent
        self._model = None
        self._closed = True

    # -- controls ----------------------------------------------------------------------------
    def set_controls(self, c: Controls) -> None:
        with self._lock:
            self._controls = self._controls.merged_with(c)

    # -- stepping ----------------------------------------------------------------------------
    def step(self, dt: float, substeps: int = 1) -> StepStats:
        t_start = time.perf_counter()
        m = self._need_model()
        if dt < 0 or substeps < 1:
            raise ValueError("dt must be >= 0 and substeps >= 1")
        with self._lock:
            controls = Controls(dict(self._controls.values), self._controls.pin_targets, self._controls.body_transforms)
        targets = self._targets(controls)
        n_before = self._n.copy()
        h = dt / substeps
        for _ in range(substeps):
            self._relax(targets, h)
        self._t += dt
        self._refresh(dt_total=dt, n_before=n_before, controls=controls)
        return self._stats(targets, (time.perf_counter() - t_start) * 1e3, substeps, residual=0.0)

    def solve_equilibrium(self, tol: float, max_iters: int) -> StepStats:
        t_start = time.perf_counter()
        m = self._need_model()
        with self._lock:
            controls = Controls(dict(self._controls.values), self._controls.pin_targets, self._controls.body_transforms)
        targets = self._targets(controls)
        residual, it = math.inf, 0
        while it < max_iters and residual > tol:
            s_old, n_old = self._scale.copy(), self._n.copy()
            n_before = self._n.copy()
            self._relax(targets, self._cfg.dt)
            self._t += self._cfg.dt
            residual = float(
                max(np.max(np.abs(self._scale - s_old), initial=0.0),
                    np.max(np.abs(self._n - n_old) / np.maximum(n_old, 1e-30), initial=0.0))  # fmt: skip
            )
            it += 1
        self._refresh(dt_total=self._cfg.dt, n_before=n_before if it else self._n.copy(), controls=controls)
        return self._stats(targets, (time.perf_counter() - t_start) * 1e3, it, residual=residual if it else 0.0)

    def read(self, out: ReadBuffers) -> None:
        m = self._need_model()
        _check(out.positions, (m.n_vertices, 3), "positions")
        np.copyto(out.positions, self._pos)
        if out.velocities is not None:
            _check(out.velocities, (m.n_vertices, 3), "velocities")
            np.copyto(out.velocities, self._vel)
        if out.face_strain is not None:
            _check(out.face_strain, (m.n_faces,), "face_strain")
            np.copyto(out.face_strain, self._strain)
        if out.face_tension is not None:
            _check(out.face_tension, (m.n_faces, 2), "face_tension")
            np.copyto(out.face_tension, self._tension)
        if out.chambers is not None:
            _check(out.chambers, (m.n_chambers, len(CHAMBER_COLUMNS)), "chambers")
            np.copyto(out.chambers, self._chambers)

    # -- internals ---------------------------------------------------------------------------
    def _need_model(self) -> SimModel:
        if self._model is None:
            raise PneumaError("E-SOLV-0001")
        return self._model

    def _targets(self, controls: Controls) -> np.ndarray:
        """Per-chamber gauge-pressure target, nan where none is set."""
        m = self._need_model()
        t = np.full(m.n_chambers, np.nan)
        index = {name: i for i, name in enumerate(m.chambers.names)}
        for key, value in controls.values.items():
            match = _TARGET_RE.match(key)
            if match:
                ci = index.get(match.group(1))
                if ci is None:
                    self._warn(key)
                else:
                    t[ci] = float(value)
            elif not _NAME_RE.match(key):
                self._warn(key)
        return t

    def _warn(self, key: str) -> None:
        if key not in self._warned:
            self._warned.add(key)
            log.warning("W-SOLV-0101: unknown control name %r ignored", key)

    def _relax(self, targets: np.ndarray, h: float) -> None:
        m = self._need_model()
        if h <= 0.0:
            return
        alpha = 1.0 - math.exp(-h / TAU)
        has = ~np.isnan(targets)
        if not has.any():
            return
        s_star = np.clip(1.0 + SCALE_PER_PA * targets[has], *SCALE_RANGE)
        v_star = self._v0[has] * s_star**3
        p_abs_star = m.chambers.p_atm[has] + targets[has]
        n_star = p_abs_star * v_star / (R_GAS * m.chambers.T_K[has])
        self._scale[has] += alpha * (s_star - self._scale[has])
        self._n[has] += alpha * (n_star - self._n[has])

    def _chamber_volumes(self, x: np.ndarray) -> np.ndarray:
        m = self._need_model() if self._model is not None else None
        assert m is not None
        tri = x[m.faces[m.ch_face]].astype(np.float64)  # (M,3,3)
        vol = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])) / 6.0
        return np.bincount(m.ch_id, weights=m.ch_sign * vol, minlength=m.n_chambers)

    def _refresh(self, dt_total: float, n_before: np.ndarray, controls: Controls | None = None) -> None:
        m = self._need_model()
        disp = np.zeros((m.n_vertices, 3), np.float64)
        for ci, verts in enumerate(self._chamber_verts):
            if verts.size:
                rel = self._x_ref[verts].astype(np.float64) - self._centre[ci]
                disp[verts] += (self._scale[ci] - 1.0) * rel
        moved = self._count > 0
        disp[moved] /= self._count[moved, None]
        np.copyto(self._pos, (self._x_ref + disp).astype(np.float32))
        if controls is not None and controls.pin_targets is not None and m.pinned.any():
            self._pos[m.pinned] = controls.pin_targets[m.pinned]
        vol = self._chamber_volumes(self._pos)
        p_abs = np.divide(self._n * R_GAS * m.chambers.T_K, vol, out=np.zeros_like(vol), where=vol > 0)
        self._chambers[:, 0] = p_abs - m.chambers.p_atm
        self._chambers[:, 1] = vol
        self._chambers[:, 2] = self._n
        self._chambers[:, 3] = m.chambers.T_K
        self._chambers[:, 4] = (self._n - n_before) / dt_total * M_AIR if dt_total > 0 else 0.0
        tri = self._pos[m.faces].astype(np.float64)
        area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
        np.copyto(self._strain, np.sqrt(area / np.maximum(m.face_area0, 1e-30)).astype(np.float32))

    def _stats(self, targets: np.ndarray, wall_ms: float, iterations: int, residual: float) -> StepStats:
        m = self._need_model()
        err: dict[str, float] = {}
        for ci, name in enumerate(m.chambers.names):
            v = self._chambers[ci, 1]
            p_abs = self._chambers[ci, 0] + m.chambers.p_atm[ci]
            p_goal = m.chambers.p_atm[ci] + targets[ci] if not math.isnan(targets[ci]) else p_abs
            v_eq = self._n[ci] * R_GAS * m.chambers.T_K[ci] / p_goal
            err[name] = float(abs(v - v_eq) / v_eq) if v_eq > 0 else 0.0
        max_strain = float(self._strain.max()) if self._strain.size else 1.0
        return StepStats(self._t, wall_ms, iterations, residual, max_strain, err)


def _check(buf: np.ndarray, shape: tuple[int, ...], field: str) -> None:
    if buf.shape != shape or buf.dtype != (np.float64 if field == "chambers" else np.float32):
        raise PneumaError("E-SOLV-0002", field=field, detail=f"expected {shape}, got {buf.shape} {buf.dtype}")
