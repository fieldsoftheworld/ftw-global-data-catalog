"Run the fbp package on score windows and write parcel GeoParquet."

import argparse
import json
import multiprocessing
import os
import resource
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path


for _v in (
    "OMP_NUM_THREADS",
    "NUMBA_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS",
    "GDAL_NUM_THREADS",
):
    os.environ.setdefault(_v, "1")
os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
# No CPL_VSIL_CURL_ALLOWED_EXTENSIONS here: remote QA hrefs are not all ``*.tif``
# (CDSE serves ``.../Nodes(B04.tif)/$value``) and an extension allow-list makes GDAL
# refuse them before any request. Remote reads carry their own options; see
# terrain.VSICURL_OPTS.

import contourrs
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import rasterio
import shapely
from fbp import FTW_2E as LEGACY_FTW_2E, run_windowed
from pyproj import CRS, Transformer
from rasterio.windows import Window
from scipy import ndimage as ndi

from context import aux_rasters
from ownership import (
    MAX_PARCEL_KM2,
    SKIP_FACTOR,
    SQUARES,
    load_squares,
    squares_digest,
    zone_keeps,
)
from parcel_stats import keep_mask, parcel_attrs
from pool_utils import drain, exit_on_failures, retry_io_failures
from score_levels import class_map

PX_M2 = 6.25

#: Passing ``max_tasks_per_child`` switches ProcessPoolExecutor from the fork to the spawn
#: context, so the context is named here explicitly. Spawn suits this pool because each tile
#: gets a fresh process, the workers start an RSS-sampling thread (forking a threaded parent
#: is unsafe), and a spawned child re-imports this module, which sets the single-thread
#: BLAS/GDAL environment.
MP_CONTEXT = multiprocessing.get_context("spawn")


class ScoreWindows:
    """A score COG as ``run_windowed`` inputs, read one window at a time.

    ``seg`` (H, W) and ``prob`` (3, H, W) slice like arrays. ``run_windowed`` asks for the
    classes and then the probabilities of the same window, so both come from one read.
    """

    def __init__(self, ds) -> None:
        self.ds = ds
        self._key, self._val = None, None
        self.seg = _ScoreView(self, 0, (ds.height, ds.width))
        self.prob = _ScoreView(self, 1, (3, ds.height, ds.width))

    def window(self, rows: slice, cols: slice) -> tuple[np.ndarray, np.ndarray]:
        key = (rows.start, rows.stop, cols.start, cols.stop)
        if key != self._key:
            self._key, self._val = None, None  # free the last window before reading the next
            self._val = class_map(self.ds.read(window=Window.from_slices(rows, cols)))
            self._key = key
        return self._val


class _ScoreView:
    def __init__(self, src: ScoreWindows, which: int, shape: tuple[int, ...]) -> None:
        self.src, self.which, self.shape = src, which, shape

    def __getitem__(self, key: tuple) -> np.ndarray:
        arr = self.src.window(*key[-2:])[self.which]
        return arr[key[0]] if len(key) == 3 else arr


#: Method id of the published 2017-2025 vectors, recorded in every outline stamp and fingerprint.
#: It names the BoundaryVote setting fbp ships as ``fbp.FTW_2E``: foreground ``nbg``, seeds from
#: the boundary surface at depth 0.01, a watershed line kept when 50% of its pixels have
#: p(boundary) >= p(field) (``t0.5``), regions with mean p(field) under 25% dropped (``R25``),
#: parcels of the p(field) > 10% mask that the result covers less than half re-adopted
#: (``F10``), skipped when under 2% of that mask is uncovered (``G2``), and parcels under 900 m2
#: dropped (``A900``). Changing the string changes every fingerprint, so a resumed run would
#: redo every tile.
SPEC = "nbg-pb-h0.01-t0.5+R25+F10+G2+A900"


#: What every outline stamp records. ``fbp.FTW_2E`` runs with ``fast=True``, which the published
#: run recorded as the ``+q1`` suffix and the ``fast`` backend.
STAMP = {"spec": SPEC + "+q1", "backend": "fast"}

# Spawned workers inherit this explicit recipe selection and its resume stamp.
FTW_2E = LEGACY_FTW_2E
RECIPE = os.environ.get("FTW_OUTLINE_RECIPE", "legacy")
if RECIPE == "prob10-holes100-v1":
    from production_recipe import configure

    FTW_2E, STAMP = configure()
    SPEC = STAMP["spec"].removesuffix("+q1")
