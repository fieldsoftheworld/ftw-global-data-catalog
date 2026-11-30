"""Cross-zone-v3 IO crop filtering on extracted outline GeoParquet.

Portable local-file runner for the production rule, before simplification.
No cloud writes, repair, latitude exclusion, or experimental area normalization.
"""

import argparse
import hashlib
import json
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import rasterio
import shapely
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds

from io_zone_coverage import merge_labels, source_cells

RULE = {
    "threshold": 0.05,
    "years": [2017, 2020, 2024],
    "eligible_area_m2": [900, 5000000],
    "sampling_m": 2.5,
    "unknown": "retain",
    "invalid": "retain",
    "max_bbox_pixels": 40000000,
}


def measure(geom, source, epsg):
    """Measure the unchanged production pixel-center overlap predicate."""
    xmin, ymin, xmax, ymax = geom.bounds
    width, height = int(np.ceil((xmax - xmin) / 2.5)), int(np.ceil((ymax - ymin) / 2.5))
    if width * height > 40_000_000:
        return None, None, "unknown-large-bounds"
    tr = from_bounds(xmin, ymin, xmax, ymax, width, height)
    inside = rasterize([(geom, 1)], out_shape=(height, width), transform=tr).astype(
        bool
    )
    if not inside.any():
        return None, None, "unknown-empty-grid"
    with WarpedVRT(
        source,
        crs=epsg,
        transform=tr,
        width=width,
        height=height,
        resampling=Resampling.nearest,
    ) as vrt:
        crop, known = vrt.read()
    cf, kf = float(crop[inside].mean()), float(known[inside].mean())
    return cf, kf, "unknown" if kf < 1 else ("remove" if cf < 0.05 else "retain")


@contextmanager
def crop_context(prediction, tile, sources, open_raster=rasterio.open):
    """Build the production crop union and all-vintages known-coverage mask.

    Missing 404/410 cells are recorded. Other read failures stop the run.
    Sources must be immutable during a run; the caller records their identities.
    """
    with rasterio.open(prediction) as ds, MemoryFile() as mem:
        width, height = ds.width // 4, ds.height // 4
        if width < 1 or height < 1 or ds.crs is None:
            raise ValueError("Prediction grid is missing or too small")
        tr = from_bounds(*ds.bounds, width, height)
        bbox = transform_bounds(ds.crs, 4326, *ds.bounds, densify_pts=21)
        crop = np.zeros((height, width), dtype="uint8")
        known = np.ones((height, width), dtype="uint8")
        for year in RULE["years"]:
            labels = np.zeros((height, width), dtype="uint8")
            for cell in source_cells(bbox, int(tile[:2])):
                url = f"https://io-10m-annual-lulc.s3.amazonaws.com/{cell}_{year}.tif"
                try:
                    with (
                        open_raster(url) as src,
                        WarpedVRT(
                            src, crs=ds.crs, transform=tr, width=width, height=height
                        ) as vrt,
                    ):
                        merge_labels(labels, vrt.read(1, masked=True).filled(0))
                    sources.append({"url": url, "status": "read"})
                except rasterio.errors.RasterioIOError as exc:
                    if "404" not in str(exc) and "410" not in str(exc):
                        raise
                    sources.append({"url": url, "status": "missing-retained-unknown"})
            crop |= labels == 5
            known &= labels != 0
        with mem.open(
            driver="GTiff",
            width=width,
            height=height,
            count=2,
            dtype="uint8",
            crs=ds.crs,
            transform=tr,
        ) as output:
            output.write(crop, 1)
            output.write(known, 2)
        with mem.open() as source:
            yield source, ds.crs


