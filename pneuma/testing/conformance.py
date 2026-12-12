"""Backend conformance suite (CONTRACTS C4) and a synthetic test model.

Every backend (fake, vbd-warp, nedo...) must pass the same checks. Use::

    results = run_conformance(lambda: MyBackend(), make_sphere_model(n_spheres=2))
    assert all(v is None for v in results.values()), results

or call the individual ``check_*`` functions from pytest (see ``tests/pneuma/test_conformance.py``).
A13 extends this module; A00 owns the skeleton.

``make_sphere_model`` builds sealed spherical chambers as a *test fixture*: the fabric numbers in
it are placeholders of the fixture, not material data.
"""

from __future__ import annotations

import threading
import tracemalloc
from collections.abc import Callable

import numpy as np

from pneuma.contracts_v1 import (
    CHAMBER_COLUMNS,
    R_GAS,
    ChamberTable,
    ColliderTable,
    Controls,
    FabricTable,
    PortTable,
    ReadBuffers,
    SimModel,
    SolverBackend,
    SolverConfig,
)
from pneuma.errors import PneumaError

BackendFactory = Callable[[], SolverBackend]


# =================================================================================================
# Synthetic model
# =================================================================================================


def _icosphere(subdivisions: int) -> tuple[np.ndarray, np.ndarray]:
    """Unit icosphere with outward (CCW seen from outside) triangles."""
    t = (1.0 + 5.0**0.5) / 2.0
    verts = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t),
             (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]  # fmt: skip
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4),
             (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8),
             (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]  # fmt: skip
    v = np.array(verts, np.float64)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    f = np.array(faces, np.int64)
    for _ in range(subdivisions):
        cache: dict[tuple[int, int], int] = {}
        vl = list(v)

        def mid(a: int, b: int) -> int:
            key = (min(a, b), max(a, b))
            if key not in cache:
                p = (vl[a] + vl[b]) / 2.0
                vl.append(p / np.linalg.norm(p))
                cache[key] = len(vl) - 1
            return cache[key]

        nf = []
        for a, b, c in f:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            nf += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        v, f = np.array(vl), np.array(nf, np.int64)
    flip = np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])) < 0
    f[flip] = f[flip][:, ::-1]  # make every triangle outward
    return v, f


def make_sphere_model(
    n_spheres: int = 1,
    subdivisions: int = 2,
    radius: float = 0.25,
    p_gauge_init: float = 0.0,
    T_K: float = 293.15,
    p_atm: float = 101_325.0,
) -> SimModel:
    """``n_spheres`` disjoint sealed spherical chambers ``s0, s1, ...`` in the **solver frame** (Y-up)."""
    unit_v, unit_f = _icosphere(subdivisions)
    nv, nf = len(unit_v), len(unit_f)
    xs, faces, ch_id = [], [], []
    for i in range(n_spheres):
        xs.append((unit_v * radius + np.array([1.0 * i, radius + 0.01, 0.0])).astype(np.float32))
        faces.append(unit_f + i * nv)
        ch_id.append(np.full(nf, i))
    x0 = np.concatenate(xs)
    f = np.concatenate(faces).astype(np.int32)
    n, nft = x0.shape[0], f.shape[0]

    tri = x0[f].astype(np.float64)
    a, b = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    nrm = np.cross(a, b)
    area = 0.5 * np.linalg.norm(nrm, axis=1)
    e1 = a / np.linalg.norm(a, axis=1, keepdims=True)
    e2 = np.cross(nrm / np.linalg.norm(nrm, axis=1, keepdims=True), e1)
    la, bx, by = np.linalg.norm(a, axis=1), np.einsum("ij,ij->i", b, e1), np.einsum("ij,ij->i", b, e2)
    rest = np.zeros((nft, 3, 2))
    rest[:, 1, 0], rest[:, 2, 0], rest[:, 2, 1] = la, bx, by
    d = np.zeros((nft, 2, 2))  # columns = rest edges in the local frame
    d[:, 0, 0], d[:, 0, 1], d[:, 1, 1] = la, bx, by
    dminv = np.linalg.inv(d)

    mass = np.zeros(n)
    np.add.at(mass, f.ravel(), np.repeat(area / 3.0 * 0.1, 3))  # fixture areal density 0.1 kg/m^2
    vol = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])) / 6.0
    ch = np.concatenate(ch_id).astype(np.int32)
    v_c = np.bincount(ch, weights=vol, minlength=n_spheres)
    n_mol = (p_atm + p_gauge_init) * v_c / (R_GAS * T_K)

    z = lambda *shape, dt=np.float32: np.zeros(shape, dt)  # noqa: E731
    return SimModel(
        x0=x0, v0=z(n, 3), mass=mass.astype(np.float32), pinned=z(n, dt=np.bool_), faces=f,
        face_fabric=z(nft, dt=np.int32), face_grain=np.tile(np.float32([1.0, 0.0]), (nft, 1)),
        face_dminv=dminv.astype(np.float32), face_area0=area.astype(np.float32),
        face_rest2d=rest.astype(np.float32),
        face_panel=np.concatenate([np.full(nf, i) for i in range(n_spheres)]).astype(np.int32),
        hinge_idx=z(0, 4, dt=np.int32), hinge_w=z(0), hinge_rest=z(0),
        stitch_idx=z(0, 3, dt=np.int32), stitch_r=z(0), stitch_k=z(0),
        tether_idx=z(0, 2, dt=np.int32), tether_l0=z(0), tether_k=z(0), tether_to=z(0, dt=np.bool_),
        ch_face=np.arange(nft, dtype=np.int32), ch_id=ch, ch_sign=np.ones(nft, np.int8),
        chambers=ChamberTable(
            names=tuple(f"s{i}" for i in range(n_spheres)), n_mol=n_mol,
            T_K=np.full(n_spheres, T_K), gamma=np.full(n_spheres, 1.4),
            polytropic=np.zeros(n_spheres, bool), p_atm=np.full(n_spheres, p_atm),
        ),
        ports=PortTable(
            names=(), kind=z(0, dt=np.int8), ch_a=z(0, dt=np.int32), ch_b=z(0, dt=np.int32),
            a_eff=z(0, dt=np.float64), flow=z(0, dt=np.float64), p_max=z(0, dt=np.float64),
            p_crack=z(0, dt=np.float64), valve_kind=z(0, dt=np.int8),
        ),
        fabrics=FabricTable(
            names=("test-fabric",), **{k: np.full(1, v) for k, v in dict(
                k_warp=2.0e4, k_weft=2.0e4, k_shear=2.0e3, bend_warp=0.0, bend_weft=0.0,
                bend_bias=0.0, buckling_ratio=1.0, max_strain=np.nan, toe_strain=0.0,
                density=0.1, damping=0.0, friction=0.6).items()},  # placeholders of the fixture
        ),
        colliders=ColliderTable(names=(), kind=z(0, dt=np.int8), params=z(0, 8), friction=z(0)),
        component_names=tuple(f"ribs/s{i}" for i in range(n_spheres)),
    )  # fmt: skip