elif RECIPE != "legacy":
    raise ValueError(f"Unknown FTW_OUTLINE_RECIPE: {RECIPE}")

#: How a tile is cut into windows. It is in the fingerprint, so outlines from the old per-window
#: loop, which left a field cut by two windows as two parcels, are not mixed with these.
WINDOWING = "fbp.run_windowed"


#: Wait before the one retry pass over tiles that failed on a remote read.
IO_RETRY_WAIT_S = 60
REPORT_EVERY = 50


#: Side of an MGRS grid square, metres.
MGRS_SQUARE_M = 100_000.0
#: A tile's square must sit inside its raster; allow this much slack (the published rasters
#: overhang the square by 0-80 m, and a padded raster by its pad).
MGRS_FIT_TOLERANCE_M = 250.0
#: Version of the parcel-ownership rules (``in_utm_zone``, ``in_mgrs_square``, ``claimed``).
#: It is part of the outline fingerprint, so a changed rule rewrites every tile on the next run
#: instead of resuming onto parquet written under the old one, which would mix rule versions in
#: one release with no record of which. Bump it with every rule change.
#: 1: ``origin + 5 km`` / ``extent - 5 km`` (a 90.08 km square). 2: the raster's own 100 km cell.
#: 3: orphan-strip claims (``ownership.py``); the owned-squares file is in the fingerprint too.
OWNERSHIP_RULES = 3


def mgrs_square(tr, height: int, width: int) -> tuple[float, float, float, float]:
    """The 100 km UTM/MGRS cell the raster's north-west corner snaps to, as (x0, y0, x1, y1).

    The published score rasters are 100.08 km wide (40,032 px x 2.5 m) with their origin
    0-80 m off the square, so the square is ``round(origin / 100 km)``. Rounding to the
    nearest cell is stable for any offset or padding under 50 km. A floor or ceil of
    ``origin +/- pad`` is not, because a sub-pixel offset flips it by a whole 100 km at the
    boundary the origin sits on.

    The square follows the raster's pixels, not its tile key. For a stacked ``_r_c`` sub-tile
    the two differ: 59GQQ_0_1 begins 100,080 m below 59GQQ_0_0 and so owns the 59GQP cell
    (27 published items have that shape). That mismatch is correct and must not be "fixed"
    back to the key.

    Two stacked sub-tiles therefore claim abutting squares whose shared edge sits 80 m north
    of where their rasters abut. An 80 m x 100 km strip (~8 km2) has pixels only in the upper
    tile but belongs to the lower tile's square, so neither tile owns it. Only 59GQQ has both
    siblings present, so this costs 9 items, one per year.

    Neighbouring squares abut exactly, so parcels on a tile boundary rely on
    ``fiboa_convert``'s cross-tile seam union. Such a parcel is truncated at each raster's own
    data edge, which ``touches_window_edge`` does not flag because it excludes the raster
    boundary, and each neighbour's piece is centred inside its own square, so both tiles
    publish a partial copy unless the union rejoins them. Same-zone rasters overlap by only
    40-120 m and ``MIN_OVERLAP`` wants 10% of the smaller piece, so a field reaching more
    than ~1.2 km each side of a same-zone seam stays two overlapping halves (recorded in
    test_fiboa_convert).

    The square is checked against the raster extent, so a raster that cannot contain it
    fails instead of owning a wrong square. An earlier ``origin + 5 km`` / ``extent - 5 km``
    square assumed a 110 km raster with a 5 km pad, and on the real rasters it claimed a
    90.08 km square (81% of the true area), dropping the outer ~5 km frame of every tile.
    That inset also hid the inference edge artifact that pipeline/README.md measures
    (spurious high field probability in the outermost rows of some score COGs, e.g. ~640 m
    of DN 109 over open North Sea on 31UET_0_0). Nothing downstream filters it, so the vector
    product carries those parcels.
    """
    x0 = round(tr.c / MGRS_SQUARE_M) * MGRS_SQUARE_M
    y1 = round(tr.f / MGRS_SQUARE_M) * MGRS_SQUARE_M
    x1, y0 = x0 + MGRS_SQUARE_M, y1 - MGRS_SQUARE_M
    west, north = tr.c, tr.f
    east, south = tr.c + width * abs(tr.a), tr.f - height * abs(tr.e)
    tol = MGRS_FIT_TOLERANCE_M
    if x0 < west - tol or y1 > north + tol or x1 > east + tol or y0 < south - tol:
        raise ValueError(
            f"raster extent x {west:.0f}-{east:.0f}, y {south:.0f}-{north:.0f} does not contain "
            f"the 100 km MGRS square x {x0:.0f}-{x1:.0f}, y {y0:.0f}-{y1:.0f} its origin snaps to"
        )
    return x0, y0, x1, y1


