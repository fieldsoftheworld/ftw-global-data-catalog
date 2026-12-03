#!/bin/bash
#SBATCH --job-name=ftw-verify
#SBATCH --partition=gpu_a100
#SBATCH --account=bjey-tgirails
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gpus-per-task=1
#SBATCH --cpus-per-task=6
#SBATCH --mem=96G
#SBATCH --time=02:00:00
#SBATCH --exclude=rails08,rails12
# One frozen tile list per array task: line N of $JOBLIST (absolute manifest paths) feeds task N.
# Submit: YEAR=2021 JOBLIST=.../joblist_2021.txt sbatch --array=0-127 --export=ALL,YEAR,JOBLIST ...
set -euo pipefail
: "${YEAR:?}" "${JOBLIST:?}"
case "$YEAR" in 2022|2021|2020|2019|2017) ;; *) echo "year $YEAR not in RAILS scope"; exit 2 ;; esac
source /projects/bjey/isaaccorley/ftw-rails-inference/jobs/env.sh
TILES=$(sed -n "$((SLURM_ARRAY_TASK_ID + 1))p" "$JOBLIST")
[ -s "$TILES" ] || { echo "FATAL no manifest for task $SLURM_ARRAY_TASK_ID in $JOBLIST"; exit 2; }
NAME=$(basename "$TILES" .txt)
echo "manifest $TILES ($(wc -l < "$TILES") tiles) sha256 $(sha256sum "$TILES" | cut -c1-16)"
ftw_preflight "${NAME}-${SLURM_ARRAY_JOB_ID}-${SLURM_ARRAY_TASK_ID}"
"$ENV_DIR/bin/python" -u "$INF/stream.py" --year "$YEAR" \
  --index-dir "$INDEX_DIR" --keep-list "$HANDOFF_DIR/keep_${YEAR}.txt" \
  --tiles-file "$TILES" \
  --onnx "$MODEL" --out-root "$R/verify/2022-shard04" \
  --shard 0 --num-shards 1 \
  --patch 1536 --overlap 0.5 --batch 8 --nodata-fill window31 \
  --require-gpu "$REQ_GPU" --prefetch 3 --tile-workers 3 --band-workers 16 --writers 3 \
  --on-stale error --stats-file "$LOG_DIR/stats-verify-${NAME}.jsonl"
echo "SHARD_DONE $YEAR $NAME"