# =================================================================================================
# Checks (each raises AssertionError on failure)
# =================================================================================================

DT = 1.0 / 60.0


def _loaded(factory: BackendFactory, model: SimModel, cfg: SolverConfig | None) -> SolverBackend:
    be = factory()
    be.load(model, cfg or SolverConfig())
    return be


def _target_controls(model: SimModel, p_gauge: float) -> Controls:
    return Controls({f"chamber.{name}.target": p_gauge for name in model.chambers.names})


def _read(be: SolverBackend, model: SimModel) -> ReadBuffers:
    out = ReadBuffers.for_model(model)
    be.read(out)
    return out


def check_load_reset_deterministic(factory: BackendFactory, model: SimModel, cfg: SolverConfig | None = None) -> None:
    be = _loaded(factory, model, cfg)
    first = _read(be, model)
    p0, ch0 = first.positions.copy(), first.chambers.copy()  # type: ignore[union-attr]
    be.set_controls(_target_controls(model, 3000.0))
    for _ in range(5):
        be.step(DT)
    be.reset()
    again = _read(be, model)
    assert np.array_equal(p0, again.positions), "reset did not restore the initial positions"
    assert np.array_equal(ch0, again.chambers), "reset did not restore the initial chamber state"  # type: ignore[arg-type]
    be.close()


def check_step_repeatable(factory: BackendFactory, model: SimModel, cfg: SolverConfig | None = None) -> None:
    runs = []
    for _ in range(2):
        be = _loaded(factory, model, cfg)
        be.set_controls(_target_controls(model, 2000.0))
        for _ in range(10):
            be.step(DT, substeps=2)
        out = _read(be, model)
        runs.append((out.positions.copy(), out.chambers.copy()))  # type: ignore[union-attr]
        be.close()
    assert np.array_equal(runs[0][0], runs[1][0]), "positions differ between identical runs (same seed)"
    assert np.array_equal(runs[0][1], runs[1][1]), "chamber telemetry differs between identical runs"


def check_read_zero_alloc(factory: BackendFactory, model: SimModel, cfg: SolverConfig | None = None,
                          overhead_allowance: int = 2048) -> None:  # fmt: skip
    """``read`` must not allocate arrays. ``overhead_allowance`` (bytes, over 50 calls) tolerates fixed
    interpreter/launch overhead; a backend with such overhead should also prove that it does not
    grow with the model (see ``tests/pneuma/test_core_conformance.py``)."""
    be = _loaded(factory, model, cfg)
    be.step(DT)
    out = ReadBuffers.for_model(model)
    be.read(out)  # warm up
    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        base, _ = tracemalloc.get_traced_memory()
        for _ in range(50):
            be.read(out)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        if not was_tracing:
            tracemalloc.stop()
    grown = peak - base
    assert grown < overhead_allowance, f"read() allocated up to {grown} bytes over 50 calls; allowed {overhead_allowance}"
    be.close()


