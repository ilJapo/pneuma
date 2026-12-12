#!/usr/bin/env python3
"""Build dist/pneuma.zip, the optional Blender front-end (A15). Stub owned by A00.

The front-end does not exist yet (decision D9: only if you need Blender rendering/animation).
When ``pneuma_blender/`` is present this packs it exactly like the Live Nodes extension in README.md
(``cd pneuma_blender && zip -r ../dist/pneuma.zip . -x '*__pycache__*'``); A15 decides whether the
numpy-only ``pneuma/`` core is bundled too.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "pneuma_blender"
OUT = ROOT / "dist" / "pneuma.zip"


def main() -> int:
    if not SRC.is_dir():
        print("pneuma_blender/ does not exist: the Blender front-end (A15) is optional and not started. Nothing built.")
        return 0
    OUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(SRC.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, p.relative_to(SRC).as_posix())
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
