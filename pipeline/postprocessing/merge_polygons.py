"Filter owned parcels and merge by UTM zone."

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).parent))
from fiboa_common import SPEC_UNRECORDED
from ownership import MAX_PARCEL_KM2, SKIP_FACTOR

IN_ROOT = Path("simplified")
AUX_ROOT = Path("aux")
OUT_ROOT = Path("merged")
TMP_ROOT = Path("scratch/duckdb")
WORLD = "{'min_x': -180.0, 'min_y': -90.0, 'max_x': 180.0, 'max_y': 90.0}::BOX_2D"

#: Columns the optional patch-QA table contributes. Emitted as NULL when a zone has
#: no aux file, so every zone file in a year has the same schema either way.
AUX_COLUMNS = ("patch_sat_mean", "patch_sat_max", "patch_pb_mean")

#: Parcels with at least this share of io-lulc 2024 water (``frac_water``, measured per 2.5 m
#: pixel against the 30 m land cover) are dropped: inland water, aquaculture ponds and salt pans.
#: Rice paddies are mostly io-lulc crops or flooded vegetation and stay. Measured on 2025: 1.91M
#: parcels at 0.7 against 2.01M at 0.5, and in [0.5, 0.7) a 20-chip sample found 9 crop fields
#: to 6 ponds, in [0.7, 0.9) 2 fields to 12 ponds.
MAX_FRAC_WATER = 0.7


def keep_filter(max_km2: float, max_frac_water: float = MAX_FRAC_WATER) -> str:
    """SQL on the raw parcel columns for the parcels merge keeps.

    ``--max-frac-water 2`` keeps all water.
    """
    return (
        f"in_utm_zone AND in_mgrs_square AND area_m2 <= {max_km2 * 1e6} "
        f"AND coalesce(frac_water, 0) < {max_frac_water}"
    )


FP_KEY = b"merge_fingerprint"
#: Set by outlines.py; carried through simplify's schema-metadata copy.
OUTLINE_PROVENANCE = b"outline_provenance"
OUTLINE_OVER_CAP = b"outline_over_cap"


def read_tiles(path: Path) -> set[str]:
    return {ln.strip() for ln in path.read_text().splitlines() if ln.strip()}


def classify(have: set[str], expected: set[str], empty: set[str]) -> tuple[set[str], set[str]]:
    """``(unexpected inputs, expected but absent)``.

    Both subtract ``empty``. tiles.txt and empty.txt are disjoint, and outlines writes a
    parquet for every zero-parcel tile, which simplify carries forward, so a verified-empty
    tile always arrives as an input that is not in the keep list.
    """
    return have - expected - empty, expected - empty - have


def find_gaps(
    have: set[str], expected: set[str], empty: set[str], aux_have: set[str] | None
) -> dict[str, list[str]]:
    _, absent = classify(have, expected, empty)
    gaps = {"tiles": sorted(absent)}
    if aux_have is not None:
        gaps["aux"] = sorted(have - empty - aux_have)
    return {k: v for k, v in gaps.items() if v}


def report_gaps(gaps: dict[str, list[str]], allow_missing: bool) -> None:
    if not gaps:
        return
    for kind, tiles in gaps.items():
        head = ", ".join(tiles[:20]) + (" ..." if len(tiles) > 20 else "")
        print(f"missing {kind}: {len(tiles)} ({head})", flush=True)
    if not allow_missing:
        raise SystemExit("incomplete inputs; fix them or pass --allow-missing")


def aux_files(aux: Path | None, tiles: list[str]) -> list[Path]:
    """The aux file for each named tile, matched exactly.

    A ``{aux}/{zone}*.parquet`` glob would also match a stray ``31UFS_0_0_rerun.parquet``
    beside ``31UFS_0_0.parquet``, and the LEFT JOIN would fan out into duplicate parcel
    ids, which catalog/vector/{year}/AGENTS.md promises cannot happen. The stats query
    bypasses the join, so the printed counts would not show it.
    """
    if aux is None:
        return []
    return [p for p in (aux / f"{tk}.parquet" for tk in tiles) if p.is_file()]


