#!/bin/bash
# Assemble handoff_out/$YEAR, sync QA jsons, and upload run evidence to the private bucket.
# Mirrors the 2021/2022 handoff (NOTES.md 2026-11-09): same evidence/ layout, same bucket,
# same isaac-taylor-geospatial profile. Run after index_year.sbatch + handoff_headers.sbatch
# for $YEAR both completed (handoff_out/$YEAR/raster_headers_$YEAR.jsonl must exist).
# Usage: YEAR=2020 sbatch --dependency=afterok:<headers_jobid> --export=ALL,YEAR jobs/finalize_handoff.sbatch
#SBATCH --job-name=ftw-finalize
#SBATCH --account=bjey-tgirails
#SBATCH --partition=cpu,cpu_amd
#SBATCH -c4
#SBATCH --mem=8G
#SBATCH --time=02:00:00
#SBATCH --output=logs/ftw-finalize-%j.out
set -euo pipefail
: "${YEAR:?}"
cd /projects/bjey/isaaccorley/ftw-rails-inference
PY=/projects/bjey/isaaccorley/s2-mosaics-fix/env/bin/python
REPO=/u/isaaccorley/github/ftw-global-data-catalog
PROFILE=isaac-taylor-geospatial
BUCKET=s3://ftw-outlines-676206917878/infer-2017-2023-v1

PART=$REPO/staging-data/index/.parts/raster_$YEAR.parquet
test -f "$PART"
"$PY" -u jobs/patch_s3href.py "$PART"

mkdir -p "handoff_out/$YEAR"
cp -p "$PART" "handoff_out/$YEAR/index_part_raster_$YEAR.parquet"
cp -p "logs/validate_$YEAR.jsonl" "handoff_out/$YEAR/validate_$YEAR.jsonl"
test -f "handoff_out/$YEAR/raster_headers_$YEAR.jsonl"
echo "HANDOFF_OUT_ASSEMBLED $YEAR"
ls -la "handoff_out/$YEAR"

echo "=== syncing QA jsons ==="
AWS_PROFILE=$PROFILE aws s3 sync "out/_qa/$YEAR/" "$BUCKET/_qa/$YEAR/" --no-progress
LOCAL_N=$(find "out/_qa/$YEAR" -name '*.json' | wc -l)
LOCAL_B=$(find "out/_qa/$YEAR" -name '*.json' -printf '%s\n' | awk '{s+=$1} END{print s}')
REMOTE_N=$(AWS_PROFILE=$PROFILE aws s3 ls "$BUCKET/_qa/$YEAR/" | wc -l)
REMOTE_B=$(AWS_PROFILE=$PROFILE aws s3 ls "$BUCKET/_qa/$YEAR/" --summarize | awk '/Total Size/{print $3}')
echo "QA_SYNC $YEAR: local $LOCAL_N files / $LOCAL_B B, remote $REMOTE_N files / $REMOTE_B B"
[ "$LOCAL_N" = "$REMOTE_N" ] && [ "$LOCAL_B" = "$REMOTE_B" ] && echo "QA_SYNC_OK" || { echo "QA_SYNC_MISMATCH"; exit 3; }

echo "=== uploading run evidence ==="
EV="$BUCKET/_evidence/$YEAR"
INF=/u/isaaccorley/github/ftw-gdc-rails-22afeb9/pipeline/inference/production/20261102
AWS_PROFILE=$PROFILE aws s3 cp "$INF/SHA256SUMS" "$EV/snapshot/SHA256SUMS"
AWS_PROFILE=$PROFILE aws s3 cp "$INF/provenance.json" "$EV/snapshot/provenance.json"
AWS_PROFILE=$PROFILE aws s3 cp "inputs/handoff/handoff.json" "$EV/inputs/handoff.json"
AWS_PROFILE=$PROFILE aws s3 cp "inputs/handoff/keep_$YEAR.txt" "$EV/inputs/keep_$YEAR.txt"
AWS_PROFILE=$PROFILE aws s3 cp "inputs/handoff/existing_$YEAR.json" "$EV/inputs/existing_$YEAR.json"
AWS_PROFILE=$PROFILE aws s3 sync "manifests/" "$EV/manifests/" \
  --exclude '*' \
  --include "joblist_${YEAR}*.txt" \
  --include "shard_${YEAR}_*of32.txt" \
  --include "redo_${YEAR}_gap.txt" \
  --include "c18_y${YEAR}/*" \
  --include "c18_y${YEAR}_aws/*" \
  --include "y${YEAR}/*" \
  --include "shards.json" \
  --include "shards_v2.json" \
  --no-progress
AWS_PROFILE=$PROFILE aws s3 sync "handoff_out/$YEAR/" "$EV/handoff_out/" --no-progress
echo "EVIDENCE_UPLOAD_DONE $YEAR"
AWS_PROFILE=$PROFILE aws s3 ls "$EV/" --recursive | wc -l
