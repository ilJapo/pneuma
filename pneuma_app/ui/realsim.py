"""Real simulation for the UI: the ``pneuma`` core (``compile_design`` + ``vbd-warp`` solver).

Same interface as ``FakeSim`` (``lock``, ``running``, ``action``, ``latest``, ``start_thread``,
``stop_thread``) so the HTTP server does not care which one it drives.

Everything heavy runs in one worker thread, outside the lock:
- after every design edit (debounced) the UI document is translated (``bridge.to_core``) and compiled;
  the 3D view shows the compiled mesh at rest = the shape as designed;
- ``run``: dynamic inflation (pumps, valves, leaks, gravity, ground) one 1/60 s frame at a time,
  as fast as the machine allows. It does not need to be real time: the status bar shows sim time;
- ``inflate_all``: every chamber is held at its target pressure (ideal regulator: the gas amount is
  reset to p = target at the current volume between relaxation chunks) and the structure is relaxed
  to static equilibrium (damped pseudo-dynamics), with a progress value in [0, 1];
- edits that only touch the pneumatic network (targets, pumps, valves) are applied to the running
  simulation without a reset; geometry/material edits recompile and restart from the rest shape.
"""
from __future__ import annotations

import base64
import copy
import json
import logging
import math
import threading
import time
from typing import Any

import numpy as np

from .bridge import to_core
from .model import CommandStore

log = logging.getLogger("pneuma.ui.realsim")

FPS = 60.0
PUBLISH_HZ = 30.0           # max frames handed to the browser per wall second
DEBOUNCE_S = 0.25           # wait for edits to settle before recompiling
EQ_TOL = 2e-5               # m per substep: static equilibrium reached
EQ_MAX_SUBSTEPS = 4000
EQ_CHUNK = 40
GAS_SECTIONS = ("pumps", "valves", "leaks")


def _b64(a: np.ndarray) -> str:
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()


