"""UI document -> core Design translation, and the real-solver loop behind the HTTP server."""
import json
import time
import urllib.request

import numpy as np
import pytest

from pneuma_app.ui.bridge import to_core
from pneuma_app.ui.model import TEMPLATES, CommandStore


def _store(template):
    s = CommandStore()
    s.execute("new", {"template": template})
    return s


@pytest.mark.parametrize("template", sorted(TEMPLATES))
def test_templates_translate_and_compile(template):
    from pneuma.mesh import compile_design
    s = _store(template)
    tr = to_core(s.design, s.controls)
    assert tr.design.validate() == []
    m = compile_design(tr.design, "draft")
    assert m.n_vertices > 0
    # every airbeam and flap of the UI becomes a solver entity with the same id
    assert set(m.entity_vertices) == set(s.design["ribs"]) | set(s.design["flaps"])
    assert np.isfinite(m.x0).all()


def test_mapping_details():
    s = _store("multi_chamber_arch")
    tr = to_core(s.design, s.controls)
    d = tr.design
    rib = s.design["ribs"]["beam1"]
    assert d.tubes["beam1"].chamber == rib["chamber_id"]
    # arch feet on the ground are anchored, pumps aim at the chamber target
    assert {"beam1__foot_start", "beam1__foot_end"} <= set(d.anchors)
    assert d.pumps["pump2"].p_max == pytest.approx(3000.0)
    assert d.valves["valve1"].kind == "check"
    # flaps become membranes sewn continuously
    assert d.membranes["flap1"].attach_a == "continuous"
    # a live target overrides the stored one
    tr2 = to_core(s.design, {"chamber.c1.target": 1234.0})
    assert tr2.design.pumps["pump1"].p_max == pytest.approx(1234.0)


def test_advanced_mapping():
    s = _store("curved_canopy")
    tr = to_core(s.design, s.controls)
    mb = tr.design.membranes["flap1"]
    assert mb.attach_a == pytest.approx([i / 5 for i in range(6)])          # 6 tacks
    sec = s.design["ribs"]["beam1"]["section"]                               # ellipse 1.4 wide
    t = tr.design.tubes["beam1"]
    assert t.aspect == pytest.approx(1 / sec["aspect"])
    assert t.radius[0] == pytest.approx(s.design["ribs"]["beam1"]["radius"][0] * sec["aspect"])
    codes = {n["code"] for n in tr.notes}
    assert {"W-SIM-0002", "W-SIM-0003"} <= codes                              # pillow section, scallops


def test_valve_to_atmosphere_is_a_leak():
    s = _store("balloon")
    s.execute("add_valve", {"a": "c1", "b": "atm"})
    d = to_core(s.design).design
    assert "valve1" in d.leaks and not d.valves


def test_real_backend_over_http():
    pytest.importorskip("warp")
    from pneuma_app.ui.server import serve_in_thread
    h = serve_in_thread(template="balloon", backend="real")
    port = h.server_address[1]
    try:
        def get(p):
            return json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}{p}").read())

        def post(cmd, args):
            r = urllib.request.Request(f"http://127.0.0.1:{port}/api/command", data=json.dumps({"cmd": cmd, "args": args}).encode(),
                                       headers={"Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(r).read())

        assert get("/api/state")["backend"]["kind"] == "real"
        deadline = time.time() + 30
        while get("/api/frame")["nverts"] == 0:
            assert time.time() < deadline
            time.sleep(0.1)
        post("sim", {"action": "inflate_all"})
        deadline = time.time() + 300
        while True:
            f = get("/api/frame")
            if f["status"]["phase"] == "equilibrium-done":
                break
            assert f["status"]["phase"] != "error", f["status"]
            assert time.time() < deadline
            time.sleep(0.2)
        assert f["telemetry"]["chamber.c1.p"] == pytest.approx(3000.0, rel=0.05)
        assert f["telemetry"]["sim.maxtension"] > 0
        assert not f["fake"]
        post("sim", {"action": "run"})
        time.sleep(1.0)
        assert get("/api/frame")["telemetry"]["sim.t"] > 0
        post("sim", {"action": "tier", "tier": "interactive"})
        assert get("/api/state")["backend"]["tier"] == "interactive"
    finally:
        h.app.sim.stop_thread()
        h.shutdown()
