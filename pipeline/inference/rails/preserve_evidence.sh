#!/bin/bash
# Before restarting a killed shard: move partial .stage-/.tmp- COGs and copy QA-only sidecars into
# evidence/ (run.py deletes partials on rewrite; RAILS.md says keep them). Usage: preserve_evidence.sh YEAR SHARD
set -euo pipefail
Y=$1; S=$(printf %02d $2); R=/projects/bjey/isaaccorley/ftw-rails-inference
E=$R/evidence/$Y/shard$S-$(date +%Y%m%dT%H%M%S); n=0
while read -r tk; do
  d=$R/out/raster/$Y/zone=${tk:0:2}/gzd=${tk:0:3}/$tk; q=$R/out/_qa/$Y/$tk.json
  for f in "$d/$tk.tif".stage-* "$d/$tk.tif".tmp-*; do [ -e "$f" ] || continue
    mkdir -p "$E/$tk"; mv "$f" "$E/$tk/"; n=$((n+1)); done
  if [ -e "$q" ] && [ ! -e "$d/$tk.tif" ]; then mkdir -p "$E/$tk"; cp -p "$q" "$E/$tk/"; n=$((n+1)); fi
  [ -e "$d/$tk.tif" ] && [ ! -e "$q" ] && { echo "STOP: COG without QA $tk — reconcile before restart"; exit 4; }
done < $R/manifests/shard_${Y}_${S}of32.txt
echo "preserved $n files -> $E"