def check_aux_unique(con: duckdb.DuckDBPyConnection, files: list[Path]) -> None:
    "Refuse to join an aux table that is not unique on (tile_key, parcel_id)."
    lst = ", ".join(f"'{p}'" for p in files)
    row = con.sql(
        f"SELECT count(*), count(DISTINCT (tile_key, parcel_id)) FROM read_parquet([{lst}])"
    ).fetchall()[0]
    assert row is not None
    if row[0] != row[1]:
        raise SystemExit(
            f"aux tables are not unique on (tile_key, parcel_id): {row[0]:,} rows over "
            f"{row[1]:,} keys. Joining them would duplicate parcels. Files: "
            + ", ".join(p.name for p in files[:10])
        )


def select_sql(files: list[Path], aux: list[Path]) -> str:
    "p.* plus the aux columns, NULL when the zone has no aux file."
    src = ", ".join(f"'{p}'" for p in files)
    if not aux:
        nulls = ", ".join(f"NULL::DOUBLE AS {c}" for c in AUX_COLUMNS)
        return f"SELECT p.*, {nulls} FROM read_parquet([{src}], union_by_name=true) p"
    cols = ", ".join(f"x.{c}" for c in AUX_COLUMNS)
    lst = ", ".join(f"'{p}'" for p in aux)
    return (
        f"SELECT p.*, {cols} FROM read_parquet([{src}], union_by_name=true) p "
        f"LEFT JOIN read_parquet([{lst}]) x USING (tile_key, parcel_id)"
    )


def fingerprint(files: list[Path], aux: list[Path], keep: str) -> str:
    """Identity of everything that decides a zone's contents.

    Hashed because a zone can hold a couple of hundred tiles and this goes into the
    parquet footer.
    """
    parts = [[p.name, p.stat().st_size, p.stat().st_mtime_ns] for p in sorted(files + aux)]
    body = json.dumps([keep, parts], sort_keys=True).encode()
    return hashlib.sha256(body).hexdigest()


def is_current(dst: Path, fp: str) -> bool:
    """True when ``dst`` was written from exactly these inputs under this filter.

    A missing, truncated or unstamped file is not current.
    """
    if not dst.is_file():
        return False
    try:
        md = pq.ParquetFile(dst).schema_arrow.metadata or {}
    except (OSError, pa.ArrowException):
        return False
    return md.get(FP_KEY, b"").decode() == fp


def _metadata(path: Path) -> dict:
    try:
        return pq.ParquetFile(path).schema_arrow.metadata or {}
    except (OSError, pa.ArrowException):
        return {}


def simplify_tolerance(files: list[Path]) -> float | None:
    "The tolerance simplify_polygons stamped, so the release can state the real one."
    for p in files:
        stamp = _metadata(p).get(b"simplify_fingerprint", b"").decode()
        for field in stamp.split(";"):
            if field.startswith("tol="):
                return float(field[4:])
    return None


def _stamp(path: Path) -> dict:
    """The outline stage's stamp on ``path``, or ``{}``.

    Guarded like ``_metadata``, so one tile with a truncated stamp (a worker killed
    mid-write) cannot abort the merge after some zone partitions are rewritten and before
    ``_summary.json`` is, which is the incomplete state ``clear_partition`` prevents.
    """
    raw = _metadata(path).get(OUTLINE_PROVENANCE)
    if not raw:
        return {}
    try:
        d = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return d if isinstance(d, dict) else {}


def provenance(files: list[Path]) -> dict:
    "The outline stage's stamp, so a release can name the model it came from."
    for p in files:
        if stamp := _stamp(p):
            return stamp
    return {}