def check_set_controls_threads(factory: BackendFactory, model: SimModel, cfg: SolverConfig | None = None) -> None:
    be = _loaded(factory, model, cfg)
    errors: list[BaseException] = []
    names = model.chambers.names

    def hammer(offset: int) -> None:
        try:
            for i in range(300):
                be.set_controls(Controls({f"chamber.{names[(offset + i) % len(names)]}.target": float(i)}))
        except BaseException as exc:  # noqa: BLE001 - report any failure of the backend
            errors.append(exc)

    threads = [threading.Thread(target=hammer, args=(k,)) for k in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in threads), "set_controls deadlocked"
    assert not errors, f"set_controls raised from a thread: {errors[0]!r}"
    be.step(DT)  # the backend is still usable
    be.close()


def check_sealed_chamber_gas_law(factory: BackendFactory, model: SimModel, cfg: SolverConfig | None = None,
                                 rel_tol: float = 1e-3) -> None:  # fmt: skip
    be = _loaded(factory, model, cfg)
    for _ in range(10):
        be.step(DT)  # null controls
    ch = _read(be, model).chambers
    assert ch is not None
    col = {k: i for i, k in enumerate(CHAMBER_COLUMNS)}
    p_abs = ch[:, col["p_gauge"]] + model.chambers.p_atm
    lhs = p_abs * ch[:, col["V"]]
    rhs = ch[:, col["n"]] * R_GAS * ch[:, col["T"]]
    with np.errstate(divide="ignore", invalid="ignore"):
        rel = np.abs(lhs - rhs) / rhs
    assert bool(np.all(rel <= rel_tol)), f"pV != nRT (or non-finite telemetry): relative error {rel} > {rel_tol}"
    be.close()


def check_step_time_semantics(factory: BackendFactory, model: SimModel, cfg: SolverConfig | None = None) -> None:
    """Q9: ``dt`` is the total interval; ``substeps`` only subdivides it."""
    be = _loaded(factory, model, cfg)
    s1 = be.step(DT, substeps=1)
    s2 = be.step(DT, substeps=4)
    assert abs((s2.sim_time - s1.sim_time) - DT) < 1e-9, "sim_time must advance by the total dt, whatever substeps"
    be.close()


def check_buffer_mismatch_rejected(factory: BackendFactory, model: SimModel, cfg: SolverConfig | None = None) -> None:
    be = _loaded(factory, model, cfg)
    bad = ReadBuffers(np.zeros((model.n_vertices + 1, 3), np.float32))
    try:
        be.read(bad)
    except PneumaError as exc:
        assert exc.code == "E-SOLV-0002", f"expected E-SOLV-0002, got {exc.code}"
    else:  # pragma: no cover - failure path
        raise AssertionError("read() accepted a buffer of the wrong size")
    be.close()


def check_snapshot_roundtrip(factory: BackendFactory, model: SimModel, cfg: SolverConfig | None = None) -> None:
    be = _loaded(factory, model, cfg)
    be.set_controls(_target_controls(model, 2500.0))
    for _ in range(5):
        be.step(DT)
    snap = be.snapshot()
    ref = _read(be, model)
    ref_pos, ref_ch = ref.positions.copy(), ref.chambers.copy()  # type: ignore[union-attr]
    for _ in range(5):
        be.step(DT)
    be.reset(snap)
    back = _read(be, model)
    assert np.array_equal(ref_pos, back.positions), "reset(snapshot) did not restore positions"
    # ``mdot`` is the mean flow over the *last step*; after a restore no step has happened (it is 0).
    state = [i for i, c in enumerate(CHAMBER_COLUMNS) if c != "mdot"]
    assert np.array_equal(ref_ch[:, state], back.chambers[:, state]), "reset(snapshot) did not restore chamber state"  # type: ignore[index]
    be.close()


def check_close_idempotent(factory: BackendFactory, model: SimModel, cfg: SolverConfig | None = None) -> None:
    be = _loaded(factory, model, cfg)
    be.close()
    be.close()


CHECKS: dict[str, Callable[..., None]] = {
    "load_reset_deterministic": check_load_reset_deterministic,
    "step_repeatable": check_step_repeatable,
    "read_zero_alloc": check_read_zero_alloc,
    "set_controls_threads": check_set_controls_threads,
    "sealed_chamber_gas_law": check_sealed_chamber_gas_law,
    "step_time_semantics": check_step_time_semantics,
    "buffer_mismatch_rejected": check_buffer_mismatch_rejected,
    "snapshot_roundtrip": check_snapshot_roundtrip,
    "close_idempotent": check_close_idempotent,
}


def run_conformance(factory: BackendFactory, model: SimModel, cfg: SolverConfig | None = None) -> dict[str, str | None]:
    """Run every check; map name -> ``None`` (pass) or the failure text."""
    results: dict[str, str | None] = {}
    for name, check in CHECKS.items():
        try:
            check(factory, model, cfg)
            results[name] = None
        except AssertionError as exc:
            results[name] = f"AssertionError: {exc}"
        except Exception as exc:  # noqa: BLE001 - a crashing backend is a failed check, not a crashed suite
            results[name] = f"{type(exc).__name__}: {exc}"
    return results
