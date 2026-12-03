"""Download the preserved-AWS COG+QA pairs for one year so they can be validated locally.

Reads inputs/handoff/existing_{year}.json (tile -> {cog: {Key,Size,ETag}, qa: {...}}),
pulls each object from the private bucket into the standard out/ layout, and verifies the
downloaded size matches the recorded one. Resumable: a local file already at the recorded
size is skipped. Does not touch anything outside out/raster/{year} and out/_qa/{year}.

Usage: python fetch_existing.py YEAR [WORKERS]
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import boto3

R = Path("/projects/bjey/isaaccorley/ftw-rails-inference")
BUCKET = "ftw-outlines-676206917878"
PROFILE = "isaac-taylor-geospatial"


def fetch_one(s3, year, tk, rec):
    z, g = tk[:2], tk.split("_")[0][:3]
    cog_path = R / f"out/raster/{year}/zone={z}/gzd={g}/{tk}/{tk}.tif"
    qa_path = R / f"out/_qa/{year}/{tk}.json"
    cog_path.parent.mkdir(parents=True, exist_ok=True)
    qa_path.parent.mkdir(parents=True, exist_ok=True)
    errs = []
    for path, info in ((cog_path, rec["cog"]), (qa_path, rec["qa"])):
        want_size = info["Size"]
        if path.is_file() and path.stat().st_size == want_size:
            continue
        tmp = path.with_suffix(path.suffix + ".part")
        try:
            s3.download_file(BUCKET, info["Key"], str(tmp))
            got_size = tmp.stat().st_size
            if got_size != want_size:
                errs.append(f"{path.name}: size {got_size} != expected {want_size}")
                tmp.unlink(missing_ok=True)
                continue
            tmp.rename(path)
        except Exception as e:
            errs.append(f"{path.name}: {type(e).__name__}: {e}")
            tmp.unlink(missing_ok=True)
    return tk, errs


def main():
    year = int(sys.argv[1])
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 24
    existing = json.loads((R / f"inputs/handoff/existing_{year}.json").read_text())
    sess = boto3.Session(profile_name=PROFILE)
    s3 = sess.client("s3")
    bad = 0
    done = 0
    total = len(existing)
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(fetch_one, s3, year, tk, rec): tk for tk, rec in existing.items()}
        for fut in as_completed(futs):
            tk, errs = fut.result()
            done += 1
            if errs:
                bad += 1
                print("BAD", tk, errs, flush=True)
            if done % 100 == 0:
                print(f"  {done}/{total} ({bad} bad)", flush=True)
    print(f"FETCH_{'OK' if bad == 0 else 'FAIL'} {year}: {done}/{total}, {bad} bad", flush=True)
    sys.exit(0 if bad == 0 else 1)


if __name__ == "__main__":
    main()