def over_cap(files: list[Path], max_km2: float) -> tuple[int, float]:
    """``(parcels, km2)`` the outline stage did not trace for being far over the area cap.

    outlines.py skips parcels over ``SKIP_FACTOR`` x the cap, so they are counted from
    each tile's stamp rather than from rows. A tile stamped with a different cap stops the
    merge: a larger one would have dropped parcels this merge keeps, and a smaller one
    would hide them from the totals.
    """
    n, km2 = 0, 0.0
    for p in files:
        raw = _metadata(p).get(OUTLINE_OVER_CAP)
        if not raw:
            continue
        d = json.loads(raw)
        if float(d["max_km2"]) != max_km2:
            raise SystemExit(
                f"{p.name}: outlines skipped parcels over {d['max_km2']} km2, but this merge "
                f"caps at {max_km2} km2; rerun the outlines with --max-km2 {max_km2}"
            )
        n += int(d["parcels"])
        km2 += float(d["area_m2"]) / 1e6
    return n, km2


def outline_specs(files: list[Path]) -> tuple[set[str], int]:
    """``(method ids the outline stage stamped, tiles carrying no readable id)``.

    Every file is opened, not just the first. ``fingerprint`` does not cover the stamp,
    so a resumed run can keep outlines written before the stamp existed and rewrite only
    the rest. Counting those lets the release say a year is mixed instead of attributing
    all of it to the one id the scan found first.
    """
    out, unrecorded = set(), 0
    for p in files:
        if spec := _stamp(p).get("spec"):
            out.add(spec)
        else:
            unrecorded += 1
    return out, unrecorded