def decisions(table, tile, source, crs):
    """Return all-row decisions without modifying geometry or other attributes."""
    epsg = (32700 if tile[2] < "N" else 32600) + int(tile[:2])
    fwd = Transformer.from_crs(4326, epsg, always_xy=True)
    projected = shapely.transform(
        shapely.from_wkb(table["geometry"].to_numpy()), fwd.transform, interleaved=False
    )
    area = shapely.area(projected)
    checked = (area >= 900) & (area <= 5000000)
    valid = np.zeros(len(area), dtype=bool)
    valid[checked] = shapely.is_valid(projected[checked])
    keep = np.ones(len(area), dtype=bool)
    fractions = np.full(len(area), np.nan)
    known = np.full(len(area), np.nan)
    reasons = np.full(len(area), "outside-size-screen", dtype=object)
    reasons[checked & ~valid] = "unknown-invalid"
    reasons[~np.isfinite(area)] = "unknown-area"
    for j in np.flatnonzero(checked & valid):
        cf, kf, decision = measure(projected[j], source, crs)
        fractions[j] = cf if cf is not None else np.nan
        known[j] = kf if kf is not None else np.nan
        reasons[j] = decision
        keep[j] = decision != "remove"
    return keep, fractions, known, reasons


def digest(path):
    """Hash a local file without loading it into memory."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(input_path, prediction, tile, output_dir):
    """Stream one tile; report.json marks successful completion of all outputs."""
    output_dir.mkdir(parents=True, exist_ok=False)
    source_sha = digest(input_path)
    parquet = pq.ParquetFile(input_path)
    source_metadata = parquet.schema_arrow.metadata or {}
    if b"crop_filter" in source_metadata:
        raise ValueError("Expected raw outlines, not already filtered input")
    metadata = {
        "rule": RULE,
        "io_coverage_version": "cross-zone-v3",
        "validity_evaluation": "size-eligible-only-v1",
        "source_sha256": source_sha,
    }
    schema = parquet.schema_arrow.with_metadata(
        {
            **source_metadata,
            b"crop_filter": json.dumps(metadata, sort_keys=True).encode(),
        }
    )
    target = output_dir / (tile + ".parquet")
    decision_path = output_dir / "decisions.parquet"
    decision_schema = pa.schema(
        [
            ("source_row", pa.int64()),
            ("keep", pa.bool_()),
            ("io_crop_fraction", pa.float64()),
            ("io_known_fraction", pa.float64()),
            ("decision", pa.string()),
        ]
    )
    sources, count, retained = [], 0, 0
    with (
        crop_context(prediction, tile, sources) as (raster, crs),
        pq.ParquetWriter(target, schema, compression="zstd") as writer,
        pq.ParquetWriter(decision_path, decision_schema, compression="zstd") as audit,
    ):
        for batch in parquet.iter_batches(batch_size=128, use_threads=False):
            table = pa.Table.from_batches([batch], schema=parquet.schema_arrow)
            keep, fractions, known, reasons = decisions(table, tile, raster, crs)
            writer.write_table(
                table.filter(pa.array(keep)).replace_schema_metadata(schema.metadata)
            )
            audit.write_table(
                pa.Table.from_arrays(
                    [
                        pa.array(np.arange(count, count + table.num_rows)),
                        pa.array(keep),
                        pa.array(fractions),
                        pa.array(known),
                        pa.array(reasons.tolist()),
                    ],
                    schema=decision_schema,
                )
            )
            count += table.num_rows
            retained += int(keep.sum())
    if digest(input_path) != source_sha or count != parquet.metadata.num_rows:
        raise ValueError("Input changed or rows missing")
    if pq.read_metadata(target).num_rows != retained:
        raise ValueError("Written output count differs")
    report = {
        **metadata,
        "tile": tile,
        "input_rows": count,
        "retained_rows": retained,
        "removed_rows": count - retained,
        "io_sources": sources,
        "output_sha256": digest(target),
        "decisions_sha256": digest(decision_path),
    }
    (output_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    """Run on a local raw-outline tile and its original prediction grid."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--prediction", required=True)
    parser.add_argument("--tile", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.input, args.prediction, args.tile, args.output_dir)))


if __name__ == "__main__":
    main()
