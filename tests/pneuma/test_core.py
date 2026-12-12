"""Phase-1 core tests: mesh invariants, gradients vs float64 reference, golden scenes G01–G03 (subset),
gas network, determinism, multi-chamber smoke test. CPU only (no GPU in CI containers)."""
import numpy as np
import pytest

from pneuma.contracts import R_GAS, SolverConfig, TIERS
from pneuma.demos import arch_shelter, cylinder, sphere
from pneuma.doc import Anchor, Chamber, Design, Fabric, Flap, Tube, Valve
from pneuma.energy import reference as ref
from pneuma.gas import GasNetwork, orifice_mdot
from pneuma.mesh import compile_design
from pneuma.solver.vbd import VbdBackend

CPU = SolverConfig(device="cpu")


def two_tubes_with_flap():
    d = Design()
    d.add(Fabric("beam", k_warp=3e4, k_weft=2e4, k_shear=8e3, bend=1e-3, buckling_ratio=0.2))
    d.add(Fabric("skin", k_warp=1e4, k_weft=5e3, k_shear=2e3, bend=1e-4, buckling_ratio=0.05))
    d.add(Chamber("a", p_gauge_init=1000))
    d.add(Chamber("b", p_gauge_init=500))
    d.add(Tube("ta", "beam", "a", spine=[[0, 0, 0.2], [0.5, 0, 0.25]], radius=0.05, segments=8))
    d.add(Tube("tb", "beam", "b", spine=[[0, 0.3, 0.2], [0.5, 0.3, 0.2]], radius=0.05, segments=8, caps="flat"))
    d.add(Flap("f", "skin", "ta", "tb", ease=0.05))
    d.add(Anchor("an", "ta", "start"))
    d.add(Valve("v", "a", "b", a_eff=1e-5))
    return d


def test_compile_invariants_and_coloring():
    m = compile_design(arch_shelter(), "draft")
    assert m.check() == []
    assert len(m.chamber_names) == 3 and len(m.stitch_idx) > 0
    for E in (m.faces, m.hinge_idx, m.stitch_idx):
        for a in range(E.shape[1]):
            for b in range(a + 1, E.shape[1]):
                diff = E[:, a] != E[:, b]
                assert np.all(m.color[E[diff, a]] != m.color[E[diff, b]])
    assert len(m.color_groups) <= 12


def test_design_json_roundtrip():
    d = arch_shelter()
    d2 = Design.from_json(d.to_json())
    assert d2.to_json() == d.to_json()


def test_gradients_match_float64_reference():
    m = compile_design(two_tubes_with_flap(), "draft")
    assert m.check() == []
    rng = np.random.default_rng(1)
    x = m.x0.astype(np.float64) * 1.01 + rng.normal(scale=2e-3, size=m.x0.shape)
    b = VbdBackend(m, CPU)
    f, H, gV = b.elastic_forces(x.astype(np.float32))
    x32 = x.astype(np.float32).astype(np.float64)
    idx = rng.choice(m.n_vertices, 25, replace=False)
    g_ref = ref.fd_gradient(lambda y: ref.elastic_energy(m, y), x32, idx, eps=1e-6)
    err = np.linalg.norm(-f[idx] - g_ref, axis=1)
    scale = np.linalg.norm(g_ref, axis=1) + 1e-2 * np.abs(g_ref).max()
    assert np.all(err / scale < 2e-3), (err / scale).max()
    # dV/dx of the first chamber the vertex belongs to
    a_verts = [i for i in idx if i in set(m.entity_vertices["ta"])]
    gv_ref = ref.fd_gradient(lambda y: m.chamber_volumes(y)[0], x32, a_verts, eps=1e-6)
    np.testing.assert_allclose(gV[a_verts], gv_ref, rtol=1e-3, atol=1e-7)
    # Hessian blocks are symmetric PSD
    Hs = 0.5 * (H + H.transpose(0, 2, 1))
    ev = np.linalg.eigvalsh(Hs.astype(np.float64))
    assert ev.min() > -1e-3 * np.abs(ev).max()


def _equilibrium(design, tier="interactive", **kw):
    m = compile_design(design, tier)
    b = VbdBackend(m, CPU)
    b.solve_equilibrium(tol=kw.get("tol", 1e-8), max_iters=kw.get("max_iters", 3000), h=1 / 100, iterations=20)
    return m, b


def test_G01_sphere_laplace():
    R0, k, p = 0.2, 2.0e4, 2000.0
    m, b = _equilibrium(sphere(R0, k, p, segments=32))
    x = b.read().positions.astype(np.float64)
    R = np.linalg.norm(x - x.mean(0), axis=1).mean()
    lam = R / R0
    T = k * 0.5 * (lam**2 - 1)          # isotropic, Poisson-0 StVK; Cauchy == 2nd PK for equibiaxial
    assert abs(2 * T / R - p) / p < 0.02


