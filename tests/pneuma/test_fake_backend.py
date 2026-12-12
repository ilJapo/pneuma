"""A00-T5: FakeBackend passes the conformance suite; the suite itself rejects broken backends."""

import math

import numpy as np
import pytest

from pneuma.contracts_v1 import (
    CHAMBER_COLUMNS,
    M_AIR,
    R_GAS,
    Controls,
    ReadBuffers,
    SolverBackend,
    SolverConfig,
)
from pneuma.errors import PneumaError
from pneuma.solver.fake import SCALE_PER_PA, TAU, FakeBackend
from pneuma.testing import conformance as cf

MODEL = cf.make_sphere_model(n_spheres=2)
DT = cf.DT


@pytest.mark.parametrize("name", list(cf.CHECKS))
def test_fake_backend_passes_conformance(name):
    cf.CHECKS[name](FakeBackend, MODEL)


def test_fake_is_a_solver_backend():
    assert isinstance(FakeBackend(), SolverBackend)


# -- the suite must be able to fail: each broken backend must be caught by the intended check ------


class _Allocating(FakeBackend):
    def read(self, out):  # allocates a fresh array on every call
        super().read(out)
        _ = np.zeros(100_000, np.float64)
        self._junk = _.copy()


class _Nondeterministic(FakeBackend):
    def step(self, dt, substeps=1):
        stats = super().step(dt, substeps)
        self._pos += np.float32(np.random.random() * 1e-6)
        return stats


class _BreaksGasLaw(FakeBackend):
    def _refresh(self, *a, **k):
        super()._refresh(*a, **k)
        self._chambers[:, 2] *= 1.05  # n no longer matches pV


class _WrongTime(FakeBackend):
    def step(self, dt, substeps=1):
        return super().step(dt / substeps, substeps)  # treats dt as per-substep


class _Deadlocking(FakeBackend):
    def set_controls(self, c):
        raise RuntimeError("boom")


class _NoReset(FakeBackend):
    def reset(self, snapshot=None):
        if snapshot is None and getattr(self, "_t", 0.0) > 0:
            return  # forgets to reset
        super().reset(snapshot)


class _AcceptsAnyBuffer(FakeBackend):
    def read(self, out):
        n = min(out.positions.shape[0], self._pos.shape[0])
        out.positions[:n] = self._pos[:n]


@pytest.mark.parametrize(
    "broken,check",
    [
        (_Allocating, "read_zero_alloc"),
        (_Nondeterministic, "step_repeatable"),
        (_BreaksGasLaw, "sealed_chamber_gas_law"),
        (_WrongTime, "step_time_semantics"),
        (_Deadlocking, "set_controls_threads"),
        (_NoReset, "load_reset_deterministic"),
        (_AcceptsAnyBuffer, "buffer_mismatch_rejected"),
    ],
)
def test_conformance_catches_broken_backends(broken, check):
    results = cf.run_conformance(broken, MODEL)
    assert results[check] is not None, f"{check} did not notice {broken.__name__}"


# -- behaviour of the fake ---------------------------------------------------------------------------


def _col(out, name):
    return out.chambers[:, CHAMBER_COLUMNS.index(name)]


def _run(target, seconds, model=MODEL):
    be = FakeBackend()
    be.load(model, SolverConfig())
    be.set_controls(Controls({"chamber.s0.target": target}))
    stats = None
    for _ in range(int(seconds / DT)):
        stats = be.step(DT)
    out = ReadBuffers.for_model(model)
    be.read(out)
    return be, out, stats


def test_pressure_converges_to_target_and_untouched_chamber_stays():
    _, out, stats = _run(3000.0, 6 * TAU * 5)  # 9 s >> tau
    assert abs(_col(out, "p_gauge")[0] - 3000.0) < 10.0, "p_gauge must reach the target"
    assert abs(_col(out, "p_gauge")[1]) < 1e-6, "chamber without a target must not move"
    assert stats.volume_error["s0"] < 1e-3


