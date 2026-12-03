"""Rewrite 2017 Q3 19KGP_0_0 B08 with its undecodable block(s) set to nodata, and build a
one-tile index that points Q3 b08 at the patched file. Source: CDSE product, byte-identical
to the mirror (sha256 ff5eda66...), whose block at row 8192, col 3328 fails to decode."""
import hashlib, json, sys
import numpy as np, pyarrow as pa, pyarrow.parquet as pq, rasterio
from rasterio.io import MemoryFile
D = sys.argv[1]
src = f"{D}/Q3_b08.tif"; dst = f"{D}/19KGP_0_0_2017_Q3_B08_nodata-patched.tif"
with rasterio.open(src) as ds:
    prof = ds.profile; arr = np.full((ds.height, ds.width), -32768, np.int16); bad = []
    for _, w in ds.block_windows(1):
        try: arr[w.row_off:w.row_off + w.height, w.col_off:w.col_off + w.width] = ds.read(1, window=w)
        except Exception: bad.append([w.row_off, w.col_off, w.height, w.width])
print("undecodable blocks (row, col, h, w):", bad)
# Other 15 bands at the same block: are they valid data there?
r, c, h, w = bad[0]
for q in ("Q1", "Q2", "Q3", "Q4"):
    for b in ("b04", "b03", "b02", "b08"):
        if (q, b) == ("Q3", "b08"): continue
        with rasterio.open(f"{D}/{q}_{b}.tif") as o:
            x = o.read(1, window=((r, r + h), (c, c + w)))
            print(q, b, "valid frac in block", round(float((x != -32768).mean()), 4))
prof.update(driver="COG", compress="DEFLATE", predictor=2, blocksize=256)
for k in ("blockxsize", "blockysize", "tiled", "interleave"): prof.pop(k, None)
with rasterio.open(dst, "w", **prof) as out:
    out.write(arr, 1)
    out.update_tags(FTW_PATCH=f"blocks {bad} undecodable in CDSE Sentinel-2_mosaic_2017_Q3_19KGP_0_0/B08.tif "
                    "(sha256 ff5eda660747697b90ddedf0390880164ddd307e56efaabc724632af53f52305); set to nodata -32768")
with rasterio.open(dst) as chk:
    full = chk.read(1)
    assert chk.transform == prof["transform"] and chk.crs == prof["crs"] and chk.nodata == -32768
    assert np.array_equal(full, arr)
size = len(open(dst, "rb").read()); sha = hashlib.sha256(open(dst, "rb").read()).hexdigest()
t = pq.read_table("/projects/bjey/isaaccorley/ftw-rails-inference/inputs/index/tile_index_2017.parquet")
rows = [x for x in t.to_pylist() if x["tile_key"] == "19KGP_0_0"]
for x in rows:
    if x["quarter"] == "Q3":
        x["b08_href"], x["b08_size"] = f"file://{dst}", size
import os; os.makedirs(f"{D}/index", exist_ok=True)
pq.write_table(pa.Table.from_pylist(rows, schema=t.schema), f"{D}/index/tile_index_2017.parquet")
json.dump({"patched": dst, "sha256": sha, "size": size, "bad_blocks": bad,
           "source_sha256": "ff5eda660747697b90ddedf0390880164ddd307e56efaabc724632af53f52305"},
          open(f"{D}/patch.json", "w"), indent=1)
print("wrote", dst, size, sha[:16], "| index rows", len(rows))
