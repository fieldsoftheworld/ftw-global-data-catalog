"""Header sidecar for one year straight from the local COGs, rows from the year's index part.
Writes handoff_out/{year}/raster_headers_{year}.jsonl (same records as local_headers.py).
Usage: python handoff_headers.py YEAR"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
REPO = Path("/u/isaaccorley/github/ftw-global-data-catalog")
sys.path.insert(0, str(REPO / "tools"))
import build_raster_items as b  # noqa: E402
import duckdb  # noqa: E402
R = Path("/projects/bjey/isaaccorley/ftw-rails-inference")

def one(row):
    y, t = row["year"], row["tile_key"]
    h = b.read_header(str(R / "out" / b.cog_key(y, t, "grouped")))
    h |= {"year": y, "tile_key": t, "layout": "grouped"}
    bad = b.header_deviations(row, h)
    if bad:
        h["deviations"] = bad
    return h

year = int(sys.argv[1])
part = REPO / f"staging-data/index/.parts/raster_{year}.parquet"
rows = [dict(zip(("year", "tile_key", "epsg"), r)) for r in duckdb.sql(
    f"select year, tile_key, epsg from '{part}' order by tile_key").fetchall()]
out = R / f"handoff_out/{year}/raster_headers_{year}.jsonl"
out.parent.mkdir(parents=True, exist_ok=True)
nbad = 0
with out.open("w") as f, ProcessPoolExecutor(16) as ex:
    for h in ex.map(one, rows, chunksize=16):
        nbad += bool(h.get("deviations"))
        if h.get("deviations") and nbad <= 5:
            print("DEV", h["tile_key"], h["deviations"], flush=True)
        f.write(json.dumps(h, sort_keys=True) + "\n")
print(f"HEADERS_DONE {len(rows)} written, {nbad} with deviations", flush=True)
