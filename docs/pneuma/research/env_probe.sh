#!/usr/bin/env bash
# Feasibility probe for the planning phase: can agents in a cloud container
# (CPU only, Python 3.13) run headless Blender (bpy) and NVIDIA Warp on CPU?
set -u
REPO="$(git rev-parse --show-toplevel)"   # run this script from inside the repository
SP="${SP:-$(mktemp -d)}"   # scratch dir for the venv
cd "$SP" || exit 1
python3 -m venv --system-site-packages "$SP/venv" || { echo "venv failed"; exit 1; }
. "$SP/venv/bin/activate"

echo "== pip install warp-lang scipy =="
( time pip install --quiet warp-lang scipy ) 2>&1 | tail -8

echo "== pip install bpy==5.3.0 =="
( time pip install --quiet "bpy==5.3.0" ) 2>&1 | tail -8

python - <<'EOF'
import sys
print('python', sys.version.split()[0])
try:
    import bpy; print('bpy OK', bpy.app.version_string)
except Exception as e:
    print('bpy import FAILED:', repr(e)[:300])
try:
    import warp as wp; wp.config.quiet = True; wp.init(); print('warp', wp.__version__, [str(d) for d in wp.get_devices()])
except Exception as e:
    print('warp FAILED:', repr(e)[:300])
EOF
echo '== Warp CPU micro-benchmark (kernels must live in a .py file) =='
python "$REPO/docs/pneuma/research/warp_cpu_bench.py"

echo "== existing Live Nodes test suite (headless bpy) =="
cd "$REPO" && ( time timeout 900 python tests/run_tests.py ) 2>&1 | tail -25
echo "== probe done =="
