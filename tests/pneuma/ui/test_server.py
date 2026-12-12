"""HTTP layer: the same commands over /api/command, frames over /api/frame."""
import json
import urllib.error
import urllib.request

import pytest

from pneuma_app.ui.server import serve_in_thread


@pytest.fixture(scope="module")
def base():
    httpd = serve_in_thread(port=0)
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.app.sim.stop_thread()


def post(base, cmd, args=None):
    req = urllib.request.Request(base + "/api/command", data=json.dumps({"cmd": cmd, "args": args or {}}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return json.load(e)


def get(base, path):
    with urllib.request.urlopen(base + path) as r:
        return r.read()


def test_index_and_vendor_served(base):
    assert b"importmap" in get(base, "/")
    assert len(get(base, "/vendor/three/three.module.min.js")) > 100_000


def test_path_traversal_blocked(base):
    with pytest.raises(urllib.error.HTTPError):
        get(base, "/../model.py")


def test_command_roundtrip_and_frame_topology_cache(base):
    st = json.loads(get(base, "/api/state"))
    assert st["design"]["chambers"]
    out = post(base, "add_chamber", {"plan": [[0, 3], [1, 3]]})
    assert out["ok"] and out["result"]["chamber"]
    f = json.loads(get(base, "/api/frame"))
    assert "indices" in f and f["rev"] == out["rev"]
    f2 = json.loads(get(base, f"/api/frame?rev={f['rev']}"))
    assert "indices" not in f2 and f2["positions"]


def test_errors_are_structured(base):
    out = post(base, "add_flap", {"a": "x", "b": "y"})
    assert out == {"ok": False, "code": "E-UI-0006", "error": "no airbeam 'x'"}
    assert post(base, "sim", {"action": "dance"})["code"] == "E-UI-0015"
    assert post(base, "sim", {"action": "run"})["result"]["running"] is True
