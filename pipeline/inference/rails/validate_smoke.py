"""Smoke acceptance: 2 uint8 bands, 2.5 m grid, scale 1/255, pinned tags, matching QA; H100 vs A100 diff."""
import glob, json, sys
import numpy as np, rasterio

root = sys.argv[1]
want = {"prov_model_sha256": "d14285f91870a79833aac3529650f385afec605ed415acdf2227a02a0a88d036",
        "prov_code_sha256": "876718a6d18bc77cbc8bcb36eefbcd9cf7e06deb8e2173ccd1412414c61d9820",
        "patch": "1536", "overlap": "0.5", "tf32": "0", "cuda_sync": "1", "nodata_fill": "window31",
        "prov_batch": "8", "prov_fingerprint": "f353f46673dc5859"}
ok, arrs = True, []
for c in sorted(glob.glob(f"{root}/*/raster/2022/*/*/*/*.tif")):
    jid = c[len(root) + 1:].split("/")[0]; tk = c.rsplit("/", 1)[1][:-4]
    with rasterio.open(c) as ds:
        t = ds.tags()
        checks = {"count2": ds.count == 2, "uint8": set(ds.dtypes) == {"uint8"},
                  "res2.5": tuple(round(r, 6) for r in ds.res) == (2.5, 2.5),
                  "scale": all(abs(s - 1 / 255) < 1e-9 for s in ds.scales),
                  "tiled": ds.profile.get("tiled", False), "overviews": bool(ds.overviews(1)),
                  **{k: t.get(k) == v for k, v in want.items()}}
        arrs.append(ds.read())
        print(jid, tk, ds.shape, ds.crs, ds.descriptions, t.get("prov_gpu"))
    q = json.load(open(f"{root}/{jid}/_qa/2022/{tk}.json"))
    checks["qa_tile"] = q["tile_key"] == tk
    checks["qa_fp"] = q["prov"]["fingerprint"] == want["prov_fingerprint"]
    bad = [k for k, v in checks.items() if not v]
    ok &= not bad
    print("  ", "PASS" if not bad else f"FAIL {bad}", "| qa field_mean", round(q["out"]["field_mean"], 4))
if len(arrs) == 2:
    d = np.abs(arrs[0].astype(np.int16) - arrs[1].astype(np.int16))
    print(f"H100 vs A100 same tile: max {d.max()} frac>0 {(d > 0).mean():.2e} frac>1 {(d > 1).mean():.2e}")
print("SMOKE_VALID" if ok else "SMOKE_INVALID")
