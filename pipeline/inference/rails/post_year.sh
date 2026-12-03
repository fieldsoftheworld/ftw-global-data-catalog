#!/bin/bash
# After a year's inference drains, run the 2020 chain: validate -> index -> headers -> finalize
# (QA sync + evidence) -> upload to Source (overwrite, direct S3). Each step afterok on the last,
# so a VALIDATE_FAIL (missing/bad tile) stops everything before the upload.
# Usage: YEAR=2019 jobs/post_year.sh   (run in the background from anywhere)
set -euo pipefail
: "${YEAR:?}"
R=/projects/bjey/isaaccorley/ftw-rails-inference; cd $R
LOG=$R/logs/post_${YEAR}.log
say() { echo "$(date -u +%FT%TZ) $*" | tee -a "$LOG"; }
while [ -n "$(squeue -h -u $USER -n ftw-cogs-$YEAR 2>/dev/null)" ]; do sleep 300; done
# Count keep-list tiles with a COG (not a glob: some tile keys are not *_0_0).
want=$(wc -l < inputs/handoff/keep_$YEAR.txt)
have=$(while read -r t; do [ -e "out/raster/$YEAR/zone=${t:0:2}/gzd=${t:0:3}/$t/$t.tif" ] && echo; done < inputs/handoff/keep_$YEAR.txt | wc -l)
say "$YEAR inference queue empty: $have / $want COGs"
[ "$have" -ge "$want" ] || { say "STOP $YEAR: missing $((want - have)) COGs, not submitting QA/upload"; exit 1; }
v=$(sbatch --parsable --export=ALL,YEAR=$YEAR jobs/validate_year.sbatch)
i=$(sbatch --parsable --dependency=afterok:$v --export=ALL,YEAR=$YEAR jobs/index_year.sbatch)
h=$(sbatch --parsable --dependency=afterok:$i --export=ALL,YEAR=$YEAR jobs/handoff_headers.sbatch)
f=$(sbatch --parsable --dependency=afterok:$h --export=ALL,YEAR=$YEAR jobs/finalize_handoff.sbatch)
u=$(sbatch --parsable --dependency=afterok:$f --array=0-15 \
  --export=ALL,YEAR=$YEAR,NSHARDS=16,UPLOAD_PROFILE=isaac-taylor-geospatial jobs/upload_cogs.sbatch)
say "$YEAR chain: validate $v -> index $i -> headers $h -> finalize $f -> upload $u"
echo "- $(date -u +%FT%H:%MZ) $YEAR post-inference chain (per user: QA + overwrite on Source): validate $v -> index $i -> headers $h -> finalize $f -> upload $u (16 shards, direct S3 isaac-taylor-geospatial)" >> $R/NOTES.md
