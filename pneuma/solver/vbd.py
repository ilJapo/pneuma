"""``vbd-warp`` backend: Vertex Block Descent (Chen et al. 2024, arXiv:2403.06321) in Warp.

Per substep (backward Euler, PLAN §4.3):
  1. gas network advanced explicitly on the host (pumps/valves/leaks) with the last volumes
  2. predict y = x + h v + h^2 g ; x <- y
  3. K iterations: chamber volumes -> pressures (on device), then Gauss–Seidel over colours,
     each vertex takes one 3x3 Newton step on inertia + membrane + bending + stitches + gas + ground
  4. v = (x - x_prev)/h * exp(-air_damping h)

Same code on CPU and CUDA. On CUDA the iteration loop can be captured in a CUDA graph.
ASSUMPTIONS: Jacobi update of chamber pressure within an iteration (pressure refreshed once per
iteration, not per colour); no self-collision; ground is the only collider.
"""
from __future__ import annotations

import logging
import math
import time

import numpy as np
import warp as wp

from ..contracts import CHAMBER_COLUMNS, Controls, ReadBuffers, SolverConfig, StateSnapshot, StepStats
from ..errors import PneumaError
from ..gas import GasNetwork
from . import kernels_wp as K

log = logging.getLogger("pneuma.solver")


def pick_device(dev: str = "auto") -> str:
    wp.init()
    if dev == "auto":
        return "cuda:0" if wp.is_cuda_available() else "cpu"
    return dev