def _windows(size: int, core: int, halo: int):
    for c0 in range(0, size, core):
        c1 = min(size, c0 + core)
        yield c0, c1, max(0, c0 - halo), min(size, c1 + halo)


def _rss_gb() -> float:
    "Current resident set of this process in GB (from /proc; ru_maxrss only ever grows)."
    if not Path("/proc/self/statm").exists():
        return 0.0
    with open("/proc/self/statm") as f:
        return int(f.read().split()[1]) * resource.getpagesize() / 1e9


class _RssSampler:
    "Background thread sampling resident memory every 50 ms, attributed to the current stage."

    def __init__(self) -> None:
        import threading

        self.stage = "setup"
        self.peaks: dict[str, float] = {}
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _run(self) -> None:
        while not self._stop.wait(0.05):
            v = _rss_gb()
            if v > self.peaks.get(self.stage, 0.0):
                self.peaks[self.stage] = v

    def close(self, prof: dict) -> None:
        self._stop.set()
        self._t.join()
        for k, v in self.peaks.items():
            prof[f"rss_{k}_gb"] = round(v, 2)


def _probe(prof: dict, stage: str) -> None:
    "Mark the start of `stage` for the sampler stored in prof (no-op without one)."
    s = prof.get("_sampler")
    if s is not None:
        s.stage = stage


FP_KEY = b"outline_fingerprint"
PROVENANCE_KEY = b"outline_provenance"
#: Parcels not traced for being over SKIP_FACTOR x the area cap; merge sums them per year.
OVER_CAP_KEY = b"outline_over_cap"

#: The per-tile schema, declared once for empty and non-empty tiles. A schema inferred
#: from the rows would let the column order and the type of an all-NULL column (slope_mean
#: on a tile with no DEM) vary between tiles, and a whole-year read of them would fail or
#: cast silently.
SCHEMA = pa.schema(
    [
        pa.field("tile_key", pa.string()),
        pa.field("year", pa.int64()),
        pa.field("parcel_id", pa.int64()),
        pa.field("area_m2", pa.float64()),
        pa.field("n_parts", pa.int64()),
        pa.field("ext_h_px", pa.int64()),
        pa.field("ext_w_px", pa.int64()),
        pa.field("touches_window_edge", pa.bool_()),
        pa.field("in_utm_zone", pa.bool_()),
        pa.field("in_mgrs_square", pa.bool_()),
        pa.field("claimed", pa.bool_()),
        *(
            pa.field(k, pa.float64())
            for k in (
                "pf_mean",
                "pb_mean",
                "frac_nodata_1q",
                "frac_nodata_3q",
                "frac_water",
                "frac_crops_ever",
                "slope_mean",
                "frac_slope_gt30",
                "elev_mean",
                "xmin",
                "ymin",
                "xmax",
                "ymax",
            )
        ),
        pa.field("geometry", pa.binary()),
    ]
)

#: The GeoParquet footer DuckDB needs to read ``geometry`` as GEOMETRY downstream.
GEO_META = json.dumps(
    {
        "version": "1.1.0",
        "primary_column": "geometry",
        "columns": {
            "geometry": {
                "encoding": "WKB",
                "geometry_types": ["Polygon", "MultiPolygon"],
                "crs": json.loads(CRS("EPSG:4326").to_json()),
            }
        },
    }
).encode()


#: The score-COG layouts inference writes under ``{--scores}/{year}/``: the per-item
#: folder (``--layout item``) and the bucket's grouped key (``--layout hive``). Both end
#: in ``{tile}/{tile}.tif``; only the depth above it differs, so discovery accepts either
#: and a half-migrated tree needs no flag here.
SCORE_GLOBS = ("*/*.tif", "zone=*/gzd=*/*/*.tif")


