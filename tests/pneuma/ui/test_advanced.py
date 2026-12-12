"""Advanced shapes: curved/free spines, tapers, cross-sections, point attachments, scalloped edges."""
import pytest

from pneuma_app.ui.fakesim import FakeSim, section_point
from pneuma_app.ui.model import CommandError, CommandStore, content_hash


def store_with(points=None, **kw):
    s = CommandStore()
    if points:
        s.execute("add_chamber", {"points": points, **kw})
    else:
        s.execute("add_chamber", {"plan": [[0, 0], [1, 0.5], [2, 0]], **kw})
    return s


def test_smooth_spine_passes_through_control_points_and_is_denser():
    s = store_with(smooth=True)
    rib = s.design["ribs"]["beam1"]
    assert len(rib["spine"]) > 3
    xy = [p[:2] for p in rib["spine"]]
    for cp in rib["ui"]["points"]:
        assert min(abs(a - cp[0]) + abs(b - cp[1]) for a, b in xy) < 1e-9


def test_free_spine_with_taper():
    pts = [[0, 0, 0.1, 0.1], [1, 0, 0.8, 0.2], [2, 0, 0.1, 0.1]]
    s = store_with(points=pts, smooth=True)
    rib = s.design["ribs"]["beam1"]
    assert rib["ui"]["mode"] == "free"
    assert max(rib["radius"]) == pytest.approx(0.2) and min(rib["radius"]) == pytest.approx(0.1)
    assert max(p[2] for p in rib["spine"]) == pytest.approx(0.8, abs=0.02)


def test_switch_arch_to_free_keeps_shape():
    s = store_with(arch_height=1.0)
    before = [p[:] for p in s.design["ribs"]["beam1"]["spine"]]
    s.execute("set", {"ref": "ribs/beam1", "path": "ui.mode", "value": "free"})
    after = s.design["ribs"]["beam1"]["spine"]
    # control points keep their arch height (sampled spine is piecewise-linear in between)
    assert after[0][2] == pytest.approx(before[0][2]) and max(p[2] for p in after) == pytest.approx(max(p[2] for p in before), rel=0.05)


def test_set_points_and_rejects():
    s = store_with()
    s.execute("set_points", {"rib": "beam1", "points": [[0, 0, 0.1, 0.1], [1, 1, 0.1, 0.15]]})
    assert s.design["ribs"]["beam1"]["ui"]["plan"] == [[0, 0], [1, 1]]
    h = content_hash(s.design)
    with pytest.raises(CommandError):
        s.execute("set_points", {"rib": "beam1", "points": [[0, 0, 0.1, 0.1]]})
    with pytest.raises(CommandError):
        s.execute("set_points", {"rib": "beam1", "points": [[0, 0, 0.1, 0.1], [1, 0, 0.1, -1]]})
    assert content_hash(s.design) == h


def test_section_edit_validated():
    s = store_with()
    s.execute("set", {"ref": "ribs/beam1", "path": "section.shape", "value": "pillow"})
    s.execute("set", {"ref": "ribs/beam1", "path": "section.aspect", "value": 1.8})
    assert s.issues() == []
    with pytest.raises(CommandError):
        s.execute("set", {"ref": "ribs/beam1", "path": "section.shape", "value": "hexagon"})
    s.execute("set", {"ref": "ribs/beam1", "path": "section.aspect", "value": 9})
    assert "E-DOC-0106" in {i["code"] for i in s.issues()}


def test_superellipse_section_extents():
    u, v = section_point(0.0, 0.3, 0.1, 2.0)
    assert (u, v) == pytest.approx((0.3, 0.0))
    u, v = section_point(3.14159265 / 4, 0.2, 0.2, 12.0)  # boxy: corner close to (a, b)
    assert u > 0.18 and v > 0.18


def test_flap_points_and_scallop_mesh():
    s = CommandStore()
    s.execute("new", {"template": "curved_canopy"})
    assert s.issues() == []
    fl = s.design["flaps"]["flap1"]
    assert fl["attach"] == {"mode": "points", "count": 6} and fl["free_edge"]["shape"] == "scallop"
    sim = FakeSim(s)
    sim.action("inflate_all")
    f = sim.latest()
    assert "flaps/flap1" in f["entities"]
    s.execute("set", {"ref": "flaps/flap1", "path": "attach.count", "value": 1})
    assert "E-DOC-0305" in {i["code"] for i in s.issues()}
    with pytest.raises(CommandError):
        s.execute("set", {"ref": "flaps/flap1", "path": "attach.mode", "value": "glue"})


def test_old_documents_are_migrated():
    s = CommandStore()
    s.execute("new", {"template": "multi_chamber_arch"})
    d = s.design
    for rib in d["ribs"].values():
        rib.pop("section"); rib["ui"].pop("points"); rib["ui"].pop("mode"); rib["ui"].pop("smooth")
    for fl in d["flaps"].values():
        fl.pop("attach"); fl.pop("free_edge"); fl["a"].pop("side"); fl["b"].pop("side")
    s2 = CommandStore()
    s2.execute("load_design", {"design": d})
    assert s2.issues() == []
    assert s2.design["ribs"]["beam1"]["section"]["shape"] == "circle"