def test_gas_law_holds_with_volume_from_geometry():
    be, out, _ = _run(2500.0, 1.0)
    p_abs = _col(out, "p_gauge") + MODEL.chambers.p_atm
    nrt = _col(out, "n") * R_GAS * _col(out, "T")
    assert np.allclose(p_abs * _col(out, "V"), nrt, rtol=1e-9)
    # and V really is the geometric volume of the (moved) vertices
    tri = out.positions[MODEL.faces].astype(float)
    v = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])) / 6.0
    assert np.isclose(v[: len(v) // 2].sum(), _col(out, "V")[0], rtol=1e-6)


def test_inflation_expands_geometry_and_strain_reports_it():
    _, out, stats = _run(5000.0, 3.0)
    s_star = 1.0 + SCALE_PER_PA * 5000.0
    assert 1.0 < out.face_strain[: MODEL.n_faces // 2].max() <= s_star + 1e-3
    assert out.face_strain[MODEL.n_faces // 2 :].max() == pytest.approx(1.0, abs=1e-5)
    assert stats.max_strain == pytest.approx(float(out.face_strain.max()))


def test_mdot_is_inflow_in_kg_per_s():
    be = FakeBackend()
    be.load(MODEL, SolverConfig())
    be.set_controls(Controls({"chamber.s0.target": 3000.0}))
    n0 = MODEL.chambers.n_mol[0]
    be.step(DT)
    out = ReadBuffers.for_model(MODEL)
    be.read(out)
    dn = _col(out, "n")[0] - n0
    assert dn > 0
    assert _col(out, "mdot")[0] == pytest.approx(dn / DT * M_AIR)
    assert _col(out, "mdot")[1] == 0.0


def test_substeps_do_not_change_the_result():
    outs = []
    for sub in (1, 4):
        be = FakeBackend()
        be.load(MODEL, SolverConfig())
        be.set_controls(Controls({"chamber.s0.target": 3000.0}))
        for _ in range(20):
            be.step(DT, substeps=sub)
        out = ReadBuffers.for_model(MODEL)
        be.read(out)
        outs.append(out.chambers.copy())
    assert np.allclose(outs[0], outs[1], rtol=1e-9, atol=1e-9)


def test_first_order_time_constant():
    be = FakeBackend()
    be.load(MODEL, SolverConfig())
    be.set_controls(Controls({"chamber.s0.target": 4000.0}))
    be.step(TAU)  # one time constant: 1 - 1/e of the way in scale
    s_star = 1.0 + SCALE_PER_PA * 4000.0
    out = ReadBuffers.for_model(MODEL)
    be.read(out)
    expect = 1.0 + (1.0 - math.exp(-1.0)) * (s_star - 1.0)
    # linear stretch of every face of chamber s0 equals the chamber scale
    assert out.face_strain[: MODEL.n_faces // 2].mean() == pytest.approx(expect, rel=1e-4)


def test_solve_equilibrium_reaches_the_target():
    be = FakeBackend()
    be.load(MODEL, SolverConfig())
    be.set_controls(Controls({"chamber.s0.target": 3000.0}))
    stats = be.solve_equilibrium(tol=1e-9, max_iters=20_000)
    out = ReadBuffers.for_model(MODEL)
    be.read(out)
    assert stats.residual <= 1e-9 and stats.iterations < 20_000
    assert _col(out, "p_gauge")[0] == pytest.approx(3000.0, abs=1.0)


def test_unknown_control_is_ignored_with_a_warning(caplog):
    be = FakeBackend()
    be.load(MODEL, SolverConfig())
    with caplog.at_level("WARNING", logger="pneuma.solver.fake"):
        be.set_controls(Controls({"chamber.nope.target": 1.0, "Bad Name": 2.0, "wind.speed": 3.0}))
        be.step(DT)
    assert "W-SOLV-0101" in caplog.text and "wind.speed" not in caplog.text


def test_pin_targets_move_pinned_vertices_only():
    m = cf.make_sphere_model(1)
    m.pinned[:3] = True
    be = FakeBackend()
    be.load(m, SolverConfig())
    pins = np.zeros((m.n_vertices, 3), np.float32) + 7.0
    be.set_controls(Controls(pin_targets=pins))
    be.step(DT)
    out = ReadBuffers.for_model(m)
    be.read(out)
    assert np.all(out.positions[:3] == 7.0) and not np.any(out.positions[3:] == 7.0)


def test_use_before_load_and_after_close():
    be = FakeBackend()
    with pytest.raises(PneumaError) as e:
        be.step(DT)
    assert e.value.code == "E-SOLV-0001"
    be.load(MODEL, SolverConfig())
    be.close()
    with pytest.raises(PneumaError):
        be.read(ReadBuffers.for_model(MODEL))


def test_load_rejects_a_malformed_model():
    m = cf.make_sphere_model()
    m.mass = m.mass[:-1]
    with pytest.raises(PneumaError) as e:
        FakeBackend().load(m, SolverConfig())
    assert e.value.code == "E-MESH-0403"


def test_bitwise_determinism_over_a_long_run():
    outs = []
    for _ in range(2):
        be, out, _ = _run(3500.0, 2.0)
        outs.append(out.positions.tobytes() + out.chambers.tobytes())
    assert outs[0] == outs[1]
