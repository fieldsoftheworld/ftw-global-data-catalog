#!/bin/bash
# Build index part raster_$YEAR.parquet from local COGs (r2 footprints + cropland = the keep-list's).
#SBATCH --job-name=ftw-index
#SBATCH --account=bjey-tgirails
#SBATCH --partition=cpu,cpu_amd
#SBATCH -c16
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH --output=/projects/bjey/isaaccorley/ftw-rails-inference/logs/ftw-index-%j.out
set -euo pipefail
: "${YEAR:?}"
cd /u/isaaccorley/github/ftw-global-data-catalog
K=/projects/bgtj/isaaccorley/keeplist/r2
/projects/bjey/isaaccorley/s2-mosaics-fix/env/bin/python -u tools/build_raster_index.py --years "$YEAR" \
  --cog-root /projects/bjey/isaaccorley/ftw-rails-inference/out/raster --layout hive \
  --footprints $K/tile_footprints.parquet --cropland $K/global_cropland.parquet --workers 16
echo INDEX_DONE
