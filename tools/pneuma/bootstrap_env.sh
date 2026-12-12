#!/usr/bin/env bash
# Idempotent environment setup for Pneuma development and tests.
#
#   tools/pneuma/bootstrap_env.sh              core only: numpy + pytest + pyyaml (all the core needs)
#   tools/pneuma/bootstrap_env.sh --solver     also scipy + warp-lang (VBD solver, A05)
#   tools/pneuma/bootstrap_env.sh --blender    also bpy (only for the optional Blender front-end A15)
#   tools/pneuma/bootstrap_env.sh --system-libs  ONLY installs the apt libraries bpy needs (root), then exits
#
# Creates ./.venv (with system site packages) unless VIRTUAL_ENV is already active.
set -euo pipefail
cd "$(dirname "$0")/../.."

want_solver=0; want_blender=0; want_libs=0
for a in "$@"; do
  case "$a" in
    --solver) want_solver=1 ;;
    --blender) want_blender=1 ;;
    --system-libs) want_libs=1 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

if [ "$want_libs" = 1 ]; then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
    libegl1 libgl1 libopengl0 libxkbcommon0 libxi6 libxxf86vm1 libxfixes3 libxrender1 libsm6 libgomp1 \
    mesa-vulkan-drivers libvulkan1
  echo "system libraries installed"
  exit 0
fi

if [ -z "${VIRTUAL_ENV:-}" ]; then
  [ -d .venv ] || python3 -m venv --system-site-packages .venv
  # shellcheck disable=SC1091
  . .venv/bin/activate
fi

python -m pip install -q --upgrade pip
python -m pip install -q "numpy>=1.26" pytest pyyaml
[ "$want_solver" = 1 ] && python -m pip install -q scipy warp-lang
[ "$want_blender" = 1 ] && python -m pip install -q "bpy==5.3.0"

python - <<'PY'
import importlib, sys
print("python", sys.version.split()[0])
for m in ("numpy", "pytest", "yaml", "scipy", "warp", "bpy"):
    try:
        mod = importlib.import_module(m)
        print(f"  {m:6s} {getattr(mod, '__version__', 'ok')}")
    except Exception:
        print(f"  {m:6s} (not installed)")
PY
echo "bootstrap done"
