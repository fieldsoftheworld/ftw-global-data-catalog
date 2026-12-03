"""Validate every COG of one year before upload; write a JSONL sidecar.

Per tile: COG + QA present, GDAL opens it, 2 Byte bands, LAYOUT=COG, ZSTD,
5 overview levels, QA fingerprint equals the pinned one; plus size, sha256,
CRS and geotransform (reused for STAC file:size/file:checksum/proj:*).
Resumable: tiles already in the sidecar are skipped.
Usage: python validate_year.py YEAR OUT.jsonl [WORKERS]
"""

import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import rasterio
from osgeo import gdal

gdal.UseExceptions()
R = Path("/projects/bjey/isaaccorley/ftw-rails-inference")
FP = "f353f46673dc5859"


def check(args):
    year, tk = args
    z, g = tk[:2], tk.split("_")[0][:3]
    cog = R / f"out/raster/{year}/zone={z}/gzd={g}/{tk}/{tk}.tif"
    qa = R / f"out/_qa/{year}/{tk}.json"
    rec = {"tile": tk, "errors": []}
    err = rec["errors"]
    if not cog.is_file() or not qa.is_file():
        err.append("missing cog or qa")
        return rec
    try:
        fp = json.loads(qa.read_text())["prov"]["fingerprint"]
        if fp != FP:
            err.append(f"fingerprint {fp}")
        ds = gdal.Open(str(cog))
        st = ds.GetMetadata("IMAGE_STRUCTURE")
        if st.get("LAYOUT") != "COG":
            err.append(f"layout {st.get('LAYOUT')}")
        if st.get("COMPRESSION") != "ZSTD":
            err.append(f"compression {st.get('COMPRESSION')}")
        if ds.RasterCount != 2:
            err.append(f"bands {ds.RasterCount}")
        for i in range(1, ds.RasterCount + 1):
            b = ds.GetRasterBand(i)
            if gdal.GetDataTypeName(b.DataType) != "Byte":
                err.append(f"band{i} type")
            if b.GetOverviewCount() != 5:
                err.append(f"band{i} overviews {b.GetOverviewCount()}")
        rec["shape"] = [ds.RasterYSize, ds.RasterXSize]
        rec["transform"] = list(ds.GetGeoTransform())
        ds = None
        with rasterio.open(cog) as rd:  # osgeo's PROJ can't open this env's proj.db
            rec["epsg"] = rd.crs.to_epsg() if rd.crs else None
        if not rec["epsg"]:
            err.append("no epsg")
        h = hashlib.sha256()
        with cog.open("rb") as f:
            for chunk in iter(lambda: f.read(16 << 20), b""):
                h.update(chunk)
        rec["size"] = cog.stat().st_size
        rec["sha256"] = h.hexdigest()
    except Exception as e:  # report, don't abort the scan
        err.append(f"{type(e).__name__}: {e}")
    return rec


def main():
    year, out = int(sys.argv[1]), Path(sys.argv[2])
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    keep = (R / f"inputs/handoff/keep_{year}.txt").read_text().split()
    seen = set()
    if out.exists():
        seen = {json.loads(line)["tile"] for line in out.read_text().splitlines() if line}
    todo = [(year, tk) for tk in keep if tk not in seen]
    print(f"{year}: {len(keep)} tiles, {len(seen)} already checked, {len(todo)} to go", flush=True)
    bad = 0
    with out.open("a") as f, ProcessPoolExecutor(workers) as ex:
        for n, rec in enumerate(ex.map(check, todo, chunksize=4), 1):
            f.write(json.dumps(rec) + "\n")
            if rec["errors"]:
                bad += 1
                print("BAD", rec["tile"], rec["errors"], flush=True)
            if n % 500 == 0:
                f.flush()
                print(f"  {n}/{len(todo)} checked, {bad} bad", flush=True)
    recs = [json.loads(line) for line in out.read_text().splitlines() if line]
    nbad = sum(1 for r in recs if r["errors"])
    ok = len({r["tile"] for r in recs}) == len(keep) and nbad == 0
    print(f"{'VALIDATE_OK' if ok else 'VALIDATE_FAIL'} {year}: {len(recs)} records, {nbad} bad", flush=True)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
