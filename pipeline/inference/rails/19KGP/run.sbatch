#!/bin/bash
#SBATCH --job-name=ftw-cogs-19KGP
#SBATCH --partition=gpu,gpu_a100
#SBATCH --account=bjey-tgirails
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gpus-per-task=1
#SBATCH --cpus-per-task=6
#SBATCH --mem=96G
#SBATCH --time=01:00:00
#SBATCH --exclude=rails04,rails08,rails09,rails12,rails14
# One frozen tile list per array task: line N of $JOBLIST (absolute manifest paths) feeds task N.
# 18-tile chunks (~45 min on A100 incl. ~4 min golden) keep tasks under 1 h.
# Submit: YEAR=2021 JOBLIST=.../joblist_2021_c18.txt sbatch --array=0-246 --export=ALL,YEAR,JOBLIST ...
set -euo pipefail
YEAR=2017; D=/projects/bjey/isaaccorley/ftw-rails-inference/debug/19KGP
source /projects/bjey/isaaccorley/ftw-rails-inference/jobs/env.sh
TILES=$D/tiles.txt; NAME=19KGP_0_0-2017-patched
echo "one-tile rerun: Q3 B08 block (8192,3328) nodata-patched, see $D/patch.json"
ftw_preflight "${NAME}-${SLURM_JOB_ID}"
"$ENV_DIR/bin/python" -u "$INF/stream.py" --year "$YEAR" \
  --index-dir "$D/index" --keep-list "$HANDOFF_DIR/keep_${YEAR}.txt" \
  --tiles-file "$TILES" \
  --onnx "$MODEL" --out-root "$OUT_ROOT" \
  --shard 0 --num-shards 1 \
  --patch 1536 --overlap 0.5 --batch 8 --nodata-fill window31 \
  --require-gpu "$REQ_GPU" --prefetch 3 --tile-workers 3 --band-workers 16 --writers 3 \
  --on-stale error --stats-file "$LOG_DIR/stats-${NAME}.jsonl"
echo "SHARD_DONE $YEAR $NAME"
