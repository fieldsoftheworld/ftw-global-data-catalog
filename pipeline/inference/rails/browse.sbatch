#!/bin/bash
# 2022 browse products with the repo's pipeline scripts (same as the AWS-published 2024/2025):
#   KIND=overview  -> browse-publish/raster/$YEAR/{overview.tif,thumbnail.webp}
#   KIND=thumbs    -> browse-publish/raster/$YEAR/zone=../gzd=../T/T.thumb.png (array, CHUNK tiles/task)
# Reads the new COGs over HTTPS via the staged index (staging-data/index/raster.parquet).
#SBATCH --job-name=ftw-browse
#SBATCH --account=bjey-tgirails
#SBATCH --partition=cpu,cpu_amd
#SBATCH --output=/projects/bjey/isaaccorley/ftw-rails-inference/logs/ftw-browse-%x-%A_%a.out
set -euo pipefail
: "${YEAR:?}" "${KIND:?}"
R=/projects/bjey/isaaccorley/ftw-rails-inference
E=/projects/bjey/isaaccorley/s2-mosaics-fix/env
REPO=/u/isaaccorley/github/ftw-global-data-catalog
export PATH=$E/bin:$PATH PROJ_DATA=$E/share/proj TZ=UTC GDAL_HTTP_USERAGENT=Mozilla/5.0
export TMPDIR=$R/browse-work/tmp-$KIND-${SLURM_ARRAY_TASK_ID:-0}; mkdir -p "$TMPDIR"; trap 'rm -rf "$TMPDIR"' EXIT
INDEX=$REPO/staging-data/index/raster.parquet
cd $REPO/pipeline
if [[ $KIND == overview ]]; then
  python -u make_overview.py --year "$YEAR" --work $R/browse-work --out $R/browse-publish --index "$INDEX" \
    --zoom 10 --oversample 1.1 --min-prob 0.10 --jobs 16 --keep-scratch --thumbnail
  echo "OVERVIEW-$YEAR-DONE"
else
  python -u make_item_thumbnails.py --year "$YEAR" --out $R/browse-publish --index "$INDEX" \
    --width 512 --min-prob 0.10 --workers 8 --chunk "${CHUNK:-200}" --task "$SLURM_ARRAY_TASK_ID"
  echo "THUMBS-$YEAR-$SLURM_ARRAY_TASK_ID-DONE"
fi
