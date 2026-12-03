#!/bin/bash
#SBATCH --job-name=redo-2020-gap
#SBATCH --partition=gpu,gpu_a100
#SBATCH --account=bjey-tgirails
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gpus-per-task=1
#SBATCH --cpus-per-task=6
#SBATCH --mem=96G
#SBATCH --time=02:00:00
#SBATCH --exclude=rails08,rails12
# One-off: the 36 tiles (31 never attempted + 5 qa_only from aborted chunks 258/270/365/392/660)
# missing from the 2020 RAILS run per jobs/progress.py. Single task, no sharding.
set -euo pipefail
source /projects/bjey/isaaccorley/ftw-rails-inference/jobs/env.sh
ftw_preflight "redo2020gap-${SLURM_JOB_ID}"
"$ENV_DIR/bin/python" -u "$INF/stream.py" --year 2020 \
  --index-dir "$INDEX_DIR" --keep-list "$HANDOFF_DIR/keep_2020.txt" \
  --tiles-file "$R/manifests/redo_2020_gap.txt" \
  --onnx "$MODEL" --out-root "$OUT_ROOT" \
  --shard 0 --num-shards 1 \
  --patch 1536 --overlap 0.5 --batch 8 --nodata-fill window31 \
  --require-gpu "$REQ_GPU" --prefetch 3 --tile-workers 3 --band-workers 16 --writers 3 \
  --on-stale error --stats-file "$LOG_DIR/stats-2020-redo-gap.jsonl"
echo "REDO_GAP_DONE 2020"