class VbdBackend:
    name = "vbd-warp"

    def __init__(self, model=None, cfg: SolverConfig | None = None):
        self.cfg = cfg or SolverConfig()
        self.device = None
        self.model = None
        self._graph = None
        if model is not None:
            self.load(model, self.cfg)

    # ------------------------------------------------------------------ C4 API
    def capabilities(self):
        return {"device": self.device, "hessian": True, "self_collision": False,
                "graph_capture": self.device is not None and self.device.startswith("cuda")}

    def load(self, model, cfg: SolverConfig | None = None):
        if cfg is not None:
            self.cfg = cfg
        self.model = model
        self.device = pick_device(self.cfg.device)
        d = self.device
        arr = lambda a, dt: wp.array(np.ascontiguousarray(a), dtype=dt, device=d)
        m = model
        self.N, self.F = m.n_vertices, m.n_faces
        self.C = len(m.chamber_names)
        self.x = arr(m.x0, wp.vec3)
        self.v = wp.zeros(self.N, dtype=wp.vec3, device=d)
        self.x_prev = wp.zeros_like(self.x)
        self.y = wp.zeros_like(self.x)
        self.pin_pos = arr(m.x0, wp.vec3)
        self.mass = arr(m.mass, float)
        self.pinned = arr(m.pinned.astype(np.int32), wp.int32)
        self.faces = arr(m.faces, wp.vec3i)
        self.face_fabric = arr(m.face_fabric, wp.int32)
        self.dminv = arr(m.face_dminv, wp.mat22)
        self.area0 = arr(m.face_area0, float)
        self.face_ch = arr(m.face_ch, wp.vec2i)
        self.face_sign = arr(m.face_sign, wp.vec2)
        self.fabric_k = arr(m.fabric_k, wp.vec4)
        self.fabric_scale_np = np.ones(len(m.fabric_names), np.float32)
        self.fabric_scale = arr(self.fabric_scale_np, float)
        H = m.hinge_idx if len(m.hinge_idx) else np.zeros((1, 4), np.int32)
        self.hinges = arr(H, wp.vec4i)
        self.hinge_k = arr(m.hinge_k if len(m.hinge_k) else np.zeros(1, np.float32), float)
        self.hinge_rest = arr(m.hinge_rest if len(m.hinge_rest) else np.zeros(1, np.float32), float)
        S = m.stitch_idx if len(m.stitch_idx) else np.zeros((1, 4), np.int32)
        self.stitches = arr(S, wp.vec4i)
        self.stitch_w = arr(m.stitch_w if len(m.stitch_w) else np.zeros((1, 3), np.float32), wp.vec3)
        self.stitch_k = arr(m.stitch_k if len(m.stitch_k) else np.zeros(1, np.float32), float)
        self.csr = [arr(a, wp.int32) for a in (m.vf_ptr, m.vf_face, m.vf_loc, m.vh_ptr, m.vh_hinge,
                                               m.vh_loc, m.vs_ptr, m.vs_stitch, m.vs_loc)]
        # make sure empty CSR payloads are valid arrays
        self.csr = [c if c.shape[0] else wp.zeros(1, dtype=wp.int32, device=d) for c in self.csr]
        # Warp's CPU backend runs a launch serially, so on CPU one launch over all vertices in colour
        # order is an exact Gauss-Seidel sweep and saves (colours-1) launches per iteration.
        if d == "cpu":
            self.groups = [arr(np.concatenate(m.color_groups), wp.int32)]
        else:
            self.groups = [arr(g, wp.int32) for g in m.color_groups]
        self.gas = GasNetwork(model)
        Cn = max(self.C, 1)
        self.n_dev = wp.zeros(Cn, dtype=wp.float64, device=d)
        self.T_dev = arr(np.resize(self.gas.T, Cn) if self.C else np.full(1, 293.15), wp.float64)
        self.V_dev = wp.zeros(Cn, dtype=wp.float64, device=d)
        self.p_gauge = wp.zeros(Cn, dtype=float, device=d)
        self.dp = wp.zeros(Cn, dtype=float, device=d)
        self.ch_area = wp.zeros(Cn, dtype=float, device=d)
        self.dx = wp.zeros(self.N, dtype=float, device=d)
        self.strain = wp.zeros(self.F, dtype=float, device=d)
        self.tension = wp.zeros(self.F, dtype=wp.vec2, device=d)
        self.tension_ww = wp.zeros(self.F, dtype=wp.vec2, device=d)
        self.sim_time = 0.0
        self._graph = None
        self._graph_key = None
        self.controls = Controls()
        self._upload_gas()
        self._volumes()

    def reset(self, snapshot: StateSnapshot | None = None):
        """Back to the compiled initial state, or to ``snapshot`` (from :meth:`snapshot`)."""
        if snapshot is None:
            wp.copy(self.x, self.pin_pos)
            self.v.zero_()
            self.gas.reset()
            self.sim_time = 0.0
        else:
            if snapshot.positions.shape != (self.N, 3) or snapshot.velocities.shape != (self.N, 3):
                raise PneumaError("E-SOLV-0002", f"snapshot is for {snapshot.positions.shape[0]} vertices, model has {self.N}")
            if self.C and (snapshot.chamber_n is None or len(snapshot.chamber_n) != self.C):
                raise PneumaError("E-SOLV-0002", f"snapshot needs chamber_n for {self.C} chambers")
            self.x.assign(np.ascontiguousarray(snapshot.positions, np.float32))
            self.v.assign(np.ascontiguousarray(snapshot.velocities, np.float32))
            self.gas.n = np.array(snapshot.chamber_n, np.float64) if self.C else self.gas.n
            self.gas.mdot[:] = 0
            self.sim_time = float(snapshot.sim_time)
        self._upload_gas()
        self._volumes()

    def snapshot(self) -> StateSnapshot:
        """Copy of everything needed to resume: positions, velocities, time and the gas amount per chamber.
        Controls are not part of it (the session owns them); volumes and pressures follow from geometry."""
        return StateSnapshot(self.x.numpy().copy(), self.v.numpy().copy(), float(self.sim_time),
                             self.gas.n.copy() if self.C else None)

    def set_controls(self, c: Controls | dict):
        if isinstance(c, dict):
            c = Controls(values=dict(c))
        self.controls.values.update(c.values)
        if c.pin_targets is not None:
            self.pin_pos.assign(np.asarray(c.pin_targets, np.float32))
        self.gas.controls = self.controls.values
        changed = False
        for i, n in enumerate(self.model.fabric_names):
            s = float(self.controls.values.get(f"fabric.{n}.stiff", 1.0))
            if s != self.fabric_scale_np[i]:
                self.fabric_scale_np[i] = s
                changed = True
        if changed:
            self.fabric_scale.assign(self.fabric_scale_np)

    # ------------------------------------------------------------------ internals
    def _upload_gas(self):
        if self.C:
            self.n_dev.assign(self.gas.n)

    def _volumes(self):
        if not self.C:
            return np.zeros(0)
        self.V_dev.zero_()
        self.ch_area.zero_()
        wp.launch(K.chamber_volume, self.F, inputs=[self.x, self.faces, self.face_ch, self.face_sign, self.V_dev,
                                                     self.ch_area], device=self.device)
        V = self.V_dev.numpy()[: self.C]
        self.gas.V = V
        return V

    def _iterations(self, h, iters):
        m = self.model
        cfg = self.cfg
        gas_on = 1 if self.C else 0
        for _ in range(iters):
            if gas_on:
                self.V_dev.zero_()
                self.ch_area.zero_()
                wp.launch(K.chamber_volume, self.F,
                          inputs=[self.x, self.faces, self.face_ch, self.face_sign, self.V_dev, self.ch_area],
                          device=self.device)
                wp.launch(K.chamber_pressure, self.C,
                          inputs=[self.n_dev, self.T_dev, self.V_dev, float(m.p_atm), self.p_gauge, self.dp],
                          device=self.device)
            for g in self.groups:
                wp.launch(K.vbd_color, g.shape[0], inputs=[
                    g, self.x, self.x_prev, self.y, self.mass, self.pinned,
                    self.faces, self.face_fabric, self.dminv, self.area0, self.face_ch, self.face_sign,
                    self.fabric_k, self.fabric_scale,
                    self.hinges, self.hinge_k, self.hinge_rest,
                    self.stitches, self.stitch_w, self.stitch_k, *self.csr,
                    self.p_gauge, self.dp, self.ch_area, cfg.gas_alpha,
                    1.0 / (h * h), cfg.rayleigh_beta / h, int(m.ground), float(m.ground_y), cfg.contact_k,
                    float(m.friction), cfg.max_step, h, gas_on, self.dx], device=self.device)

    def _substep(self, h, iters):
        m = self.model
        wp.launch(K.predict, self.N, inputs=[self.x, self.v, self.x_prev, self.y, self.pinned, self.pin_pos,
                                              wp.vec3(*m.gravity), h], device=self.device)
        self._iterations(h, iters)
        wp.launch(K.update_velocity, self.N, inputs=[self.x, self.x_prev, self.v, 1.0 / h,
                                                      math.exp(-self.cfg.air_damping * h)], device=self.device)

    def _frame(self, h, iters, substeps):
        """All substeps of one step() call. On CUDA the whole frame is one CUDA graph (captured once
        per (h, iters, substeps, cfg)); the host only syncs once per frame for the chamber volumes."""
        cfg = self.cfg
        if not (cfg.use_cuda_graph and self.device.startswith("cuda")):
            for _ in range(substeps):
                self._substep(h, iters)
            return
        key = (h, iters, substeps, cfg.gas_alpha, cfg.rayleigh_beta, cfg.air_damping, cfg.contact_k, cfg.max_step)
        if self._graph is None or self._graph_key != key:
            try:
                with wp.ScopedCapture(device=self.device) as cap:
                    for _ in range(substeps):
                        self._substep(h, iters)
                self._graph, self._graph_key = cap.graph, key
            except Exception as exc:  # pragma: no cover - GPU only
                log.warning("CUDA graph capture failed (%s); running without graphs", exc)
                cfg.use_cuda_graph = False
                for _ in range(substeps):
                    self._substep(h, iters)
                return
        wp.capture_launch(self._graph)

    def step(self, dt: float | None = None, substeps: int | None = None, iterations: int | None = None) -> StepStats:
        """Advance by ``dt`` seconds split into ``substeps`` (CONTRACTS C4 / Q9).

        The gas network (pumps/valves/leaks) is advanced once per call, explicitly, with the volumes
        at the start of the call; within the call each chamber keeps its amount of gas and its
        pressure follows the volume at every iteration. ASSUMPTION: fine at 60 Hz calls because every
        transfer is clamped to the equalising amount; call step() with a smaller dt for fast valves."""
        tier = self.cfg.tier
        substeps = substeps or tier.substeps
        dt = dt if dt is not None else self.cfg.dt * substeps
        iters = iterations or tier.iterations
        h = dt / substeps
        t0 = time.perf_counter()
        if self.C:
            self.gas.advance(dt, self.gas.V)
            self._upload_gas()
        self._frame(h, iters, substeps)
        self._volumes()          # single host sync per frame: V feeds the host-side gas network
        self.sim_time += dt
        wall = (time.perf_counter() - t0) * 1e3
        res = float(self.dx.numpy().max()) if self.N else 0.0
        return StepStats(sim_time=self.sim_time, wall_ms=wall, iterations=iters * substeps, residual=res,
                         max_strain=float("nan"))

    def solve_equilibrium(self, tol: float = 1e-5, max_iters: int = 4000, h: float = 1 / 100,
                          iterations: int = 20, check_every: int = 10) -> StepStats:
        """Quasi-static equilibrium by heavily damped pseudo-dynamics (kinetic-energy style).

        Stops when the max vertex displacement per substep is below ``tol`` [m]."""
        saved = self.cfg.air_damping
        self.cfg.air_damping = max(saved, 20.0)
        t0 = time.perf_counter()
        it = 0
        res = float("inf")
        try:
            while it < max_iters:
                for _ in range(check_every):
                    if self.C:
                        self.gas.advance(h, self.gas.V)
                        self._upload_gas()
                    self._substep(h, iterations)
                    self._volumes()
                    it += 1
                xv = self.v.numpy()
                res = float(np.abs(xv).max() * h) if self.N else 0.0
                if res < tol:
                    break
        finally:
            self.cfg.air_damping = saved
        self.v.zero_()
        return StepStats(sim_time=self.sim_time, wall_ms=(time.perf_counter() - t0) * 1e3,
                         iterations=it * iterations, residual=res, max_strain=float("nan"))

    def read(self, out: ReadBuffers | None = None) -> ReadBuffers:
        if out is None:
            out = ReadBuffers(positions=np.zeros((self.N, 3), np.float32),
                              face_strain=np.zeros(self.F, np.float32),
                              face_tension=np.zeros((self.F, 2), np.float32),
                              chambers=np.zeros((self.C, len(CHAMBER_COLUMNS))))
        for name, want in (("positions", (self.N, 3)), ("velocities", (self.N, 3)), ("face_strain", (self.F,)),
                           ("face_tension", (self.F, 2)), ("chambers", (self.C, len(CHAMBER_COLUMNS)))):
            buf = getattr(out, name)
            if buf is not None and buf.shape != want and not (name == "chambers" and self.C == 0):
                raise PneumaError("E-SOLV-0002", f"read buffer {name} has shape {buf.shape}, expected {want}")
        out.positions[:] = self.x.numpy()
        if out.velocities is not None:
            out.velocities[:] = self.v.numpy()
        if out.face_strain is not None or out.face_tension is not None:
            wp.launch(K.face_stress, self.F, inputs=[self.x, self.faces, self.face_fabric, self.dminv,
                                                      self.fabric_k, self.fabric_scale, self.strain,
                                                      self.tension, self.tension_ww], device=self.device)
            if out.face_strain is not None:
                out.face_strain[:] = self.strain.numpy()
            if out.face_tension is not None:
                out.face_tension[:] = self.tension.numpy()
        if out.chambers is not None and self.C:
            g = self.gas
            out.chambers[:, 0] = g.p_gauge()
            out.chambers[:, 1] = g.V
            out.chambers[:, 2] = g.n
            out.chambers[:, 3] = g.T
            out.chambers[:, 4] = g.mdot
        return out

    def warp_weft_tension(self) -> np.ndarray:
        """(F,2) tension along warp and weft [N/m] (2nd Piola–Kirchhoff, small-strain ~ Cauchy)."""
        wp.launch(K.face_stress, self.F, inputs=[self.x, self.faces, self.face_fabric, self.dminv,
                                                  self.fabric_k, self.fabric_scale, self.strain,
                                                  self.tension, self.tension_ww], device=self.device)
        return self.tension_ww.numpy()

    def elastic_forces(self, x=None):
        """Diagnostics: per-vertex elastic force (N,3), Hessian blocks (N,3,3), dV/dx of first chamber."""
        if x is not None:
            self.x.assign(np.asarray(x, np.float32))
        fo = wp.zeros(self.N, dtype=wp.vec3, device=self.device)
        Ho = wp.zeros(self.N, dtype=wp.mat33, device=self.device)
        go = wp.zeros(self.N, dtype=wp.vec3, device=self.device)
        wp.launch(K.elastic_forces, self.N, inputs=[
            self.x, self.faces, self.face_fabric, self.dminv, self.area0, self.face_ch, self.face_sign,
            self.fabric_k, self.fabric_scale, self.hinges, self.hinge_k, self.hinge_rest,
            self.stitches, self.stitch_w, self.stitch_k, *self.csr, fo, Ho, go], device=self.device)
        return fo.numpy(), Ho.numpy(), go.numpy()

    def telemetry(self) -> dict:
        out = {}
        g = self.gas
        p = g.p_gauge()
        for i, n in enumerate(g.names):
            out[f"chamber.{n}.p"] = float(p[i])
            out[f"chamber.{n}.V"] = float(g.V[i])
            out[f"chamber.{n}.n"] = float(g.n[i])
            out[f"chamber.{n}.T"] = float(g.T[i])
            out[f"chamber.{n}.mdot"] = float(g.mdot[i])
        return out

    def close(self):
        self._graph = None
