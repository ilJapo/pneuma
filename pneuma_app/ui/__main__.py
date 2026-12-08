"""``python -m pneuma_app.ui [--port 8765] [--template multi_chamber_arch] [--backend auto|real|fake] [--tier draft]``

Starts the local UI server and opens the browser. With ``--backend real`` (default when NVIDIA Warp is
installed) the 3D view runs the pneuma simulation core; ``--backend fake`` keeps the kinematic stand-in.
"""
from __future__ import annotations

import argparse
import logging
import webbrowser

from .model import TEMPLATES
from .server import serve


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pneuma_app.ui", description="Pneuma designer (local web UI)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--template", default="multi_chamber_arch", choices=sorted(TEMPLATES) + ["empty"])
    ap.add_argument("--backend", default="auto", choices=["auto", "real", "fake"],
                    help="real = pneuma core (needs warp-lang); fake = kinematic preview; auto = real if available")
    ap.add_argument("--tier", default="draft", choices=["draft", "interactive", "reference"],
                    help="mesh/solver quality for the real backend (changeable from the UI)")
    ap.add_argument("--device", default="auto", help="auto | cpu | cuda:0")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    httpd = serve(a.host, a.port, "" if a.template == "empty" else a.template, backend=a.backend, tier=a.tier,
                  device=a.device)
    app = httpd.app  # type: ignore[attr-defined]
    url = f"http://{a.host}:{httpd.server_address[1]}/"
    if app.backend == "real":
        print(f"Pneuma on {url}  (backend: pneuma core, vbd-warp, tier {a.tier}, device {a.device})")
    else:
        print(f"Pneuma on {url}  (fake backend: shapes are illustrative, not physics)")
        if app.backend_note:
            print("  " + app.backend_note)
    if not a.no_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.sim.stop_thread()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
