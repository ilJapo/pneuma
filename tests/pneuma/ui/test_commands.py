"""A10-T2 / A10-T5 at command level (no graphics): every UI action is a JSON command."""
import json

import pytest

from pneuma_app.ui.fakesim import FakeSim
from pneuma_app.ui.model import COMMANDS, CommandError, CommandStore, content_hash


def u7(store: CommandStore) -> dict:
    """U7 walkthrough: 3 chambers + 2 flaps, built only through commands (what the UI sends)."""
    ids = [store.execute("add_chamber", {"plan": [[-1.5, y], [0, y], [1.5, y]], "radius": 0.12, "arch_height": 1.2})["result"]
           for y in (-1.0, 0.0, 1.0)]
    store.execute("add_flap", {"a": ids[0]["rib"], "b": ids[1]["rib"]})
    store.execute("add_flap", {"a": ids[1]["rib"], "b": ids[2]["rib"], "span_a": [0.2, 0.8]})
    return {"ids": ids}


def test_u7_walkthrough_is_valid():
    s = CommandStore()
    u7(s)
    d = s.design
    assert len(d["chambers"]) == 3 and len(d["ribs"]) == 3 and len(d["flaps"]) == 2
    assert s.issues() == []
    json.dumps(d)  # stays plain JSON


def test_spine_is_arched_and_rests_on_ground():
    s = CommandStore()
    r = s.execute("add_chamber", {"plan": [[0, 0], [2, 0]], "radius": 0.1, "arch_height": 1.0})["result"]
    spine = s.design["ribs"][r["rib"]]["spine"]
    assert spine[0][2] == pytest.approx(0.1) and spine[-1][2] == pytest.approx(0.1)


def test_undo_redo_restores_exact_design():
    s = CommandStore()
    hashes = [content_hash(s.design)]
    u7(s)
    s.execute("set", {"ref": "flaps/flap1", "path": "ease", "value": 0.05})
    s.execute("set", {"ref": "ribs/beam2", "path": "radius", "value": 0.2})
    final = content_hash(s.design)
    n = len(s._undo)
    for _ in range(n):
        assert s.execute("undo")["result"] is True
    assert content_hash(s.design) == hashes[0]
    for _ in range(n):
        s.execute("redo")
    assert content_hash(s.design) == final


def test_delete_cascades_and_validates():
    s = CommandStore()
    u7(s)
    gone = s.execute("delete", {"ref": "ribs/beam2"})["result"]
    assert "chambers/c2" in gone and "flaps/flap1" in gone and "flaps/flap2" in gone
    assert len(gone) == len(set(gone))
    assert s.issues() == []


@pytest.mark.parametrize("cmd,args,code", [
    ("add_chamber", {"plan": [[0, 0]]}, "E-UI-0001"),
    ("add_chamber", {"plan": [[0, 0], [1, 0]], "radius": -1}, "E-UI-0005"),
    ("add_flap", {"a": "beam1", "b": "beam1"}, "E-UI-0007"),
    ("add_flap", {"a": "nope", "b": "beam1"}, "E-UI-0006"),
    ("set", {"ref": "ribs/beam1", "path": "nope", "value": 1}, "E-UI-0011"),
    ("set", {"ref": "ribs/beam1", "path": "id", "value": "x"}, "E-UI-0010"),
    ("add_valve", {"a": "c1", "b": "zz"}, "E-UI-0009"),
    ("new", {"template": "zz"}, "E-UI-0013"),
    ("frobnicate", {}, "E-UI-0000"),
    ("add_chamber", {"bogus": 1}, "E-UI-0004"),
])
def test_rejected_commands_leave_design_untouched(cmd, args, code):
    s = CommandStore()
    s.execute("add_chamber", {"plan": [[0, 0], [1, 0]]})
    before = content_hash(s.design)
    with pytest.raises(CommandError) as e:
        s.execute(cmd, args)
    assert e.value.code == code
    assert content_hash(s.design) == before


def test_validation_flags_problems():
    s = CommandStore()
    s.execute("add_chamber", {"plan": [[0, 0], [1, 0]], "pump": False, "fabric": "ripstop-nylon-40d"})
    codes = {i["code"] for i in s.issues()}
    assert {"W-DOC-0202", "W-DOC-0104"} <= codes
    s.execute("add_chamber", {"plan": [[0, 1], [1, 1]]})
    s.execute("add_flap", {"a": "beam1", "b": "beam2"})
    s.execute("set", {"ref": "flaps/flap1", "path": "a.span", "value": [0.8, 0.2]})
    assert "E-DOC-0302" in {i["code"] for i in s.issues()}


def test_fabric_preset_switch_and_choice():
    s = CommandStore()
    s.execute("add_chamber", {"plan": [[0, 0], [1, 0]]})
    s.execute("set", {"ref": "ribs/beam1", "path": "fabric_id", "value": "pvc-polyester-650"})
    assert "pvc-polyester-650" in s.design["fabrics"]
    s.execute("set", {"ref": "fabrics/pvc-polyester-650", "path": "k_warp", "value": 1.0})
    s.execute("set", {"ref": "fabrics/pvc-polyester-650", "path": "preset", "value": "tpu-film-0.3"})
    assert s.design["fabrics"]["pvc-polyester-650"]["kind"] == "film"


@pytest.mark.parametrize("tpl", ["balloon", "multi_chamber_arch", "drop_stitch_raft"])
def test_templates_valid_and_simulate(tpl):
    s = CommandStore()
    s.execute("new", {"template": tpl})
    assert [i for i in s.issues() if i["severity"] == "error"] == []
    sim = FakeSim(s)
    sim.action("run")
    for _ in range(240):
        sim.tick(1 / 60)
    f = sim.latest()
    assert f["nverts"] > 0 and len(f["entities"]) == len(s.design["ribs"]) + len(s.design["flaps"])
    for cid in s.design["chambers"]:
        assert f["telemetry"][f"chamber.{cid}.p"] >= 0


def test_controls_override_target_latest_wins():
    s = CommandStore()
    s.execute("new", {"template": "balloon"})
    sim = FakeSim(s)
    s.execute("set_controls", {"values": {"chamber.c1.target": 1000.0}})
    s.execute("set_controls", {"values": {"chamber.c1.target": 500.0}})
    sim.action("run")
    for _ in range(1200):
        sim.tick(1 / 60)
    assert sim.p["c1"] == pytest.approx(500.0, rel=0.02)


def test_command_list_is_stable():
    assert {"add_chamber", "add_flap", "add_valve", "add_pump", "set", "set_plan", "delete",
            "undo", "redo", "new", "load_design", "get_design", "set_controls", "validate"} <= set(COMMANDS)
