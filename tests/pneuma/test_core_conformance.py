"""Does the phase-1 core's real solver (``VbdBackend``) meet the v1 backend contract?

A thin adapter only translates types (v1 config/model view -> the core's). It deliberately does **not**
add the methods the core lacks, so the gaps stay visible: they are marked ``xfail(strict=True)`` and will
fail loudly (XPASS) the day the core closes them, as a reminder to drop the mark.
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
        return self._be.snapshot()  # the core has none yet -> AttributeError (a known gap)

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
                                  "sealed_chamber_gas_law", "step_time_semantics", "close_idempotent"])  # fmt: skip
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


@pytest.mark.xfail(strict=True, reason="gap: VbdBackend.read does not validate buffer shapes (numpy ValueError, not E-SOLV-0002)")
def test_gap_buffer_mismatch_is_not_rejected_with_a_code():
    cf.check_buffer_mismatch_rejected(_CoreAdapter, _view())


@pytest.mark.xfail(strict=True, reason="gap (Q11): VbdBackend has no snapshot(), and reset(snapshot) ignores its argument")
def test_gap_no_snapshot():
    cf.check_snapshot_roundtrip(_CoreAdapter, _view())
