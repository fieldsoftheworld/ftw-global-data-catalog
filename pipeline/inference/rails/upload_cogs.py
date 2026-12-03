"""Upload one year's validated COGs to raster/{year}/zone=ZZ/gzd=GZD/{tile}/{tile}.tif on Source.

Overwrites what is there (user ruling 2026-11-07 for 2022: old COGs outdated, no backup).
Uses pipeline/s3_put_retry.upload (per-part retries, publish.py Content-Type).
Resumable: a tile is skipped when the remote ETag already equals the local multipart ETag.
Sharded: tiles[i::n] for SLURM_ARRAY_TASK_ID=i of n. Appends one JSON line per tile to OUT.
Usage: python upload_cogs.py YEAR OUT.jsonl SHARD NSHARDS [TILES...]
"""

import hashlib
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import boto3
from botocore.config import Config

REPO = Path("/u/isaaccorley/github/ftw-global-data-catalog")
sys.path.insert(0, str(REPO / "pipeline"))
from s3_put_retry import PART, upload, with_retries  # noqa: E402

R = Path("/projects/bjey/isaaccorley/ftw-rails-inference")
# Direct S3 (UPLOAD_PROFILE set, e.g. isaac-taylor-geospatial: IAM user with Source Coop
# write on ftw/global-data-2e/*) or the data.source.coop proxy (default, source-coop creds).
PROFILE = os.environ.get("UPLOAD_PROFILE", "")
if PROFILE:
    BUCKET, PREFIX, ENDPOINT, REGION = "us-west-2.opendata.source.coop", "ftw/global-data-2e", None, "us-west-2"
else:
    BUCKET, PREFIX, ENDPOINT, REGION = "ftw", "global-data-2e", "https://data.source.coop", "us-east-1"


def local_etag(p: Path) -> str:
    md5s = []
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(PART), b""):
            md5s.append(hashlib.md5(chunk).digest())
    # upload() is always multipart, so even a 1-part object gets md5(md5)-1, not a plain md5.
    return f"{hashlib.md5(b''.join(md5s)).hexdigest()}-{len(md5s)}"


def main():
    year, out, shard, nshards = int(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
    tiles = sys.argv[5:] or sorted((R / f"inputs/handoff/keep_{year}.txt").read_text().split())
    tiles = tiles[shard::nshards]
    s3 = boto3.Session(profile_name=PROFILE or "source-coop").client(
        "s3", endpoint_url=ENDPOINT, region_name=REGION,
        config=Config(retries={"max_attempts": 10, "mode": "adaptive"}, max_pool_connections=64),
    )
    print(f"{year} shard {shard}/{nshards}: {len(tiles)} tiles -> s3://{BUCKET}/{PREFIX} "
          f"({PROFILE or 'source-coop proxy'})", flush=True)
    t0, nbytes, fails = time.time(), 0, 0
    with out.open("a") as log:
        for i, tk in enumerate(tiles, 1):
            z, g = tk[:2], tk.split("_")[0][:3]
            rel = f"raster/{year}/zone={z}/gzd={g}/{tk}/{tk}.tif"
            src, key = R / "out" / rel, f"{PREFIX}/{rel}"
            rec = {"tile": tk, "key": key}
            try:
                etag = local_etag(src)
                try:
                    head = s3.head_object(Bucket=BUCKET, Key=key)
                    remote = head["ETag"].strip('"')
                except s3.exceptions.ClientError:  # 404 (or 403: no GetObject) -> upload
                    remote = None
                if remote == etag:
                    rec["status"] = "skip"
                else:
                    t = time.time()
                    upload(s3, src, BUCKET, key, workers=16)
                    got = with_retries(lambda: s3.head_object(Bucket=BUCKET, Key=key), "head")["ETag"].strip('"')
                    rec.update(status="ok" if got == etag else "etag_mismatch", sec=round(time.time() - t, 1))
                    nbytes += src.stat().st_size
                rec["etag"] = etag
            except Exception as e:  # log and move on; a rerun retries it
                rec.update(status="fail", error=f"{type(e).__name__}: {e}")
            if rec["status"] not in ("ok", "skip"):
                fails += 1
                print("FAIL", json.dumps(rec), flush=True)
            log.write(json.dumps(rec) + "\n")
            log.flush()
            if i % 25 == 0:
                el = time.time() - t0
                print(f"  {i}/{len(tiles)}  {nbytes / el / 1e6:.0f} MB/s  fails {fails}", flush=True)
    print(f"{'UPLOAD_OK' if fails == 0 else 'UPLOAD_FAIL'} shard {shard}: {len(tiles)} tiles, {fails} fails, "
          f"{nbytes / 1e9:.1f} GB in {(time.time() - t0) / 60:.1f} min", flush=True)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
