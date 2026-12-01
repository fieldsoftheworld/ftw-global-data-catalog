#!/bin/bash
#SBATCH --job-name=rashid-check
#SBATCH --account=bgtj-tgirails
#SBATCH --partition=cpu_amd,cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=10G
#SBATCH --time=01:00:00
#SBATCH --output=pipeline/rashid-check-%j.out
#
# The Portolan conformance gate over the full raster tree, on a compute node.
#
# `rashid check` is single-threaded and holds every STAC object in memory as
# parsed JSON. On 2026-12-01 the full tree (122,572 json files, 117,023 of
# them items) took 7 min 41 s and peaked at 6.1 GB (sacct MaxRSS) under
# rashid 0.4.0; the same tree under rashid 0.1.8 took 6 h 24 min, and a 4 GB
# limit was OOM-killed. The memory request is that peak plus headroom, and
# `sacct -j $SLURM_JOB_ID --format=MaxRSS,Elapsed` reports what it used.
#
# No network is needed: --no-data skips the byte checks and the schemas are
# bundled, which is what lets this run on a compute node at all.
#
#   sbatch pipeline/rashid_check.sbatch
set -uo pipefail

REPO="${REPO:-$SLURM_SUBMIT_DIR}"
VENV="${VENV:-$REPO/.venv}"
OUT="${OUT:-$REPO/pipeline/rashid-check-$SLURM_JOB_ID.json}"

export TMPDIR="${TMPDIR:-$HOME/tmp}"
mkdir -p "$TMPDIR"

echo "host      $(hostname)"
echo "repo      $REPO"
echo "objects   $(find "$REPO/catalog" -name '*.json' | wc -l) json file(s)"
version="$("$VENV/bin/rashid" --version)" || { echo "no rashid in $VENV (set VENV=)"; exit 2; }
echo "rashid    $version"
# The catalog declares Portolan v0.3.0; an older rashid applies the v0.2 rule
# set and reports errors the v0.3 gate does not have (tests/test_portolan_conformance.py).
case "$version" in
    *"version 0.4."*) ;;
    *) echo "rashid must be >=0.4.0,<0.5.0: pip install 'rashid>=0.4.0,<0.5.0'"; exit 2 ;;
esac

start=$(date +%s)
/usr/bin/time -v "$VENV/bin/rashid" check "$REPO/catalog" \
    --no-data --json --all > "$OUT" 2> "$OUT.time"
rc=$?
end=$(date +%s)

echo "exit      $rc"
echo "elapsed   $((end - start)) s"
grep -E "Maximum resident set size|Elapsed \(wall" "$OUT.time" || true
echo "report    $OUT ($(stat -c %s "$OUT" 2>/dev/null || echo 0) bytes)"
exit "$rc"
