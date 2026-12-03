#!/bin/bash
# Upload one year's COGs to Source (overwrite). Usage:
#   YEAR=2022 NSHARDS=16 sbatch --array=0-15 --export=ALL,YEAR,NSHARDS jobs/upload_cogs.sbatch
#   direct S3 instead of the proxy: add UPLOAD_PROFILE=isaac-taylor-geospatial (and to --export)
#SBATCH --job-name=ftw-upload
#SBATCH --account=bjey-tgirails
#SBATCH --partition=cpu,cpu_amd
#SBATCH -c4
#SBATCH --mem=4G
#SBATCH --time=24:00:00
#SBATCH --output=logs/ftw-upload-%A_%a.out
set -euo pipefail
: "${YEAR:?}" "${NSHARDS:?}"
cd /projects/bjey/isaaccorley/ftw-rails-inference
export PATH=$HOME/.local/bin:$PATH  # source-coop credential_process
/projects/bjey/isaaccorley/s2-mosaics-fix/env/bin/python -u jobs/upload_cogs.py "$YEAR" \
  "logs/upload_${YEAR}_${SLURM_ARRAY_TASK_ID}.jsonl" "$SLURM_ARRAY_TASK_ID" "$NSHARDS" ${TILES:-}
