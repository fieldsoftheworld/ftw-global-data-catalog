"""Rewrite s3_href in a raster index part to the AWS-published bucket form, in place.

tools/build_raster_index.py writes s3_href as s3://ftw/global-data-2e/... (the write-side
bucket/prefix). The AWS coordinator's own index uses the public bucket
s3://us-west-2.opendata.source.coop/ftw/global-data-2e/... instead; the 2021/2022 handoffs
were patched to match "in sync with theirs" before being staged. href (https) is untouched.

Usage: python patch_s3href.py staging-data/index/.parts/raster_YEAR.parquet
"""
import sys
from pathlib import Path

import pyarrow.parquet as pq
import pyarrow.compute as pc

OLD = "s3://ftw/global-data-2e/"
NEW = "s3://us-west-2.opendata.source.coop/ftw/global-data-2e/"

path = Path(sys.argv[1])
table = pq.read_table(path)
col = table["s3_href"]
if not pc.all(pc.starts_with(col, OLD)).as_py():
    raise SystemExit(f"{path}: not every s3_href starts with {OLD!r}; refusing to patch")
patched = pc.replace_substring(col, OLD, NEW)
table = table.set_column(table.schema.get_field_index("s3_href"), "s3_href", patched)
pq.write_table(table, path, compression="zstd")
print(f"PATCHED {path}: {table.num_rows} rows, s3_href -> {NEW}...", flush=True)
