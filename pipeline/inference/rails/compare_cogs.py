"""Pixel-compare re-run COGs against production COGs. Usage: compare_cogs.py YEAR TILES_FILE NEW_ROOT PROD_ROOT OUT_JSON"""
import json, sys
import numpy as np, rasterio
from rasterio.windows import Window
year, tiles, new_root, prod_root, out = sys.argv[1:6]
rows, ok_all = [], True
for tk in open(tiles).read().split():
    rel = f"raster/{year}/zone={tk[:2]}/gzd={tk[:3]}/{tk}/{tk}.tif"
    with rasterio.open(f"{new_root}/{rel}") as a, rasterio.open(f"{prod_root}/{rel}") as b:
        assert a.shape == b.shape and a.count == b.count and a.transform == b.transform, tk
        mx, n, gt1, s = [0] * a.count, 0, [0] * a.count, [0.0] * a.count
        for r0 in range(0, a.height, 2048):
            w = Window(0, r0, a.width, min(2048, a.height - r0))
            d = np.abs(a.read(window=w).astype(np.int16) - b.read(window=w).astype(np.int16))
            n += d[0].size
            for i in range(a.count):
                mx[i] = max(mx[i], int(d[i].max())); gt1[i] += int((d[i] > 1).sum()); s[i] += float(d[i].sum())
        row = {"tile": tk, "max": mx, "mean": [x / n for x in s], "frac_gt1": [x / n for x in gt1],
               "identical": all(m == 0 for m in mx), "ok": all(m <= 1 for m in mx)}
    ok_all &= row["ok"]; rows.append(row); print(json.dumps(row), flush=True)
json.dump({"ok": ok_all, "rows": rows}, open(out, "w"), indent=1)
print("ALL_OK" if ok_all else "MISMATCH")
