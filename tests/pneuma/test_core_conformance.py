"""Does the phase-1 core's real solver (``VbdBackend``) meet the v1 backend contract?

A thin adapter only translates types (v1 config/model view -> the core's); it adds no behaviour, so a
missing method shows up as a failing check. All 9 checks pass since A00 closed the two gaps found
earlier (``snapshot()``/``reset(snapshot)`` and ``E-SOLV-0002`` on mismatched read buffers).
CPU only. Measured on warp 1.20.1.
"""

import tracemalloc
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("warp")

from pneuma.contracts_v1 import ReadBuffers  # noqa: E402  (duck-typed by the core's read())
from pneuma.contracts import SolverConfig as CoreConfig  # noqa: E402
from pneuma.demos import sphere  # noqa: E402
from pneuma.mesh import compile_design  # noqa: E402
from pneuma.solver.vbd import VbdBackend  # noqa: E402
from pneuma.testing import conformance as cf  # noqa: E402


class _ModelView:
    """The few attributes the conformance suite reads from a model."""

    def __init__(self, core_model):
        self.core = core_model
        self.n_vertices, self.n_faces = core_model.n_vertices, core_model.n_faces
        self.n_chambers = len(core_model.chamber_names)
        self.chambers = SimpleNamespace(names=tuple(core_model.chamber_names),
                                        p_atm=np.full(self.n_chambers, core_model.p_atm))  # fmt: skip


class _CoreAdapter:
    name = "vbd-warp(core)"

    def __init__(self):
        self._be = VbdBackend()

    def load(self, model, cfg):
        self._be.load(model.core, CoreConfig(device="cpu", seed=cfg.seed))

    def reset(self, snapshot=None):
        return self._be.reset(snapshot)

    def snapshot(self):
        return self._be.snapshot()

    def set_controls(self, c):
        return self._be.set_controls(c)

    def step(self, dt, substeps=1):
        return self._be.step(dt, substeps)

    def read(self, out):
        self._be.read(out)

    def solve_equilibrium(self, tol, max_iters):
        return self._be.solve_equilibrium(tol, max_iters)

    def close(self):
        return self._be.close()


def _view(segments=12):
    return _ModelView(compile_design(sphere(segments=segments), "draft"))


@pytest.mark.parametrize("name", ["load_reset_deterministic", "step_repeatable", "set_controls_threads",
                                  "sealed_chamber_gas_law", "step_time_semantics", "close_idempotent",
                                  "buffer_mismatch_rejected", "snapshot_roundtrip"])  # fmt: skip
def test_core_backend_passes(name):
    cf.CHECKS[name](_CoreAdapter, _view())


def _read_growth(segments):
    view = _view(segments)
    be = _CoreAdapter()
    be.load(view, cf.SolverConfig())
    be.step(1 / 60)
    out = ReadBuffers.for_model(view)
    be.read(out)
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        base, _ = tracemalloc.get_traced_memory()
        for _ in range(50):
            be.read(out)
        return tracemalloc.get_traced_memory()[1] - base, view.n_vertices * 12
    finally:
        tracemalloc.stop()


def test_core_read_overhead_is_fixed_not_proportional_to_the_model():
    """Measured: ~7.4 kB over 50 reads for 26 and for 1986 vertices alike (Python/Warp launch overhead)."""
    small, small_bytes = _read_growth(8)
    large, large_bytes = _read_growth(48)
    assert large_bytes > 20 * small_bytes
    assert abs(large - small) < 2048, f"read() allocation grows with the model: {small} -> {large} bytes"
    cf.check_read_zero_alloc(_CoreAdapter, _view(), overhead_allowance=16 * 1024)


def test_core_resume_from_snapshot_equals_a_continuous_run():
    """The property Session.snapshot/restore needs: restoring and continuing reproduces the same
    trajectory as never having stopped (dynamic scene: gravity, 3 chambers, pumps, flaps; CPU)."""
    from pneuma.demos import arch_shelter

    model = compile_design(arch_shelter(n_arches=2), "draft")
    cfg = CoreConfig(device="cpu")

    def run(be, n):
        for _ in range(n):
            be.step(1 / 60)

    def state(be):
        out = be.read()
        return out.positions.copy(), out.chambers.copy()

    be = VbdBackend()
    be.load(model, cfg)
    run(be, 5)
    snap = be.snapshot()
    run(be, 8)
    cont_x, cont_ch = state(be)
    assert np.abs(cont_x - snap.positions).max() > 1e-6, "the scene must actually move for this test to mean something"

    be.reset(snap)
    assert be.sim_time == pytest.approx(snap.sim_time)
    run(be, 8)
    res_x, res_ch = state(be)
    assert np.array_equal(cont_x, res_x), f"positions differ by {np.abs(cont_x - res_x).max():.3g} m"
    assert np.array_equal(cont_ch, res_ch)

    # a snapshot is a copy: stepping on must not change it
    before = snap.positions.copy()
    run(be, 3)
    assert np.array_equal(before, snap.positions)


def test_core_snapshot_for_another_model_is_rejected():
    from pneuma.errors import PneumaError

    a, b = _view(8).core, _view(16).core
    be = VbdBackend()
    be.load(a, CoreConfig(device="cpu"))
    other = VbdBackend()
    other.load(b, CoreConfig(device="cpu"))
    with pytest.raises(PneumaError) as e:
        be.reset(other.snapshot())
    assert e.value.code == "E-SOLV-0002"
