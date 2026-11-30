"""Known noncrop is removed, while crop, missing and out-of-size rows survive."""

import json
from contextlib import contextmanager

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import shapely
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds

import io_crop_filter as filtering


@pytest.fixture
def sample():
    left, bottom = 200000, 2200000
    back = Transformer.from_crs(32632, 4326, always_xy=True)
    geoms = [
        shapely.box(left + i * 40, bottom, left + (i + 1) * 40, bottom + 40)
        for i in range(3)
    ]
    geoms += [shapely.box(left, bottom, left + 5, bottom + 5), None]
    geo = shapely.transform(
        np.array(geoms, dtype=object), back.transform, interleaved=False
    )
    table = pa.table({"geometry": shapely.to_wkb(geo), "id": [10, 20, 30, 40, 50]})
    table = table.replace_schema_metadata({b"provenance": b"unchanged"})
    with MemoryFile() as mem:
        with mem.open(
            driver="GTiff",
            width=48,
            height=16,
            count=2,
            dtype="uint8",
            crs=32632,
            transform=from_bounds(left, bottom, left + 120, bottom + 40, 48, 16),
        ) as ds:
            crop = np.zeros((16, 48), dtype=np.uint8)
            crop[:, 16:32] = 1
            known = np.ones_like(crop)
            known[:, 32:] = 0
            ds.write(crop, 1)
            ds.write(known, 2)
        with mem.open() as raster:
            yield table, raster


def test_crop_known_unknown_and_size(sample):
    table, raster = sample
    keep, _, known, reasons = filtering.decisions(
        table, "32QKM_0_0", raster, raster.crs
    )
    assert keep.tolist() == [False, True, True, True, True]
    assert known[:3].tolist() == [1, 1, 0]
    assert reasons.tolist() == [
        "remove",
        "retain",
        "unknown",
        "outside-size-screen",
        "unknown-area",
    ]


def test_streamed_file_preserves_exact_rows_and_metadata(sample, tmp_path, monkeypatch):
    table, raster = sample

    @contextmanager
    def context(*args):
        yield raster, raster.crs

    monkeypatch.setattr(filtering, "crop_context", context)
    src = tmp_path / "source.parquet"
    pq.write_table(table, src)
    out = tmp_path / "result"
    report = filtering.run(src, "unused", "32QKM_0_0", out)
    actual = pq.read_table(out / "32QKM_0_0.parquet")
    assert actual.equals(table.slice(1))
    assert actual.schema.metadata[b"provenance"] == b"unchanged"
    assert report["input_rows"] == 5 and report["removed_rows"] == 1
    assert pq.read_table(out / "decisions.parquet")["source_row"].to_pylist() == list(
        range(5)
    )
    assert json.loads((out / "report.json").read_text())[
        "output_sha256"
    ] == filtering.digest(out / "32QKM_0_0.parquet")
    with pytest.raises(FileExistsError):
        filtering.run(src, "unused", "32QKM_0_0", out)