def test_G02_cylinder_tension_ratio():
    r, p = 0.1, 2000.0
    m, b = _equilibrium(cylinder(r, 0.6, 2.0e4, p, segments=24))
    tww = b.warp_weft_tension()
    x = b.read().positions
    c = x[m.faces].mean(1)
    mid = np.abs(c[:, 0] - 0.3) < 0.1            # away from the domes (solver x == design x)
    t_axial, t_hoop = tww[mid, 0].mean(), tww[mid, 1].mean()
    assert abs(t_hoop / t_axial - 2.0) / 2.0 < 0.05
    assert abs(t_hoop - p * r) / (p * r) < 0.05


def test_G03_boyle_sealed_chamber():
    """Sealed chamber (variant of G03: the 'plate' is replaced by halving the fabric stiffness):
    p_abs * V must stay = n R T while the volume changes."""
    d = sphere(0.2, 2.0e4, 3000.0)
    d.pumps.clear()
    m = compile_design(d, "draft")
    b = VbdBackend(m, CPU)
    b.solve_equilibrium(tol=1e-8, max_iters=2000, h=1 / 100)
    p0, V0 = b.gas.p_abs()[0], b.gas.V[0]
    b.set_controls({"fabric.film.stiff": 0.5})
    b.solve_equilibrium(tol=1e-8, max_iters=2000, h=1 / 100)
    p1, V1 = b.gas.p_abs()[0], b.gas.V[0]
    assert V1 > V0 * 1.002 and p1 < p0 - 300  # absolute pressure is stiff: small dV, large dp
    assert abs(p1 * V1 - p0 * V0) / (p0 * V0) < 0.02


def test_gas_network_valve_equalises_and_conserves():
    m = compile_design(two_tubes_with_flap(), "draft")
    g = GasNetwork(m)
    n_tot = g.n.sum()
    for _ in range(20000):
        g.advance(1 / 300, g.V)
    p = g.p_gauge()
    assert abs(p[0] - p[1]) < 1.0
    assert abs(g.n.sum() - n_tot) / n_tot < 1e-12


def test_orifice_choked_constant():
    # choked flow constant 0.0404 for air (RESEARCH.md §3)
    m1 = orifice_mdot(1e-4, 300000.0, 293.15, 101325.0)
    assert abs(m1 - 0.0404 * 1e-4 * 300000.0 / np.sqrt(293.15)) < 1e-12
    # continuity at the critical ratio
    pu = 200000.0
    a = orifice_mdot(1e-4, pu, 293.15, pu * 0.5283 * 0.9999)
    c = orifice_mdot(1e-4, pu, 293.15, pu * 0.5283 * 1.0001)
    assert abs(a - c) / a < 2e-3


def test_cpu_determinism():
    out = []
    for _ in range(2):
        m = compile_design(two_tubes_with_flap(), "draft")
        b = VbdBackend(m, CPU)
        for _ in range(5):
            b.step(1 / 60)
        out.append(b.read().positions.copy())
    assert np.array_equal(out[0], out[1])


def test_multichamber_shelter_inflates():
    d = arch_shelter(n_arches=3)
    m = compile_design(d, "draft")
    b = VbdBackend(m, SolverConfig(device="cpu", tier=TIERS["draft"]))
    p_start = b.gas.p_gauge().copy()
    for _ in range(30):
        st = b.step(1 / 60)
    r = b.read()
    assert np.all(np.isfinite(r.positions))
    p = r.chambers[:, 0]
    assert p[0] > p_start[0] + 1000           # pump on c0
    assert p[1] > p_start[1] and p[2] > p_start[2]   # filled through the valves
    x = r.positions.astype(np.float64)
    assert m.stitch_gap(x).max() < 5e-3        # flaps stay attached
    assert r.face_tension is not None and np.isfinite(r.face_tension).all()
    assert x[:, 1].min() > -0.02               # ground contact holds (solver Y-up)


def _cuda():
    import warp as wp
    wp.init()
    return wp.is_cuda_available()


@pytest.mark.skipif(not _cuda(), reason="needs an NVIDIA GPU (run on the Linux+NVIDIA machine)")
def test_cuda_matches_cpu():
    res = {}
    for dev in ("cpu", "cuda:0"):
        m = compile_design(arch_shelter(), "draft")
        b = VbdBackend(m, SolverConfig(device=dev, tier=TIERS["draft"]))
        for _ in range(30):
            b.step(1 / 60)
        r = b.read()
        res[dev] = (r.positions.astype(np.float64), r.chambers[:, 0])
    # GPU Gauss-Seidel runs colour by colour (CPU: serial sweep), so trajectories differ slightly
    assert np.abs(res["cpu"][0] - res["cuda:0"][0]).max() < 5e-3
    np.testing.assert_allclose(res["cpu"][1], res["cuda:0"][1], rtol=0.02)


# ----------------------------------------------------------------------------- free-form (Advanced)
from pneuma import shapes  # noqa: E402
from pneuma.demos import freeform_pavilion  # noqa: E402
from pneuma.doc import Membrane, Shell  # noqa: E402


def _shell_design(VF):
    d = Design()
    d.scenario.ground = False
    d.add(Fabric("f"))
    d.add(Chamber("c"))
    d.add(shapes.shell("s", "f", "c", VF))
    return d


