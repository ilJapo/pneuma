"""A00-T3 (Design JSON round trip + stable hash), validation, codec errors, commands, SimModel."""

import json
import re
from pathlib import Path

import pytest

import pneuma.contracts_v1 as c
from pneuma.errors import PneumaError
from pneuma.testing.conformance import make_sphere_model

CONTRACTS_MD = Path(__file__).resolve().parents[2] / "docs" / "pneuma" / "CONTRACTS.md"


def _md_example() -> str:
    text = CONTRACTS_MD.read_text(encoding="utf-8")
    m = re.search(r"```json\n(\{\"version\".*?)\n```", text, re.S)
    assert m, "the JSON example is missing from CONTRACTS.md"
    return m.group(1)


def _rich_design() -> c.Design:
    """Every entity kind, to exercise the whole codec (two chambers joined by a flap, U7)."""
    f = c.Fabric("nylon", "film", 2.0e4, 2.0e4, 2.0e3, max_strain=0.03)
    return c.Design(
        fabrics={"nylon": f},
        panels={"flap": c.Panel("flap", "nylon", ((0, 0), (0.3, 0), (0.3, 0.1), (0, 0.1)),
                                placement=c.Transform3D((0, 0, 1), (0.7071067811865476, 0.7071067811865476, 0, 0)))},
        ribs={
            "r0": c.Rib("r0", "nylon", "c0", ((0, 0, 0), (1, 0, 0)), (0.1, 0.1), grain="hoop"),
            "r1": c.Rib("r1", "nylon", "c1", ((0, 0.4, 0), (1, 0.4, 0)), (0.1, 0.1)),
        },
        seams={"s0": c.Seam("s0", c.EdgeRef("panels/flap", 3), c.EdgeRef("ribs/r0", 0, "generatrix", 0.0, 1.0), ease=0.002)},
        welds={"w0": c.Weld("w0", c.EdgeRef("ribs/r0", 1, "ring"), c.EdgeRef("ribs/r1", 1, "ring"), 0.01, ("c0", "c1"))},
        chambers={
            "c0": c.Chamber("c0", c.Gas(p_gauge_init=1000.0), ("ribs/r0",)),
            "c1": c.Chamber("c1", c.Gas(n_mol=0.5, p_gauge_init=None, model="polytropic"), ("ribs/r1",)),
        },
        pumps={"p0": c.Pump("p0", "c0", flow=0.002, p_max=3000.0, curve=((0.0, 0.002), (3000.0, 0.0)))},
        valves={"v0": c.Valve("v0", "c0", "c1", 1e-4, "check", 200.0), "v1": c.Valve("v1", "c1", c.ATMOSPHERE, 5e-5)},
        leaks={"l0": c.Leak("l0", "c1", 1e-6)},
        tethers={"t0": c.Tether("t0", c.VertexRef("ribs/r0", 0.5, 0.0), c.VertexRef("ribs/r1", 0.5, 3.14), 0.4, 500.0)},
        anchors={
            "a0": c.Anchor("a0", c.VertexRef("ribs/r0", 0.0), (0.0, 0.0, 0.0)),
            "a1": c.Anchor("a1", c.EdgeRef("ribs/r1", 0, "ring"), "kite_body", 1e4),
        },
        colliders={"floor": c.Collider("floor", "plane", {"normal": (0, 0, 1), "offset": 0.0})},
        scenario=c.Scenario(wind=c.WindSpec(5.0, 90.0, 0.1, 0.2), events=(c.Event(1.0, "chamber.c0.target", 3000.0, 2.0),)),
    )


def test_markdown_example_roundtrips():
    d = c.Design.from_json(_md_example())
    assert d.fabrics["nylon"].id == "nylon"  # the dict key supplies the id
    assert c.Design.from_json(d.to_json()) == d
    assert not [i for i in d.validate() if i.is_error]


def test_rich_design_roundtrip_and_validates():
    d = _rich_design()
    assert c.Design.from_json(d.to_json()) == d
    assert c.Design.from_json(d.to_json(indent=2)) == d
    errors = [i for i in d.validate() if i.is_error]
    assert errors == [], errors


def test_union_fields_decode_to_the_right_type():
    d = c.Design.from_json(_rich_design().to_json())
    assert isinstance(d.anchors["a0"].ref, c.VertexRef) and isinstance(d.anchors["a1"].ref, c.EdgeRef)
    assert d.anchors["a0"].target == (0.0, 0.0, 0.0) and d.anchors["a1"].target == "kite_body"


def test_content_hash_stable_and_key_order_irrelevant():
    d = _rich_design()
    assert d.content_hash() == c.Design.from_json(d.to_json()).content_hash()
    shuffled = json.loads(d.to_json())
    shuffled = dict(reversed(list(shuffled.items())))
    assert c.Design.from_json(json.dumps(shuffled)).content_hash() == d.content_hash()
    other = c.Design.from_json(d.to_json())
    other = c.Design(**{**other.__dict__, "scenario": c.Scenario(atmosphere=90_000.0)})
    assert other.content_hash() != d.content_hash()


def test_hash_ignores_int_vs_float():
    a = c.Fabric("f", "film", 20000, 20000, 2000)
    b = c.Fabric("f", "film", 20000.0, 20000.0, 2000.0)
    assert c.Design(fabrics={"f": a}).content_hash() == c.Design(fabrics={"f": b}).content_hash()


