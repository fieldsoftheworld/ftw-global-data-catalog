#!/bin/bash
#SBATCH --job-name=ftw-smoke
#SBATCH --partition=gpu,gpu_a100
#SBATCH --account=bjey-tgirails
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gpus-per-task=1
#SBATCH --cpus-per-task=6
#SBATCH --mem=96G
#SBATCH --time=03:00:00
# Golden full-tile test, then a one-tile 2022 smoke into a separate output root.
set -euo pipefail
source /projects/bjey/isaaccorley/ftw-rails-inference/jobs/env.sh
ftw_preflight "smoke-${SLURM_JOB_ID}"
"$ENV_DIR/bin/python" -u "$INF/stream.py" --year 2022 \
  --index-dir "$INDEX_DIR" --keep-list "$HANDOFF_DIR/keep_2022.txt" \
  --tiles-file "$HANDOFF_DIR/remaining_2022.txt" \
  --onnx "$MODEL" --out-root "$SMOKE_ROOT/${SLURM_JOB_ID}" \
  --shard 0 --num-shards 8 --limit 1 \
  --patch 1536 --overlap 0.5 --batch 8 --nodata-fill window31 \
  --require-gpu "$REQ_GPU" --prefetch 3 --tile-workers 3 --band-workers 16 --writers 3 \
  --on-stale error --stats-file "$LOG_DIR/stats-smoke-${SLURM_JOB_ID}.jsonl"
echo SMOKE_DONE
