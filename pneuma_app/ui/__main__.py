"""``python -m pneuma_app.ui [--port 8765] [--template multi_chamber_arch] [--no-browser]``

Starts the local UI server (prototype) and opens the browser.
"""
from __future__ import annotations

import argparse
import webbrowser

from .model import TEMPLATES
from .server import serve


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pneuma_app.ui", description="Pneuma UI prototype (fake backend)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--template", default="multi_chamber_arch", choices=sorted(TEMPLATES) + ["empty"])
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    httpd = serve(a.host, a.port, "" if a.template == "empty" else a.template)
    url = f"http://{a.host}:{httpd.server_address[1]}/"
    print(f"Pneuma UI prototype on {url}  (fake backend: shapes are illustrative, not physics)")
    if not a.no_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