@pytest.mark.parametrize("name,VF,V_exact,tol", [
    ("ellipsoid", shapes.ellipsoid((0, 0, 1), (0.3, 0.2, 0.5), n=48), 4 / 3 * np.pi * 0.3 * 0.2 * 0.5, 0.01),
    ("torus", shapes.torus((0, 0, 0), 1.0, 0.2, 64, 24), 2 * np.pi**2 * 1.0 * 0.2**2, 0.02),
    ("revolve", shapes.revolve([(0, 0), (0.3, 0.1), (0.3, 0.9), (0, 1.0)], n=64), None, None),
    ("superellipsoid", shapes.superellipsoid((0, 0, 0), (0.5, 0.4, 0.2), e=0.3, n=32), None, None),
    ("loft", shapes.loft([shapes.ellipse_section((0, 0, z), (0, 0, 1), (0, 1, 0), 0.2 + 0.1 * z, 0.1)
                          for z in np.linspace(0, 1, 9)]), None, None),
])
def test_free_form_shells_are_closed_chambers(name, VF, V_exact, tol):
    m = compile_design(_shell_design(VF), "draft")
    assert m.check() == [], name
    V = m.chamber_volumes()[0]
    assert V > 0
    if V_exact:
        assert abs(V - V_exact) / V_exact < tol


def test_subdivide_and_obj_roundtrip(tmp_path):
    V, F = shapes.ellipsoid((0, 0, 0), (1, 1, 1), n=8)
    V2, F2 = shapes.subdivide(V, F, 0.2)
    e = np.concatenate([F2[:, [0, 1]], F2[:, [1, 2]], F2[:, [2, 0]]])
    assert np.linalg.norm(V2[e[:, 0]] - V2[e[:, 1]], axis=1).max() <= 0.2
    p = tmp_path / "s.obj"
    with open(p, "w") as f:
        for v in V2:
            f.write("v %f %f %f\n" % tuple(v))
        for t in F2 + 1:
            f.write("f %d %d %d\n" % tuple(t))
    m = compile_design(_shell_design(shapes.load_obj(p)), "draft")
    assert m.check() == []


def test_tube_variable_radius_and_aspect():
    d = Design()
    d.scenario.ground = False
    d.add(Fabric("f"))
    d.add(Chamber("c"))
    d.add(Tube("t", "f", "c", spine=[[0, 0, 0], [0.5, 0, 0], [1, 0, 0]], radius=[0.05, 0.15, 0.05],
               aspect=[1.0, 0.5, 1.0], segments=16))
    m = compile_design(d, "draft")
    assert m.check() == []
    X = m.x0.astype(np.float64)          # solver Y-up: design y -> solver -z, z -> y
    mid = np.abs(X[:, 0] - 0.5) < 0.02
    assert abs(np.abs(-X[mid, 2]).max() - 0.15) < 0.01      # width = radius in the frame's N axis
    assert abs(np.abs(X[mid, 1]).max() - 0.075) < 0.01      # height = radius * aspect


def test_membrane_point_and_continuous_attachments():
    d = freeform_pavilion()
    m = compile_design(d, "draft")
    assert m.check() == []
    nst = {}
    for k in ("sail_sewn", "sail_tied"):
        vs = set(m.entity_vertices[k].tolist())
        nst[k] = sum(i in vs for i in m.stitch_idx[:, 0])
    assert nst["sail_tied"] < nst["sail_sewn"]
    # tied side: 5 points on the arch + the whole ring edge
    assert nst["sail_sewn"] - nst["sail_tied"] == nst["sail_sewn"] // 2 - 5
    d2 = Design.from_json(d.to_json())
    assert d2.to_json() == d.to_json()


def test_barycentric_stitch_gradients():
    m = compile_design(freeform_pavilion(), "draft")
    rng = np.random.default_rng(3)
    x = m.x0.astype(np.float64) + rng.normal(scale=3e-3, size=m.x0.shape)
    b = VbdBackend(m, CPU)
    f, H, _ = b.elastic_forces(x.astype(np.float32))
    x32 = x.astype(np.float32).astype(np.float64)
    idx = np.unique(m.stitch_idx[rng.choice(len(m.stitch_idx), 8, replace=False)].ravel())
    g_ref = ref.fd_gradient(lambda y: ref.elastic_energy(m, y), x32, idx, eps=1e-6)
    err = np.linalg.norm(-f[idx] - g_ref, axis=1)
    scale = np.linalg.norm(g_ref, axis=1) + 1e-2 * np.abs(g_ref).max()
    assert np.all(err / scale < 2e-3), (err / scale).max()


def test_freeform_pavilion_inflates():
    m = compile_design(freeform_pavilion(), "draft")
    b = VbdBackend(m, SolverConfig(device="cpu", tier=TIERS["draft"]))
    for _ in range(60):
        b.step(1 / 60)
    r = b.read()
    assert np.all(np.isfinite(r.positions))
    assert r.chambers[0, 0] > 600 and r.chambers[1, 0] > 400     # pump on the ring, arch fed by the valve
    assert m.stitch_gap(r.positions).max() < 5e-3
