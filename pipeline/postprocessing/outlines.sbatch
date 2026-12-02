#!/bin/bash
#SBATCH --job-name=pp-outlines
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=24G
#SBATCH --time=08:00:00
#SBATCH --output=pp-outlines-%A_%a.out
#
# outlines.py over one shard of a tile list; the array index is the shard and NSHARDS the number
# of shards, so a single task can be rerun alone (--array=14). Tiles whose outline is current
# are skipped. Sizing (fbp 0.3.0 run_windowed, one worker): worst peak + ~15%, kept tight so more
# tasks fit per node. 6 dense 2025 tiles peaked at 9.9-20.3 GB (38NLH highest), 18-33 min a tile,
# ~1 core busy. Rerun a shard that OOMs alone with a larger --mem (--array=14 --mem=28G).
#
#   sbatch --array=0-99%50 --export=ALL,YEAR=2025,NSHARDS=100,OUT=$OUT,SCORES=$SCORES,\
#     INDEX_DIR=$INDEX,TILES=$PWD/tiles.txt pipeline/postprocessing/outlines.sbatch
# The QA context reads CDSE EODATA: set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY first.
set -euo pipefail
: "${YEAR:?}" "${NSHARDS:?}" "${OUT:?run root}" "${SCORES:?score root}" \
  "${INDEX_DIR:?holds tile_index_{year}*.parquet}" "${TILES:?tile list}"
REPO="${REPO:-$SLURM_SUBMIT_DIR}"
PY="${PY:-$REPO/.venv/bin/python}"
cd "$REPO/pipeline/postprocessing"
"$PY" -u -W ignore outlines.py --year "$YEAR" --scores "$SCORES" --out-root "$OUT/outlines" \
  --index-dir "$INDEX_DIR" --tile-list "$TILES" --workers 1 \
  --shard "${SLURM_ARRAY_TASK_ID:-0}" --num-shards "$NSHARDS"
