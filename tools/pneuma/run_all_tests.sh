#!/usr/bin/env bash
# Run the Pneuma test suite. Exit code != 0 on any failure.
#
#   tools/pneuma/run_all_tests.sh               unit + scenario tests (CPU, no GPU, no bpy)
#   tools/pneuma/run_all_tests.sh --gpu         also tests marked `gpu` (needs CUDA)
#   Extra arguments after `--` go to pytest, e.g.  run_all_tests.sh -- -k fake -x
set -uo pipefail
cd "$(dirname "$0")/../.."
[ -z "${VIRTUAL_ENV:-}" ] && [ -f .venv/bin/activate ] && . .venv/bin/activate

markers="not gpu and not blender"; extra=()
while [ $# -gt 0 ]; do
  case "$1" in
    --gpu) markers="not blender" ;;
    --) shift; extra=("$@"); break ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

rc=0
python tools/pneuma/gen_schema.py --check || rc=1
python -m pytest -m "$markers" "${extra[@]}" || rc=1
[ "$rc" = 0 ] && echo "ALL GREEN" || echo "FAILURES (exit $rc)"
exit "$rc"
