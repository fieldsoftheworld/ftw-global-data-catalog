"""Validate smoke COGs: structure, 2.5 m grid, uint8 x2 with scale 1/255, provenance, QA pair,
and a block-wise diff between the H100 and A100 outputs of the same tile. Run on a compute node.

Usage: python check_smoke.py SMOKE_ROOT
"""

import glob
import json
import os
import sys

import numpy as np
import rasterio
from rasterio.windows import Window

sys.path.insert(0, os.environ["INF"])
import cog_checks  # noqa: E402

EXPECT = {"prov_model_sha256": os.environ["MODEL_SHA"], "prov_code_sha256": os.environ["CODE_SHA"],
          "patch": "1536", "overlap": "0.5", "tf32": "0", "cuda_sync": "1", "nodata_fill": "window31",
          "prov_batch": "8"}

root = sys.argv[1]
cogs = sorted(glob.glob(f"{root}/*/raster/2022/*/*/*/*.tif"))
ok = True
for c in cogs:
    jid = c[len(root) + 1:].split("/")[0]
    tk = os.path.basename(c)[:-4]
    with rasterio.open(c) as ds:
        t = ds.tags()
        errs = cog_checks.layout_errors(ds, os.path.getsize(c)) + cog_checks.level_errors(c)
        res_ok = all(abs(r - 2.5) < 1e-9 for r in ds.res)
        scale_ok = all(abs(s - 1 / 255) < 1e-9 for s in ds.scales)
        epsg_ok = ds.crs.to_epsg() == cog_checks.expected_epsg(tk)
        tag_bad = {k: (t.get(k), v) for k, v in EXPECT.items() if t.get(k) != v}
        print(f"[{jid}] {tk} bands={ds.count} {ds.dtypes} res={ds.res} scales={ds.scales} "
              f"epsg={ds.crs.to_epsg()} shape={ds.shape} ovr={ds.overviews(1)} gpu={t.get('prov_gpu')} "
              f"fp={t.get('prov_fingerprint')} size_MB={os.path.getsize(c) / 1e6:.0f}")
    q = json.load(open(f"{root}/{jid}/_qa/2022/{tk}.json"))
    qa_ok = q["tile_key"] == tk and q["prov"]["fingerprint"] == t.get("prov_fingerprint")
    good = (ds.count == 2 and set(ds.dtypes) == {"uint8"} and res_ok and scale_ok and epsg_ok
            and not errs and not tag_bad and qa_ok)
    ok &= good
    print(f"   layout_errors={errs} tag_mismatch={tag_bad} qa_pair={qa_ok} "
          f"field_mean={q['out']['field_mean']:.4f} -> {'PASS' if good else 'FAIL'}")

if len(cogs) == 2:
    mx, n_diff, n_gt1, n = 0, 0, 0, 0
    with rasterio.open(cogs[0]) as a, rasterio.open(cogs[1]) as b:
        for r0 in range(0, a.height, 4096):
            w = Window(0, r0, a.width, min(4096, a.height - r0))
            d = np.abs(a.read(window=w).astype(np.int16) - b.read(window=w).astype(np.int16))
            mx = max(mx, int(d.max()))
            n_diff += int((d > 0).sum())
            n_gt1 += int((d > 1).sum())
            n += d.size
    print(f"cross-GPU real tile: max={mx} frac>0={n_diff / n:.2e} frac>1={n_gt1 / n:.2e}")
print("SMOKE_CHECK", "PASS" if ok else "FAIL")