def score_paths(src: Path, names: list[str] | None) -> list[Path]:
    """The score COGs under one year directory, in either inference layout.

    The stem==folder filter keeps a sidecar such as 31UFS/31UFS.thumb.tif or a
    stray from being treated as a score COG. A named tile resolves to whichever
    layout holds it, preferring the grouped key, and otherwise keeps the per-item
    path so the missing-input message names the default layout.
    """
    if names is None:
        return sorted(
            {p for g in SCORE_GLOBS for p in src.glob(g) if p.stem == p.parent.name}
        )
    found = []
    for n in names:
        grouped = src / f"zone={n[:2]}" / f"gzd={n[:3]}" / n / f"{n}.tif"
        found.append(grouped if grouped.exists() else src / n / f"{n}.tif")
    return found


def fingerprint(
    src: Path,
    year: int,
    core: int,
    halo: int,
    simplify_m: float,
    squares: Path = SQUARES,
    max_km2: float = MAX_PARCEL_KM2,
) -> str:
    """Identity of the source COG plus every flag that changes the output.

    Resume compares this fingerprint rather than testing that the output exists, so a
    regenerated score COG or a changed --core/--halo/--simplify-m is recomputed. It follows
    inference/run.py's inference_fingerprint (size, mtime, model hash, flags) and
    simplify_polygons.simplify_fingerprint (tol, size, mtime). The COG's own
    inference_fingerprint tag is preferred when inference stamped one, because it
    identifies the model and inputs as well as the bytes. A ``stream.py`` COG is
    identified by its run (``prov_fingerprint``) and its inputs (``qa_in_etag_sha``).

    OWNERSHIP_RULES, ``SPEC`` (the BoundaryVote method id) and the owned squares are
    included because they decide which parcels a tile keeps, so an ownership change is
    not resumed onto the previous rule's parquet. ``max_km2`` is too: parcels over
    ``SKIP_FACTOR`` times it are not written. The ``"fast"`` entry is the backend,
    which used to be a flag; it stays so that outlines written before the flag was
    dropped still resume.
    """
    st = src.stat()
    ident: object = [st.st_size, st.st_mtime_ns]
    try:
        with rasterio.open(src) as ds:
            tags = ds.tags()
        if tags.get("inference_fingerprint"):
            ident = tags["inference_fingerprint"]
        elif tags.get("prov_fingerprint") and tags.get("qa_in_etag_sha"):
            ident = [tags["prov_fingerprint"], tags["qa_in_etag_sha"]]
    except rasterio.errors.RasterioIOError:
        pass
    return json.dumps(
        [ident, year, core, halo, "fast", simplify_m, OWNERSHIP_RULES, SPEC,
         squares_digest(squares), WINDOWING, max_km2],
        sort_keys=True,
    )


def is_current(dst: Path, fp: str) -> bool:
    "True when dst is a readable parquet stamped with exactly this fingerprint."
    if not dst.is_file():
        return False
    try:
        md = pq.ParquetFile(dst).schema_arrow.metadata or {}
    except (OSError, pa.ArrowException):
        return False
    return md.get(FP_KEY, b"").decode() == fp


def source_provenance(src: Path, year: int) -> dict:
    """The score COG's own tags, so a release can name the model it came from.

    Without them no output field records model_sha256 or the input bands, and releases
    built from different checkpoints cannot be told apart. Also checks the COG's ``year``
    tag against --year, since a mixed-up year raises no other error.
    """
    try:
        with rasterio.open(src) as ds:
            tags = ds.tags()
    except rasterio.errors.RasterioIOError:
        return {}
    stamped = tags.get("year")
    if stamped and int(stamped) != year:
        raise ValueError(f"{src.name}: score COG is year {stamped}, run asked for {year}")
    keep = ("model_sha256", "inference_fingerprint", "input_bands", "normalization", "overlap",
            "patch", "prov_fingerprint", "prov_model_sha256")
    return {k: tags[k] for k in keep if k in tags}


def outline_provenance(src: Path, year: int) -> dict:
    """The stamp written into every outline file: the COG's tags plus the method actually run.

    merge_polygons reads the spec into ``_summary.json`` and fiboa_convert writes it into
    ``determination:details``, so a release states the spec and backend that
    produced it instead of a hardcoded one.
    """
    return {**source_provenance(src, year), **STAMP}


