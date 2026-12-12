"""A00-T6: the core imports numpy only (so it also runs in Blender's Python)."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN = ("warp", "scipy", "bpy", "torch", "triton", "msgpack")


def test_core_modules_do_not_import_heavy_dependencies():
    code = (
        f"import sys; sys.path.insert(0, {str(ROOT)!r})\n"
        "import pneuma.contracts, pneuma.contracts_v1, pneuma.frames, pneuma.errors, pneuma.doc, pneuma.solver.fake, pneuma.testing.conformance\n"
        f"bad = [m for m in {FORBIDDEN!r} if m in sys.modules]\n"
        "print(','.join(bad)); sys.exit(1 if bad else 0)"
    )
    r = subprocess.run([sys.executable, "-I", "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, f"forbidden modules imported: {r.stdout.strip()} {r.stderr.strip()}"
