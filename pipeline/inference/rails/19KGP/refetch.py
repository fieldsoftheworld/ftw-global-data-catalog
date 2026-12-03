"""Re-download 2017 Q3 19KGP_0_0 B08 from CDSE EODATA (profile cdse) and compare with the mirror copy."""
import hashlib, sys
import boto3, duckdb, numpy as np, rasterio
from rasterio.windows import Window
D = sys.argv[1]
con = duckdb.connect(); con.execute("INSTALL httpfs; LOAD httpfs; SET http_retries=20")
row = con.execute("""SELECT source_bucket, source_key, size_bytes, destination_key FROM read_parquet(
 'https://data.source.coop/tge-labs/sentinel-2-quarterly-cloudless-mosaics/manifest/manifest_2017_Q3.parquet')
 WHERE item_id = 'Sentinel-2_mosaic_2017_Q3_19KGP_0_0' AND band = 'B08'""").fetchall()
print("manifest:", row); (bucket, key, size, dest), = row
import os; from botocore.config import Config
s3 = boto3.client("s3", endpoint_url=os.environ.get("EODATA_S3_ENDPOINT", "https://eodata.dataspace.copernicus.eu"), aws_access_key_id=os.environ["EODATA_S3_ACCESS_KEY"], aws_secret_access_key=os.environ["EODATA_S3_SECRET_KEY"], region_name="default", config=Config(s3={"addressing_style": "path"}))
head = s3.head_object(Bucket=bucket, Key=key); print("cdse size", head["ContentLength"], "etag", head["ETag"], "manifest size", size)
out = f"{D}/cdse_Q3_B08.tif"; s3.download_file(bucket, key, out)
mirror = f"{D}/Q3_b08.tif"
for p in (out, mirror): print(p, hashlib.sha256(open(p, "rb").read()).hexdigest())
with rasterio.open(out) as a, rasterio.open(mirror) as m:
    bad = [w for _, w in a.block_windows(1) if not _ok(a, w)] if False else []
    nbad = 0
    for _, w in a.block_windows(1):
        try: a.read(1, window=w)
        except Exception: nbad += 1
    print("cdse undecodable blocks:", nbad)
    full_a = a.read(1)
    diff_blocks = []
    for _, w in m.block_windows(1):
        try: mb = m.read(1, window=w)
        except Exception: diff_blocks.append((w.row_off, w.col_off, "undecodable")); continue
        ab = full_a[w.row_off:w.row_off+w.height, w.col_off:w.col_off+w.width]
        if not np.array_equal(ab, mb): diff_blocks.append((w.row_off, w.col_off, int((ab != mb).sum())))
    print("blocks differing mirror vs cdse:", diff_blocks)
    print("profile equal:", {k: (a.profile[k], m.profile[k]) for k in a.profile if a.profile[k] != m.profile.get(k)})
