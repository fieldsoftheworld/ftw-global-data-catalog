#!/bin/bash
#SBATCH --job-name=ftw-cogs
#SBATCH --partition=gpu,gpu_a100
#SBATCH --account=bjey-tgirails
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gpus-per-task=1
#SBATCH --cpus-per-task=6
#SBATCH --mem=96G
#SBATCH --time=02:00:00  # chunk median 33 min, max 60 (738 chunks); short limit backfills + fails hangs fast
#SBATCH --array=0-31%32
#SBATCH --exclude=rails08,rails12
# One year per submission; 32 frozen disjoint shards of remaining_${YEAR}.txt (RAILS.md template).
# Submit: YEAR=2022 sbatch --export=ALL,YEAR --output=$R/logs/%x-%A_%a.out --error=... ftw-cogs.sbatch
set -euo pipefail
: "${YEAR:?}"
case "$YEAR" in 2022|2021|2020|2019|2017) ;; *) echo "year $YEAR not in RAILS scope"; exit 2 ;; esac
source /projects/bjey/isaaccorley/ftw-rails-inference/jobs/env.sh
NUM_SHARDS=32
ftw_preflight "${YEAR}-${SLURM_ARRAY_JOB_ID}-${SLURM_ARRAY_TASK_ID}"
"$ENV_DIR/bin/python" -u "$INF/stream.py" --year "$YEAR" \
  --index-dir "$INDEX_DIR" --keep-list "$HANDOFF_DIR/keep_${YEAR}.txt" \
  --tiles-file "$HANDOFF_DIR/remaining_${YEAR}.txt" \
  --onnx "$MODEL" --out-root "$OUT_ROOT" \
  --shard "$SLURM_ARRAY_TASK_ID" --num-shards "$NUM_SHARDS" \
  --patch 1536 --overlap 0.5 --batch 8 --nodata-fill window31 \
  --require-gpu "$REQ_GPU" --prefetch 3 --tile-workers 3 --band-workers 16 --writers 3 \
  --on-stale error --stats-file "$LOG_DIR/stats-${YEAR}-${SLURM_ARRAY_TASK_ID}.jsonl"
echo "SHARD_DONE $YEAR $SLURM_ARRAY_TASK_ID"
