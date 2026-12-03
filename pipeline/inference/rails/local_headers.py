"""Write build_raster_items' header sidecar for one year from the local COGs (same fields
as `headers`, which reads over /vsicurl; layout 'grouped' = the published key).
Usage: python local_headers.py YEAR"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
REPO = Path("/u/isaaccorley/github/ftw-global-data-catalog")
sys.path.insert(0, str(REPO / "tools"))
import build_raster_items as b  # noqa: E402
import duckdb  # noqa: E402
OUT = Path("/projects/bjey/isaaccorley/ftw-rails-inference/out")

def one(row):
    y, t = row["year"], row["tile_key"]
    h = b.read_header(str(OUT / b.cog_key(y, t, "grouped")))
    h |= {"year": y, "tile_key": t, "layout": "grouped"}
    bad = b.header_deviations(row, h)
    if bad:
        h["deviations"] = bad
    return h

year = int(sys.argv[1])
rows = [dict(zip(("year", "tile_key", "epsg"), r)) for r in duckdb.sql(
    f"select year, tile_key, epsg from '{REPO}/staging-data/index/raster.parquet' where year={year}").fetchall()]
side = b.SIDECAR
side.parent.mkdir(parents=True, exist_ok=True)
done = b.load_sidecar(side)
todo = [r for r in rows if (r["year"], r["tile_key"]) not in done]
print(len(rows), "rows", len(todo), "todo", flush=True)
nbad = 0
with side.open("a") as f, ProcessPoolExecutor(16) as ex:
    for i, h in enumerate(ex.map(one, todo, chunksize=16), 1):
        nbad += bool(h.get("deviations"))
        if h.get("deviations") and nbad <= 5:
            print("DEV", h["tile_key"], h["deviations"], flush=True)
        f.write(json.dumps(h, sort_keys=True) + "\n")
print(f"HEADERS_DONE {len(todo)} written, {nbad} with deviations", flush=True)
