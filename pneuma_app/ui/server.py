"""Local UI server: static files + JSON command endpoint + frame polling.

HYPOTHESIS (H6): stdlib ``http.server`` + polling at ~30 Hz is enough for the
v0 skeleton (meshes of a few thousand vertices, one local client). The A10
brief suggests FastAPI + WebSocket; the S0 spike measures whether we need it.
Keeping it stdlib-only means ``python -m pneuma_app.ui`` runs with no pip install.

Endpoints
  GET  /                     -> static/index.html
  GET  /api/state            -> {design, rev, issues, presets, templates, controls, commands}
  GET  /api/frame?rev=N      -> latest frame; topology omitted when the client already has rev N
  POST /api/command          -> body {cmd, args}; reply {ok, result, rev} | {ok: false, code, error}
                                 ``sim`` actions: {cmd: "sim", args: {action: run|pause|reset|step|inflate_all|tier, tier?}}
"""
from __future__ import annotations

import json
import mimetypes
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .fakesim import FakeSim
from .model import COMMANDS, FABRIC_PRESETS, TEMPLATES, CommandError, CommandStore

STATIC = Path(__file__).parent / "static"
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")


def real_backend_available() -> tuple[bool, str]:
    """The real solver needs numpy + NVIDIA Warp (``pip install warp-lang``) and the ``pneuma`` core."""
    try:
        import numpy  # noqa: F401
        import warp  # noqa: F401

        import pneuma.solver.vbd  # noqa: F401
        return True, ""
    except Exception as exc:  # pragma: no cover - depends on the machine
        return False, f"{type(exc).__name__}: {exc}"


class App:
    """Glue between the command store, the simulation and HTTP. Thread-safe via sim.lock (re-entrant).

    ``backend``: "real" = pneuma core (compile + vbd-warp), "fake" = kinematic stand-in (no physics),
    "auto" = real when Warp is installed, else fake."""

    def __init__(self, template: str = "multi_chamber_arch", hz: float = 60.0, start_thread: bool = True,
                 backend: str = "fake", tier: str = "draft", device: str = "auto"):
        self.store = CommandStore()
        self.backend_note = ""
        if backend == "auto":
            ok, why = real_backend_available()
            backend = "real" if ok else "fake"
            self.backend_note = "" if ok else f"real solver not available ({why}); using the fake backend"
        if backend == "real":
            from .realsim import RealSim
            self.sim = RealSim(self.store, tier=tier, device=device)
        else:
            self.sim = FakeSim(self.store)
        self.backend = backend
        if template:
            self.store.execute("new", {"template": template})
        if start_thread:
            self.sim.start_thread(hz)

    def state(self) -> dict[str, Any]:
        with self.sim.lock:
            issues = self.store.issues()
            if self.backend == "real":
                issues += self._sim_notes()
            return {
                "design": self.store.design, "rev": self.store.rev, "backend": self.backend_info(),
                "issues": issues, "controls": self.store.controls,
                "presets": FABRIC_PRESETS, "templates": sorted(TEMPLATES),
                "commands": COMMANDS + ["sim"], "running": self.sim.running,
            }

    def _sim_notes(self) -> list[dict[str, Any]]:
        """Approximations made when the UI document is handed to the solver (W-SIM-xxxx)."""
        from .bridge import to_core
        try:
            return to_core(self.store.design, self.store.controls).notes
        except Exception:  # an invalid design is already reported by store.issues()
            return []

    def backend_info(self) -> dict[str, Any]:
        if self.backend == "real":
            return {"kind": "real", **self.sim.info()}
        return {"kind": "fake", "backend": "fake", "message": self.backend_note}

    def command(self, cmd: str, args: dict[str, Any]) -> dict[str, Any]:
        with self.sim.lock:
            if cmd == "sim":
                try:
                    extra = {k: v for k, v in args.items() if k != "action"}
                    res = self.sim.action(str(args.get("action", "")), **extra)
                except ValueError as exc:
                    raise CommandError("E-UI-0015", str(exc)) from None
                return {"result": res, "rev": self.store.rev}
            out = self.store.execute(cmd, args)
            out["issues"] = self.store.issues()
            return out

    def frame(self, have_rev: int | None) -> dict[str, Any]:
        f = dict(self.sim.latest())
        if have_rev is not None and have_rev == f["rev"]:
            for k in ("indices", "entity_of_vertex", "entities"):
                f.pop(k, None)
        return f


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "PneumaUI/0.1"

        def log_message(self, fmt, *a):  # quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj: Any, code: int = 200) -> None:
            self._send(code, json.dumps(obj).encode(), "application/json")

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/api/state":
                return self._json(app.state())
            if u.path == "/api/frame":
                q = parse_qs(u.query)
                rev = int(q["rev"][0]) if "rev" in q and q["rev"][0].lstrip("-").isdigit() else None
                return self._json(app.frame(rev))
            rel = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
            path = (STATIC / rel).resolve()
            if STATIC.resolve() not in path.parents or not path.is_file():
                return self._send(404, b"not found", "text/plain")
            ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            return self._send(200, path.read_bytes(), ctype)

        def do_POST(self):
            if urlparse(self.path).path != "/api/command":
                return self._send(404, b"not found", "text/plain")
            try:
                n = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(n) or b"{}")
                cmd, args = body.get("cmd"), body.get("args") or {}
                if not isinstance(cmd, str) or not isinstance(args, dict):
                    raise CommandError("E-UI-0016", "body must be {cmd: str, args: object}")
                out = app.command(cmd, args)
                return self._json({"ok": True, **out})
            except CommandError as exc:
                return self._json({"ok": False, "code": exc.code, "error": exc.message}, HTTPStatus.BAD_REQUEST)
            except json.JSONDecodeError:
                return self._json({"ok": False, "code": "E-UI-0017", "error": "invalid JSON"}, HTTPStatus.BAD_REQUEST)

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8765, template: str = "multi_chamber_arch",
          backend: str = "fake", tier: str = "draft", device: str = "auto") -> ThreadingHTTPServer:
    app = App(template=template, backend=backend, tier=tier, device=device)
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    httpd.app = app  # type: ignore[attr-defined]
    return httpd


def serve_in_thread(port: int = 0, template: str = "multi_chamber_arch", backend: str = "fake",
                    tier: str = "draft", device: str = "auto") -> ThreadingHTTPServer:
    httpd = serve(port=port, template=template, backend=backend, tier=tier, device=device)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd
