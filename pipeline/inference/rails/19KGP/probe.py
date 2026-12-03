"""Download and fully decode each of the 16 band COGs of one tile; report which fail."""
import sys, urllib.request, traceback
import pyarrow.parquet as pq
from rasterio.io import MemoryFile
import numpy as np
year, tk = sys.argv[1], sys.argv[2]
rows = [r for r in pq.read_table(f"/projects/bjey/isaaccorley/ftw-rails-inference/inputs/index/tile_index_{year}.parquet").to_pylist() if r["tile_key"] == tk]
out = sys.argv[3]
for r in sorted(rows, key=lambda r: r["quarter"]):
    for b in ("b04", "b03", "b02", "b08"):
        url, size = r[f"{b}_href"], int(r[f"{b}_size"])
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ftw-global-data-catalog"})
            data = urllib.request.urlopen(req, timeout=300).read()
            open(f"{out}/{r['quarter']}_{b}.tif", "wb").write(data)
            msg = f"bytes {len(data)} expected {size}"
            with MemoryFile(data) as mf, mf.open() as ds:
                bad = []
                for _, w in ds.block_windows(1):
                    try: ds.read(1, window=w)
                    except Exception as e: bad.append((w.row_off, w.col_off))
                print(r["quarter"], b, "OK" if not bad else f"BAD {len(bad)} blocks e.g. {bad[:5]}", msg, url, flush=True)
        except Exception as e:
            print(r["quarter"], b, "FAIL", type(e).__name__, e, url, flush=True)