class RealSim:
    backend_name = "vbd-warp"

    def __init__(self, store: CommandStore, tier: str = "draft", device: str = "auto"):
        self.store = store
        self.lock = threading.RLock()
        self.tier = tier
        self.device_req = device
        self.mode = "idle"            # idle | run | equilibrium
        self._requests: list[str] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        # worker-owned state
        self.model = None
        self.backend = None
        self.trans = None
        self.model_rev = -1
        self._geo_key = None
        self._gas_key = None
        self._targets: dict[str, float] = {}
        self._vert_count = None
        self._entities: list[str] = []
        self._ent_of_vertex = np.zeros(0, np.uint16)
        self._topo_rev = -1
        self._frame: dict[str, Any] = self._empty_frame()
        self.status: dict[str, Any] = {"backend": self.backend_name, "device": None, "tier": tier,
                                       "phase": "starting", "progress": None, "message": ""}
        self._fps = 0.0
        self._ms = 0.0
        self._last_pub = 0.0
        self._t_eq0 = None

    # ------------------------------------------------------------------ public (HTTP thread)
    @property
    def running(self) -> bool:
        return self.mode != "idle"

    def start_thread(self, hz: float = 60.0) -> None:
        self._thread = threading.Thread(target=self._loop, name="pneuma-realsim", daemon=True)
        self._thread.start()

    def stop_thread(self) -> None:
        self._stop.set()

    def action(self, what: str, **kw) -> dict[str, Any]:
        with self.lock:
            if what == "run":
                self.mode = "run"
            elif what == "pause":
                self.mode = "idle"
            elif what in ("reset", "step"):
                self.mode = "idle"
                self._requests.append(what)
            elif what == "inflate_all":
                self.mode = "equilibrium"
                self._requests.append("equilibrium_start")
            elif what == "tier":
                tier = kw.get("tier")
                if tier not in ("draft", "interactive", "reference"):
                    raise ValueError(f"unknown tier {tier!r}")
                self.tier = tier
                self.status["tier"] = tier
                self._requests.append("recompile")
            else:
                raise ValueError(f"unknown sim action {what!r}")
            return {"running": self.running, "t": self._frame["telemetry"].get("sim.t", 0.0)}

    def latest(self) -> dict[str, Any]:
        return self._frame

    def info(self) -> dict[str, Any]:
        return dict(self.status)

    def notes(self) -> list[dict[str, Any]]:
        return list(self.trans.notes) if self.trans is not None else []

    # ------------------------------------------------------------------ worker
    def _set(self, phase: str, message: str = "", progress: float | None = None) -> None:
        self.status.update(phase=phase, message=message, progress=progress)

    def _loop(self) -> None:
        last_rev_seen, changed_at = -1, 0.0
        while not self._stop.is_set():
            try:
                with self.lock:
                    rev = self.store.rev
                    reqs, self._requests = self._requests, []
                    mode = self.mode
                if rev != last_rev_seen:
                    last_rev_seen, changed_at = rev, time.perf_counter()
                if "recompile" in reqs:
                    self.model_rev = -1
                    self._geo_key = None
                if rev != self.model_rev and time.perf_counter() - changed_at >= DEBOUNCE_S:
                    self._sync_design(rev)
                if self.model is None:
                    time.sleep(0.03)
                    continue
                if "reset" in reqs:
                    if self.backend is not None:
                        self.backend.reset()
                    self._publish(force=True, phase="ready", message="reset to the designed shape")
                if "step" in reqs:
                    if self._ensure_backend():
                        self._run_frame()
                        self._publish(force=True, phase="paused")
                if "equilibrium_start" in reqs:
                    if self._ensure_backend():
                        self._equilibrium_start()
                if mode == "run":
                    if self._ensure_backend():
                        self._run_frame()
                        self._publish(phase="running")
                elif mode == "equilibrium":
                    if self.backend is not None:
                        self._equilibrium_chunk()
                else:
                    if self.status["phase"] == "running":
                        self._publish(force=True, phase="paused")
                    time.sleep(0.02)
            except Exception as exc:  # keep the UI alive whatever happens in the core
                log.exception("simulation worker")
                with self.lock:
                    self.mode = "idle"
                self._set("error", f"{type(exc).__name__}: {exc}")
                self._frame = {**self._frame, "status": self.info()}
                time.sleep(0.3)

    # design -> compiled model ---------------------------------------------------------------
    def _sync_design(self, rev: int) -> None:
        from pneuma.errors import PneumaError
        from pneuma.mesh import compile_design
        with self.lock:
            ui = copy.deepcopy(self.store.design)
            controls = dict(self.store.controls)
        trans = to_core(ui, controls)
        dj = json.loads(trans.design.to_json())
        gas = {k: dj.pop(k) for k in GAS_SECTIONS}
        geo_key = (json.dumps(dj, sort_keys=True), self.tier)
        gas_key = json.dumps(gas, sort_keys=True)
        self.trans = trans
        if not trans.design.tubes:
            self.model = None
            self.model_rev, self._geo_key = rev, geo_key
            self._frame = self._empty_frame(rev)
            self._set("empty", "draw an airbeam to start")
            return
        if geo_key == self._geo_key and self.model is not None:
            # same geometry and materials: only the pneumatic network (or nothing) changed
            if gas_key != self._gas_key:
                self.model.design = trans.design
                if self.backend is not None:
                    g = self.backend.gas
                    g.pumps = list(trans.design.pumps.values())
                    g.valves = list(trans.design.valves.values())
                    g.leaks = list(trans.design.leaks.values())
                self._gas_key = gas_key
            self._targets = trans.targets
            self.model_rev = rev
            self._publish(force=True)
            return
        self._set("compiling", f"meshing the design ({self.tier})")
        try:
            t0 = time.perf_counter()
            model = compile_design(trans.design, self.tier)
        except PneumaError as exc:
            self.model_rev = rev
            self._set("error", f"cannot build the simulation mesh: {exc}")
            self._frame = {**self._frame, "status": self.info()}
            return
        self.model = model
        self._targets = trans.targets
        self._geo_key, self._gas_key = geo_key, gas_key
        self.model_rev = rev
        self._entities = []
        ev = np.zeros(model.n_vertices, np.uint16)
        for eid, verts in model.entity_vertices.items():
            ref = f"ribs/{eid}" if eid in trans.design.tubes else f"flaps/{eid}"
            ev[np.asarray(verts)] = len(self._entities)
            self._entities.append(ref)
        self._ent_of_vertex = ev
        F = model.faces
        self._vert_count = np.maximum(np.bincount(F.ravel(), minlength=model.n_vertices), 1).astype(np.float32)
        self._topo_rev = rev
        if self.backend is not None:
            self.backend.load(model)
        msg = (f"{model.n_vertices} vertices, {model.n_faces} faces, {len(model.chamber_names)} chambers "
               f"(mesh {1e3 * (time.perf_counter() - t0):.0f} ms)")
        self._publish(force=True, phase="ready" if self.mode == "idle" else self.status["phase"], message=msg)

    def _ensure_backend(self) -> bool:
        if self.backend is not None:
            return True
        self._set("preparing", "starting the solver (the first run compiles the GPU kernels: up to a minute)")
        self._frame = {**self._frame, "status": self.info()}
        from pneuma.contracts import TIERS, SolverConfig
        from pneuma.solver.vbd import VbdBackend
        self.backend = VbdBackend(self.model, SolverConfig(tier=TIERS[self.tier], device=self.device_req))
        self.status["device"] = self.backend.device
        self._apply_controls()
        self.backend.step(1.0 / FPS)       # JIT warm-up (kernels are cached on disk afterwards)
        self.backend.reset()
        return True

    def _apply_controls(self) -> None:
        with self.lock:
            ctl = dict(self.store.controls)
        self.backend.set_controls(ctl)

    # time stepping ----------------------------------------------------------------------------
    def _run_frame(self) -> None:
        from pneuma.contracts import TIERS
        if self.backend.cfg.tier.name != self.tier:
            self.backend.cfg.tier = TIERS[self.tier]
        self._apply_controls()
        st = self.backend.step(1.0 / FPS)
        self._ms = st.wall_ms
        self._fps = 0.9 * self._fps + 0.1 * (1000.0 / max(st.wall_ms, 1e-3))

    def _hold_targets(self) -> float:
        """Ideal regulator on every chamber: set the gas amount so that p = target at the current volume.
        Returns the largest relative pressure error before the correction."""
        from pneuma.contracts import R_GAS
        b = self.backend
        g = b.gas
        g.V = b._volumes()
        err = 0.0
        for i, c in enumerate(g.names):
            tgt = self._targets.get(c, 0.0)
            p = g.n[i] * R_GAS * g.T[i] / g.V[i] - g.p_atm
            err = max(err, abs(p - tgt) / max(tgt, 100.0))
            g.n[i] = (g.p_atm + tgt) * g.V[i] / (R_GAS * g.T[i])
        b._upload_gas()
        return err

    def _equilibrium_start(self) -> None:
        self._apply_controls()
        self._hold_targets()
        self._eq_done = 0
        self._eq_res0 = None
        self._t_eq0 = time.perf_counter()
        self._set("equilibrium", "relaxing to static equilibrium at the target pressures", 0.0)

    def _equilibrium_chunk(self) -> None:
        b = self.backend
        self._apply_controls()
        saved = b.gas.pumps, b.gas.valves, b.gas.leaks
        b.gas.pumps, b.gas.valves, b.gas.leaks = [], [], []     # the regulator below holds every target
        try:
            st = b.solve_equilibrium(tol=EQ_TOL, max_iters=EQ_CHUNK, check_every=10)
        finally:
            b.gas.pumps, b.gas.valves, b.gas.leaks = saved
        perr = self._hold_targets()
        self._eq_done += st.iterations // 20
        res = max(st.residual, 1e-12)
        if self._eq_res0 is None:
            self._eq_res0 = max(res, EQ_TOL * 10)
        prog_res = math.log(self._eq_res0 / res) / math.log(self._eq_res0 / EQ_TOL) if res < self._eq_res0 else 0.0
        prog = min(1.0, max(prog_res, self._eq_done / EQ_MAX_SUBSTEPS, self.status.get("progress") or 0.0))
        done = (res < EQ_TOL and perr < 0.01) or self._eq_done >= EQ_MAX_SUBSTEPS
        if done:
            with self.lock:
                if self.mode == "equilibrium":
                    self.mode = "idle"
            secs = time.perf_counter() - self._t_eq0
            msg = (f"static equilibrium reached in {secs:.1f} s" if res < EQ_TOL else
                   f"stopped after {self._eq_done} relaxation steps (residual {res:.1e} m), {secs:.1f} s")
            self._publish(force=True, phase="equilibrium-done", message=msg, progress=1.0)
        else:
            self._publish(force=True, phase="equilibrium",
                          message=f"relaxing to static equilibrium · residual {res:.1e} m", progress=prog)

    # frames -------------------------------------------------------------------------------------
    def _empty_frame(self, rev: int = -1) -> dict[str, Any]:
        z = np.zeros(0, np.float32)
        return {"rev": rev, "nverts": 0, "positions": _b64(z), "values": _b64(z), "indices": _b64(np.zeros(0, np.uint32)),
                "entity_of_vertex": _b64(np.zeros(0, np.uint16)), "entities": [], "telemetry": {"sim.t": 0.0},
                "fake": False, "status": getattr(self, "status", {})}

    def _publish(self, force: bool = False, phase: str | None = None, message: str | None = None,
                 progress: float | None = None) -> None:
        if phase is not None:
            self.status["phase"] = phase
            self.status["progress"] = progress
        if message is not None:
            self.status["message"] = message
        now = time.perf_counter()
        if not force and now - self._last_pub < 1.0 / PUBLISH_HZ:
            return
        self._last_pub = now
        from pneuma.frames import from_solver
        m = self.model
        if self.backend is not None and self.backend.model is m:
            r = self.backend.read()
            x, ft, ch = r.positions, r.face_tension[:, 0], r.chambers
            t = self.backend.sim_time
        else:
            x, ft, t = m.x0, np.zeros(m.n_faces, np.float32), 0.0
            ch = np.zeros((len(m.chamber_names), 5))
            ch[:, 0] = m.chamber_p0
            ch[:, 1] = m.chamber_volumes()
        pos = from_solver(x).astype(np.float32)
        vt = np.zeros(m.n_vertices, np.float32)
        ft = np.maximum(np.nan_to_num(ft), 0.0).astype(np.float32)
        for c in range(3):
            np.add.at(vt, m.faces[:, c], ft)
        vt /= self._vert_count
        tel: dict[str, Any] = {"sim.t": float(t), "sim.fps": self._fps, "sim.ms": self._ms,
                               "sim.run": 1.0 if self.running else 0.0,
                               "sim.maxtension": float(np.percentile(vt, 99)) if len(vt) else 0.0,
                               "sim.peaktension": float(vt.max()) if len(vt) else 0.0}
        for i, c in enumerate(m.chamber_names):
            p = float(ch[i, 0])
            tel[f"chamber.{c}.p"] = p
            tel[f"chamber.{c}.V"] = float(ch[i, 1])
            tel[f"chamber.{c}.fill"] = max(0.0, min(1.0, p / max(1.0, self._targets.get(c, 1.0))))
        self.status["device"] = self.backend.device if self.backend is not None else self.status.get("device")
        self._frame = {
            "rev": self.model_rev, "nverts": int(m.n_vertices),
            "positions": _b64(pos), "values": _b64(vt),
            "indices": _b64(m.faces.astype(np.uint32)),
            "entity_of_vertex": _b64(self._ent_of_vertex), "entities": self._entities,
            "telemetry": tel, "fake": False, "status": self.info(),
        }