@pytest.mark.parametrize(
    "mutate,code_part",
    [
        (lambda j: j.update(version="9.0"), "newer"),
        (lambda j: j["fabrics"]["nylon"].update(bogus=1), "unknown field"),
        (lambda j: j["fabrics"]["nylon"].update(k_warp="stiff"), "expected a number"),
        (lambda j: j["fabrics"]["nylon"].update(kind="paper"), "not one of"),
        (lambda j: j["fabrics"]["nylon"].pop("k_warp"), "missing required"),
    ],
)
def test_malformed_documents_are_rejected_with_a_code(mutate, code_part):
    j = json.loads(_md_example())
    mutate(j)
    with pytest.raises(PneumaError) as exc:
        c.Design.from_json(json.dumps(j))
    assert exc.value.code == "E-DOC-0904" and code_part in str(exc.value)


def test_not_json_and_non_finite():
    with pytest.raises(PneumaError):
        c.Design.from_json("{nope")
    bad = c.Design(fabrics={"f": c.Fabric("f", "film", float("nan"), 1.0, 1.0)})
    with pytest.raises(PneumaError):
        bad.to_json()


def test_validate_reports_dangling_references_and_bad_ranges():
    d = _rich_design()
    broken = c.Design(**{**d.__dict__,
        "ribs": {"r0": c.Rib("r0", "ghost", "c0", ((0, 0, 0), (1, 0, 0)), (0.1,))},
        "pumps": {"p0": c.Pump("p0", "nowhere")},
        "chambers": {"c0": c.Chamber("c0", c.Gas(), ())},
        "fabrics": {"nylon": c.Fabric("wrong_id", "film", -1.0, 1.0, 1.0)},
    })  # fmt: skip
    codes = {(i.code, i.where) for i in broken.validate()}
    assert ("E-DOC-0901", "ribs/r0") in codes  # unknown fabric
    assert ("E-DOC-0901", "pumps/p0") in codes
    assert ("E-DOC-0905", "chambers/c0") in codes  # no members
    assert ("E-DOC-0902", "fabrics/nylon") in codes  # key != id
    assert ("E-DOC-0903", "fabrics/wrong_id") in codes  # negative stiffness (located by the item's id)
    assert ("E-DOC-0903", "ribs/r0") in codes  # 1 radius for 2 spine points


def test_entity_refs():
    assert c.split_ref(c.entity_ref("ribs", "a")) == ("ribs", "a")
    for bad in ("ribs", "ribs/", "cats/x"):
        with pytest.raises(ValueError):
            c.split_ref(bad)


def test_transform_matrix_is_a_rotation():
    import numpy as np

    m = c.Transform3D((1, 2, 3), (0.7071067811865476, 0, 0, 0.7071067811865476)).to_matrix()
    assert np.allclose(m[:3, :3] @ m[:3, :3].T, np.eye(3)) and abs(np.linalg.det(m[:3, :3]) - 1) < 1e-12
    assert np.allclose(m[:3, :3] @ [1, 0, 0], [0, 1, 0])  # 90 deg about Z


def test_controls_merge_latest_wins_per_key():
    import numpy as np

    a = c.Controls({"x.y": 1.0, "x.z": 2.0}, np.zeros((2, 3), np.float32))
    b = c.Controls({"x.y": 9.0})
    m = a.merged_with(b)
    assert m.values == {"x.y": 9.0, "x.z": 2.0} and m.pin_targets is a.pin_targets


@pytest.mark.parametrize(
    "msg,ok",
    [
        ({"cmd": "pause"}, True),
        ({"cmd": "set_controls", "args": {"values": {"wind.speed": 3}}}, True),
        ({"cmd": "load", "args": {"path": "a.pneuma"}}, True),
        ({"cmd": "load", "args": {"path": "a", "design": {}}}, False),
        ({"cmd": "load", "args": {}}, False),
        ({"cmd": "save", "args": {}}, False),
        ({"cmd": "run", "args": {"fps": "fast"}}, False),
        ({"cmd": "run", "args": {"fps": True}}, False),
        ({"cmd": "nope"}, False),
        ({"cmd": "pause", "args": {"x": 1}}, False),
        ("pause", False),
    ],
)
def test_command_schema(msg, ok):
    assert (c.validate_command(msg) == []) is ok


def test_tiers_are_consistent():
    assert set(c.TIERS) == {"draft", "interactive", "reference"}
    assert all(t.name == k for k, t in c.TIERS.items())
    assert c.TIERS["draft"].max_vertices < c.TIERS["interactive"].max_vertices < c.TIERS["reference"].max_vertices


def test_simmodel_shape_check_catches_problems():
    m = make_sphere_model()
    assert m.check_shapes() == []
    m.faces = m.faces.astype("int64")
    assert any("dtype" in i.message for i in m.check_shapes())
    m = make_sphere_model()
    m.faces[0, 0] = m.n_vertices + 5
    assert any("out of range" in i.message for i in m.check_shapes())
    m = make_sphere_model()
    m.face_dminv = m.face_dminv[:-1]
    assert any("shape" in i.message for i in m.check_shapes())
    with pytest.raises(PneumaError):
        make_sphere_model().require_adjacency()


def test_sphere_fixture_is_sane():
    import math

    import numpy as np

    m = make_sphere_model(n_spheres=1, subdivisions=3, radius=0.25)
    v = np.bincount(m.ch_id, weights=0.0 + np.einsum("ij,ij->i", m.x0[m.faces[:, 0]].astype(float),
        np.cross(m.x0[m.faces[:, 1]].astype(float), m.x0[m.faces[:, 2]].astype(float))) / 6.0)  # fmt: skip
    assert v[0] > 0, "triangles must be outward (V > 0)"
    assert abs(v[0] - 4 / 3 * math.pi * 0.25**3) / (4 / 3 * math.pi * 0.25**3) < 0.01
    assert np.isclose(m.face_area0.sum(), 4 * math.pi * 0.25**2, rtol=0.01)