def process_tile(
    path: Path,
    year: int,
    out_dir: Path,
    index: Path,
    core: int,
    halo: int,
    simplify_m: float = 0.0,
    squares: Path = SQUARES,
    max_km2: float = MAX_PARCEL_KM2,
) -> dict:
    "Run one score COG that is already on local disk and return its profile."
    if not path.is_file():
        raise FileNotFoundError(path)
    prof = _run_tile(
        str(path), path.stem, year, out_dir, index, core, halo, simplify_m, squares, max_km2
    )
    prof["t_stage"] = 0.0
    return prof


def _run_tile(
    path: str,
    tk: str,
    year: int,
    out_dir: Path,
    index: Path,
    core: int,
    halo: int,
    simplify_m: float,
    squares: Path = SQUARES,
    max_km2: float = MAX_PARCEL_KM2,
) -> dict:
    from polygons import simplify_coverage

    fp = fingerprint(Path(path), year, core, halo, simplify_m, squares, max_km2)
    owned_squares = load_squares(squares)
    prov = outline_provenance(Path(path), year)
    prof = {
        "tile_key": tk,
        **STAMP,
        "core": core,
        "halo": halo,
        "t_read": 0.0,
        "t_bv": 0.0,
        "t_attr": 0.0,
        "t_poly": 0.0,
        "t_simplify": 0.0,
        "windows": 0,
        "parcels_over_cap": 0,
        "area_over_cap_m2": 0.0,
    }
    skip_m2 = SKIP_FACTOR * max_km2 * 1e6
    prof["_sampler"] = _RssSampler()
    t_all = time.perf_counter()
    with rasterio.open(path) as ds:
        if ds.count != 2 or ds.dtypes != ("uint8", "uint8"):
            raise ValueError("expected two uint8 probability bands")
        crs, tr, H, W = ds.crs, ds.transform, ds.height, ds.width
    if not np.isclose(tr.a, 2.5) or not np.isclose(tr.e, -2.5) or tr.b != 0 or tr.d != 0:
        raise ValueError("expected north-up 2.5 m score grid")
    # Validate the grid before aux_rasters, which fetches a DEM and three land-cover years
    # over the network. utm_zone is None for any non-UTM CRS (4326, 3857, 54009 and 5041).
    zone = CRS(crs).utm_zone
    if not zone:
        raise ValueError(f"{tk}: score grid CRS {crs} is not UTM (no zone); cannot own parcels")
    zn = int(zone[:-1])
    band = tk[2]
    if not band.isalpha():
        raise ValueError(f"{tk}: tile key has no MGRS band letter at position 3")
    sq_x0, sq_y0, sq_x1, sq_y1 = mgrs_square(tr, H, W)
    t = time.perf_counter()
    aux = aux_rasters(tk, year, index, crs, tr * tr.scale(4), (H // 4, W // 4))
    prof["t_aux"] = time.perf_counter() - t
    to_ll = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)

    rows, geoms = [], []
    prof["windows"] = len(list(_windows(H, core, halo))) * len(list(_windows(W, core, halo)))
    with rasterio.open(path) as ds:
        t = time.perf_counter()
        _probe(prof, "bv")
        # fbp reads one window at a time, keeps each parcel in the window whose core holds
        # its centroid, and merges the copies of a field cut by two windows into one parcel
        scores = ScoreWindows(ds)
        inst = run_windowed(FTW_2E, scores.seg, scores.prob, pixel_area_m2=PX_M2, core=core,
                            halo=halo)
        del scores
        prof["t_bv"] += time.perf_counter() - t
        _probe(prof, "attr")
        t = time.perf_counter()
        n_id = int(inst.max()) + 1
        cnt, cy, cx, attrs = parcel_attrs(
            inst, lambda r0, r1: ds.read(window=Window(0, r0, W, r1 - r0)), aux, n_id
        )
        sl = ndi.find_objects(inst)
        prof["t_attr"] += time.perf_counter() - t
        _probe(prof, "poly")
        t = time.perf_counter()
        for r0, r1, R0, R1 in _windows(H, core, halo):
            for c0, c1, C0, C1 in _windows(W, core, halo):
                ids = np.nonzero((cnt > 0) & (cy >= r0) & (cy < r1) & (cx >= c0) & (cx < c1))[0]
                ids = ids[ids > 0]
                # merge_polygons drops parcels over the cap, so the ones far over it are not
                # traced; a merged blob can span most of the tile
                area = cnt[ids] * PX_M2
                over = area > skip_m2
                prof["parcels_over_cap"] += int(over.sum())
                prof["area_over_cap_m2"] += float(area[over].sum())
                ids = ids[~over]
                if not len(ids):
                    continue
                # a merged parcel can reach past this window, so polygonize over all its pixels
                y0 = min(sl[i - 1][0].start for i in ids)
                y1 = max(sl[i - 1][0].stop for i in ids)
                x0 = min(sl[i - 1][1].start for i in ids)
                x1 = max(sl[i - 1][1].stop for i in ids)
                # the labels themselves masked to this window's parcels, not a relabelled
                # copy. contourrs needs a C-contiguous source: a box wider than half the tile
                # (a merged parcel can span it) goes as its full-width rows, a view; a narrow
                # one is copied, which is small and keeps contourrs off the unused columns.
                keep = np.zeros(n_id, bool)
                keep[ids] = True
                if 2 * (x1 - x0) > W:
                    lab, mx0, mx1 = inst[y0:y1], x0, x1
                    wtr = tr * rasterio.Affine.translation(0, y0)
                else:
                    lab, mx0, mx1 = np.ascontiguousarray(inst[y0:y1, x0:x1]), 0, x1 - x0
                    wtr = tr * rasterio.Affine.translation(x0, y0)
                parts: dict[int, list] = {}
                shapes = contourrs.shapes(lab, mask=keep_mask(lab, keep, mx0, mx1), transform=wtr)
                del lab
                for g, v in shapes:
                    parts.setdefault(int(v), []).append(shapely.geometry.shape(g))
                del shapes
                for i in ids:
                    ps = parts.get(int(i))
                    if not ps:
                        continue
                    geom = ps[0] if len(ps) == 1 else shapely.MultiPolygon(ps)
                    geoms.append(geom)
                    s = sl[i - 1]
                    ex, ey = tr * (cx[i] + 0.5, cy[i] + 0.5)
                    lon, lat = to_ll.transform(ex, ey)
                    in_square = bool(sq_x0 <= ex < sq_x1 and sq_y0 < ey <= sq_y1)
                    in_zone, claimed = zone_keeps(
                        to_ll, zn, band, (lon, lat, ey), (tr * (s[1].start, 0))[0],
                        (tr * (s[1].stop, 0))[0], in_square, owned_squares,
                    )
                    # past the halo edge of the window that owns it (not the raster edge)
                    touch = ((R0 > 0 and s[0].start <= R0) or (R1 < H and s[0].stop >= R1)
                             or (C0 > 0 and s[1].start <= C0) or (C1 < W and s[1].stop >= C1))
                    rows.append(
                        {
                            "tile_key": tk,
                            "year": year,
                            "parcel_id": len(rows) + 1,
                            "area_m2": float(cnt[i]) * PX_M2,
                            "n_parts": len(ps),
                            "ext_h_px": s[0].stop - s[0].start,
                            "ext_w_px": s[1].stop - s[1].start,
                            "touches_window_edge": bool(touch),
                            "in_utm_zone": in_zone,
                            "in_mgrs_square": in_square,
                            "claimed": claimed,
                            **{k: float(v[i]) for k, v in attrs.items()},
                        }
                    )
        prof["t_poly"] += time.perf_counter() - t
        _probe(prof, "loop")
        del inst

    t = time.perf_counter()
    out = out_dir / f"{tk}.parquet"
    over = {"max_km2": max_km2, "skip_over_km2": SKIP_FACTOR * max_km2,
            "parcels": prof["parcels_over_cap"], "area_m2": prof["area_over_cap_m2"]}
    meta = {FP_KEY: fp.encode(), PROVENANCE_KEY: json.dumps(prov).encode(), b"geo": GEO_META,
            OVER_CAP_KEY: json.dumps(over).encode()}
    if rows:
        proj = simplify_coverage(np.array(geoms, dtype=object), simplify_m, label=tk)
        prof["t_simplify"] = time.perf_counter() - t
        t = time.perf_counter()
        g = shapely.transform(
            proj,
            lambda xy: np.column_stack(to_ll.transform(xy[:, 0], xy[:, 1])),
        )
        b = shapely.bounds(g)
        cols = {name: [r[name] for r in rows] for name in SCHEMA.names if name in rows[0]}
        for j, k in enumerate(("xmin", "ymin", "xmax", "ymax")):
            cols[k] = b[:, j]
        cols["geometry"] = shapely.to_wkb(g)
        tbl = pa.table(cols, schema=SCHEMA)
    else:
        tbl = pa.Table.from_pylist([], schema=SCHEMA)
    tbl = tbl.replace_schema_metadata(meta)
    tmp = out.with_name(out.name + f".tmp-{os.getpid()}")
    try:
        pq.write_table(tbl, tmp, compression="zstd")
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)
    prof["t_write"] = time.perf_counter() - t
    prof["t_total"] = time.perf_counter() - t_all
    prof["parcels"] = len(rows)
    prof["parcels_touch_edge"] = int(sum(r["touches_window_edge"] for r in rows))
    prof["max_ext_px"] = int(max((max(r["ext_h_px"], r["ext_w_px"]) for r in rows), default=0))
    prof["out_bytes"] = out.stat().st_size if rows else 0
    prof.pop("_sampler").close(prof)
    prof["peak_rss_gb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
    return prof


def warm_numba() -> None:
    """Compile (or load) the numba kernels here, before any worker starts.

    A kernel compiled inside a worker's first window leaves that window's memory resident
    for the rest of the tile (measured on the global-ftw-2e path, 15TVG: 8.8 GB peak with a
    cold numba cache, 5.0 GB warm). Compiled in the parent, the cache is on disk and every
    worker loads it. The inputs have the dtypes of a real tile, so the cached signatures
    are the ones workers use.
    """
    u8 = np.zeros((2, 96, 96), np.uint8)
    u8[0, 6:44, 6:90], u8[0, 52:90, 6:90], u8[1, 45:51, :] = 200, 190, 230
    seg, prob = class_map(u8)
    inst = run_windowed(FTW_2E, seg, prob, pixel_area_m2=PX_M2, core=48, halo=8)
    aux = {
        "nod": np.zeros((6, 6), np.uint8),
        "dem": np.zeros((8, 8), np.float32),
        "slope": np.zeros((8, 8), np.float32),
        "water": np.zeros((8, 8), bool),
        "crops": np.zeros((8, 8), bool),
    }
    parcel_attrs(inst, lambda r0, r1: u8[:, r0:r1], aux, int(inst.max()) + 1)
    # fbp sums labels of whole windows (C-contiguous) and of crops (strided): numba
    # compiles one signature per memory layout, and the small input above hits one
    from fbp.core.fast_morph import label_sums  # installed with fbp[fast]

    lab, w = np.zeros((4, 8), np.int32), np.zeros((4, 4), np.float32)
    label_sums(lab[:, :4], w, 1)
    label_sums(lab[:, :4].copy(), w, 1)


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--scores", type=Path, default=Path("staging-data/raster"),
                    help="hierarchy root holding {year}/{tile}/{tile}.tif or the "
                         "grouped {year}/zone=ZZ/gzd=ZZL/{tile}/{tile}.tif "
                         "(what inference run.py writes under "
                         "{output-dir}/raster, either --layout)")
    ap.add_argument("--out-root", type=Path, default=Path("outlines"))
    ap.add_argument("--index-dir", type=Path, default=Path("index"))
    ap.add_argument("--tiles", nargs="*", default=None)
    ap.add_argument("--tile-list", type=Path, default=None)
    ap.add_argument("--core", type=int, default=8192)
    ap.add_argument("--halo", type=int, default=512)
    ap.add_argument(
        "--simplify-m",
        type=float,
        default=0.0,
        help="coverage-simplify tolerance, metres (default off; use simplify_polygons.py)",
    )
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument(
        "--owned-squares", type=Path, default=SQUARES,
        help="squares of the run's keep-list tiles (ownership.py squares); the published "
        "vectors used owned_squares_2e.csv",
    )
    ap.add_argument(
        "--max-km2", type=float, default=MAX_PARCEL_KM2,
        help="merge_polygons' --max-km2; parcels over SKIP_FACTOR x this are not traced",
    )
    ap.add_argument("--force", action="store_true", help="rerun tiles that are already current")
    ap.add_argument("--shard", type=int, default=int(os.environ.get("SLURM_ARRAY_TASK_ID", 0)))
    ap.add_argument(
        "--num-shards", type=int, default=int(os.environ.get("SLURM_ARRAY_TASK_COUNT", 1))
    )
    ap.add_argument("--profile-out", type=Path, default=None)
    ap.add_argument("--verbose", action="store_true", help="print per-tile timings and metrics")
    a = ap.parse_args()

    src = a.scores / str(a.year)
    # An empty --tile-list means no tiles, not every tile, so test for None rather than
    # truthiness. Like simplify_polygons, glob only when no list was given.
    names = a.tiles if a.tiles is not None else None
    if names is None and a.tile_list is not None:
        names = a.tile_list.read_text().split()
    paths = score_paths(src, names)
    if (
        a.core <= 0
        or a.halo < 0
        or a.workers <= 0
        or a.num_shards < 1
        or not 0 <= a.shard < a.num_shards
    ):
        ap.error("invalid window, workers or shard")
    if not paths:
        ap.error("no input scores")
    paths = paths[a.shard :: a.num_shards]
    if a.scores.resolve() == a.out_root.resolve():
        ap.error("score and outline directories must differ")
    out_dir = a.out_root / str(a.year)
    out_dir.mkdir(parents=True, exist_ok=True)
    # Resume on the fingerprint, not on existence, so regenerated COGs and changed flags rerun.
    if not a.force:
        n0 = len(paths)
        paths = [
            p
            for p in paths
            if not is_current(
                out_dir / f"{p.stem}.parquet",
                fingerprint(p, a.year, a.core, a.halo, a.simplify_m, a.owned_squares,
                            a.max_km2),
            )
        ]
        if n0 != len(paths):
            print(f"{n0 - len(paths)} tiles already current, skipped", flush=True)

    index = sorted(a.index_dir.glob(f"tile_index_{a.year}*.parquet"))
    if paths and not index:
        ap.error("no quarterly source index")
    print(
        f"{len(paths)} tiles, core={a.core} halo={a.halo}, "
        f"workers={a.workers}",
        flush=True,
    )
    profs = []
    done = 0

    def report(tk: str, pr: dict) -> None:
        nonlocal done
        profs.append(pr)
        done += 1
        if a.verbose:
            print(
                f"  {tk}: {pr['t_total']:.0f}s (stage {pr['t_stage']:.0f} aux {pr['t_aux']:.0f} "
                f"read {pr['t_read']:.0f} bv {pr['t_bv']:.0f} attr {pr['t_attr']:.0f} poly "
                f"{pr['t_poly']:.0f} write {pr['t_write']:.0f}) {pr['parcels']:,} parcels, "
                f"{pr['parcels_touch_edge']} edge, max ext {pr['max_ext_px']} px, "
                f"{pr['out_bytes'] / 1e6:.1f} MB, RSS {pr['peak_rss_gb']:.1f} GB",
                flush=True,
            )
        elif done % REPORT_EVERY == 0:
            print(f"  {done}/{len(paths)} tiles done", flush=True)

    warm_numba()
    with ProcessPoolExecutor(a.workers, max_tasks_per_child=1, mp_context=MP_CONTEXT) as pool:
        futs = {
            pool.submit(
                process_tile, p, a.year, out_dir, index, a.core, a.halo, a.simplify_m,
                a.owned_squares, a.max_km2,
            ): p.stem
            for p in paths
        }
        failures = drain(futs, report)
        by_stem = {p.stem: p for p in paths}
        failures = retry_io_failures(
            failures,
            lambda k: pool.submit(
                process_tile,
                by_stem[k],
                a.year,
                out_dir,
                index,
                a.core,
                a.halo,
                a.simplify_m,
                a.owned_squares,
                a.max_km2,
            ),
            report,
            IO_RETRY_WAIT_S,
        )
    if profs:
        if a.profile_out:
            pq.write_table(pa.Table.from_pylist(profs), a.profile_out)
        n = len(profs)
        tt = sum(p["t_total"] for p in profs)
        pc = sum(p["parcels"] for p in profs)
        rss = max(p["peak_rss_gb"] for p in profs)
        print(f"{n} tiles ok, {pc:,} parcels, {tt / 3600:.1f} tile-h, peak RSS {rss:.1f} GB")
    exit_on_failures(failures, len(paths), "tiles")


if __name__ == "__main__":
    main()