def clear_partition(part: Path) -> None:
    """Remove a zone partition whose rerun retained nothing.

    Otherwise the previous run's part-0.parquet stays with no _summary.json entry, and
    fiboa_convert.discover_zones still converts it into a mixed-generation release.
    """
    if part.exists():
        shutil.rmtree(part)
        print(f"  cleared stale partition {part.name}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--in-root", type=Path, default=IN_ROOT)
    ap.add_argument("--aux-root", type=Path, default=AUX_ROOT)
    ap.add_argument("--no-aux", action="store_true", help="skip the patch-statistics join")
    ap.add_argument("--out-root", type=Path, default=OUT_ROOT)
    ap.add_argument(
        "--tmp-dir",
        type=Path,
        default=TMP_ROOT,
        help="DuckDB spill directory; must be outside --out-root",
    )
    ap.add_argument("--keep-list", type=Path, required=True)
    ap.add_argument("--empty-list", type=Path, required=True)
    ap.add_argument("--allow-missing", action="store_true", help="merge despite missing tiles")
    ap.add_argument("--no-cross-zone", action="store_true",
                    help="skip cross_zone_seams.py (claimed parcels keep the next zone's piece)")
    ap.add_argument("--force", action="store_true", help="rewrite zones that are already current")
    ap.add_argument("--max-km2", type=float, default=MAX_PARCEL_KM2)
    ap.add_argument(
        "--max-frac-water",
        type=float,
        default=MAX_FRAC_WATER,
        help="drop parcels with at least this io-lulc 2024 water fraction (2 keeps all)",
    )
    ap.add_argument("--threads", type=int, default=int(os.environ.get("SLURM_CPUS_PER_TASK", 8)))
    ap.add_argument("--memory", default="48GB")
    a = ap.parse_args()

    src, out = a.in_root / str(a.year), a.out_root / str(a.year)
    aux = None if a.no_aux else a.aux_root / str(a.year)
    expected, empty = read_tiles(a.keep_list), read_tiles(a.empty_list)
    have = {p.stem for p in src.glob("*.parquet")}
    unexpected, _ = classify(have, expected, empty)
    if unexpected:
        raise SystemExit(
            f"input tiles in neither --keep-list nor --empty-list: {sorted(unexpected)[:20]}"
        )
    aux_have = {p.stem for p in aux.glob("*.parquet")} if aux else None
    gaps = find_gaps(have, expected, empty, aux_have)
    report_gaps(gaps, a.allow_missing)
    out.mkdir(parents=True, exist_ok=True)
    # The spill directory must be outside the published tree, because a crash mid-COPY
    # leaves DuckDB's temp files behind, where the catalog's zone=*/*.parquet globs would
    # find them.
    tmp_dir = a.tmp_dir / f"merge-{a.year}-{os.getpid()}"
    root, spill = a.out_root.resolve(), a.tmp_dir.resolve()
    if spill == root or root in spill.parents:
        raise SystemExit(f"--tmp-dir {a.tmp_dir} is inside --out-root {a.out_root}")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    keep = keep_filter(a.max_km2, a.max_frac_water)

    by_zone: dict[str, list[str]] = {}
    for tk in sorted(have):
        by_zone.setdefault(tk[:2], []).append(tk)
    summary: dict = {
        "year": a.year,
        "max_km2": a.max_km2,
        "max_frac_water": a.max_frac_water,
        "filter": keep,
        "source": str(src),
        "aux": str(aux),
        "simplify_tolerance_m": None,
        "provenance": {},
        "spec": None,
        "specs": [],
        "tiles_unrecorded_spec": 0,
        "outline_skipped_over_cap": {"parcels": 0, "km2": 0.0, "over_km2": None},
        "allow_missing": bool(a.allow_missing),
        "missing": gaps,
        "tiles_expected": len(expected - empty),
        "tiles_present": len(have - empty),
        "zones": {},
    }
    prev = out / "_summary.json"
    prev_zones = json.loads(prev.read_text()).get("zones", {}) if prev.is_file() else {}
    t_all = time.perf_counter()
    con = duckdb.connect()
    try:
        con.sql("install spatial; load spatial")
        con.sql(f"set threads={a.threads}; set memory_limit='{a.memory}'")
        con.sql(f"set temp_directory='{tmp_dir}'")
        for z, tiles in by_zone.items():
            t = time.perf_counter()
            files = [src / f"{tk}.parquet" for tk in tiles]
            summary["simplify_tolerance_m"] = (
                summary["simplify_tolerance_m"] or simplify_tolerance(files)
            )
            summary["provenance"] = summary["provenance"] or provenance(files)
            specs, unrecorded = outline_specs(files)
            summary["specs"] = sorted(set(summary["specs"]) | specs)
            summary["tiles_unrecorded_spec"] += unrecorded
            n_over, km2_over = over_cap(files, a.max_km2)
            summary["outline_skipped_over_cap"]["parcels"] += n_over
            summary["outline_skipped_over_cap"]["km2"] += km2_over
            summary["outline_skipped_over_cap"]["over_km2"] = SKIP_FACTOR * a.max_km2
            axf = aux_files(aux, tiles)
            if aux and axf:
                check_aux_unique(con, axf)
            part = out / f"zone={z}"
            dst = part / "part-0.parquet"
            fp = fingerprint(files, axf, keep)
            if not a.force and is_current(dst, fp):
                print(f"zone {z}: current, skipped", flush=True)
                # Carry the previous run's counts forward so a fully resumed run still
                # reports real totals.
                summary["zones"][z] = {**prev_zones.get(z, {}), "skipped": True}
                continue
            lst = ", ".join(f"'{p}'" for p in files)
            stats = con.sql(
                f"select count(*), sum(({keep})::int), sum(area_m2)/1e6, "
                f"sum(case when {keep} then area_m2 end)/1e6 from read_parquet([{lst}])"
            ).fetchall()[0]
            assert stats is not None
            n_in, n_out, km2_in, km2_out = (v or 0 for v in stats)
            if not n_out:
                print(f"zone {z}: no retained parcels", flush=True)
                clear_partition(part)
                summary["zones"][z] = {
                    "parcels_in": n_in,
                    "parcels_out": 0,
                    "km2_in": km2_in,
                    "km2_out": 0.0,
                }
                continue
            part.mkdir(exist_ok=True)
            # Named *.tmp-<pid>, not *.parquet, so zone=*/*.parquet globs skip it and two
            # array tasks sharing a zone cannot overwrite each other's temp file.
            tmp = part / f"part-0.parquet.tmp-{os.getpid()}"
            try:
                con.sql(
                    f"COPY ({select_sql(files, axf)} WHERE {keep} "
                    f"ORDER BY ST_Hilbert(ST_Centroid(geometry), {WORLD})) "
                    f"TO '{tmp}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 50000, "
                    f"KV_METADATA {{{FP_KEY.decode()}: '{fp}'}})"
                )
                written = pq.ParquetFile(tmp).metadata.num_rows
                if written != n_out:
                    # The stats query bypasses the aux join, so a mismatch with it
                    # means the join fanned out.
                    raise SystemExit(
                        f"zone {z}: wrote {written:,} rows where the filter retains "
                        f"{n_out:,}; the aux join fanned out and parcel ids would not "
                        "be unique"
                    )
                os.replace(tmp, dst)
            finally:
                Path(tmp).unlink(missing_ok=True)
            dt = time.perf_counter() - t
            summary["zones"][z] = {
                "parcels_in": n_in,
                "parcels_out": n_out,
                "km2_in": km2_in,
                "km2_out": km2_out,
            }
            print(
                f"zone {z}: {n_in:,} -> {n_out:,} parcels, {km2_in:,.0f} -> {km2_out:,.0f} km2, "
                f"{dst.stat().st_size / 1e9:.2f} GB, {dt:.0f}s",
                flush=True,
            )
    finally:
        con.close()
        shutil.rmtree(tmp_dir, ignore_errors=True)

    # A mixed year (tiles rerun with a newer method, or outlines kept from before the stamp
    # existed) lists every id rather than whichever one the stamped tiles carry.
    ids = list(summary["specs"])
    if summary["tiles_unrecorded_spec"] or not ids:
        ids.append(SPEC_UNRECORDED)
    summary["spec"] = " / ".join(ids)
    keys = ("parcels_in", "parcels_out", "km2_in", "km2_out")
    counted = [v for v in summary["zones"].values() if all(k in v for k in keys)]
    tot = {k: sum(v[k] for v in counted) for k in keys}
    summary["total"] = tot
    summary["zones_skipped"] = sum(1 for v in summary["zones"].values() if v.get("skipped"))
    written = {int(z) for z, v in summary["zones"].items()
               if not v.get("skipped") and v.get("parcels_out")}
    if not a.no_cross_zone and written:
        skipped = {int(z) for z, v in summary["zones"].items() if v.get("skipped")}
        near = {(z - 2) % 60 + 1 for z in written} | {z % 60 + 1 for z in written}
        if skipped & near:
            # a resumed zone already holds seamed parcels; pairing it with a fresh neighbour
            # would union the same pieces twice
            raise SystemExit(f"zones {sorted(skipped & near)} were resumed next to rewritten "
                             "zones; rerun with --force so the cross-zone seams are redone")
        summary["cross_zone"] = "pending"
        prev.write_text(json.dumps(summary, indent=1))
        from cross_zone_seams import run as cross_zone

        r = cross_zone(a.out_root, a.year, written)
        summary["cross_zone"] = {"zones": r["zones"], "pairs": len(r["pairs"])}
        print(f"cross-zone seams: {len(r['pairs'])} pairs, {r['zones']}", flush=True)
    summary["seconds"] = time.perf_counter() - t_all
    # Written before the empty-result check, so a rerun that retains nothing does not
    # leave the previous run's _summary.json in place.
    prev.write_text(json.dumps(summary, indent=1))
    if not tot["parcels_out"]:
        raise SystemExit("no retained parcels in any zone")
    print(
        f"total: {tot['parcels_in']:,} -> {tot['parcels_out']:,} parcels, "
        f"{tot['km2_in']:,.0f} -> {tot['km2_out']:,.0f} km2, "
        f"{summary['zones_skipped']} zones skipped, {summary['seconds'] / 60:.0f} min"
    )
    if a.allow_missing and gaps:
        n = sum(len(v) for v in gaps.values())
        print(f"INCOMPLETE: built with --allow-missing over {n} missing input(s)")


if __name__ == "__main__":
    main()
