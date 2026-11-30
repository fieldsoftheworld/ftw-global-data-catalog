"""Refresh summary documents from a saved copy of the published vector index.

Use a staging directory containing current public README/catalog bytes. This
tool writes only four summary documents; it never publishes or rebuilds data.
"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path


def totals(rows):
    """Count each year/zone once; reject missing or invalid measurements."""
    counts = defaultdict(int)
    zones = defaultdict(int)
    seen = set()
    for row in rows:
        key = (row["year"], row["zone"])
        count = row["n_parcels"]
        if key in seen or type(count) is not int or count < 0:
            raise ValueError("Duplicate partition or invalid parcel count")
        seen.add(key)
        counts[key[0]] += count
        zones[key[0]] += 1
    if not seen:
        raise ValueError("Empty published vector index")
    return dict(sorted(counts.items())), zones


def summary(counts, updated_years, checked_date):
    """Describe field-year counts without conflating repeated physical fields."""
    updated = sum(counts[y] for y in updated_years)
    return (
        f"Published inventory checked {checked_date}: **{sum(counts.values()):,} "
        f"predicted field-boundary records** across {min(counts)}–{max(counts)}. "
        f"The updated releases (2018 and 2020–2025) contain **{updated:,} records**; "
        "2017 and 2019 retain their historical releases. These are field-year "
        "records, not unique physical fields across years. Counts sum `n_parcels` "
        "once per zone file in [the published vector index]"
        "(https://data.source.coop/ftw/global-data-2e/index/vector.parquet). "
        "The separate high-latitude filtering correction has not been applied."
    )


def refresh(root, rows, checked_date):
    """Update only the inventory paragraph, year table and catalog description."""
    counts, _ = totals(rows)
    updated = {2018, 2020, 2021, 2022, 2023, 2024, 2025}
    if set(counts) != set(range(2017, 2026)):
        raise ValueError(
            "Review release coverage before changing the nine-year summary"
        )
    text = summary(counts, updated, checked_date)
    for name in ("README.md", "vector/README.md"):
        path = root / name
        old = path.read_text()
        # Current published summaries put parcels last. Preserve links, raster
        # counts and processing labels; refuse a different table layout.
        if "| Year | Processing | Raster tiles | Predicted parcels |" not in old:
            raise ValueError(f"Review collections table layout in {name}")
        new = old
        for year, count in counts.items():
            pattern = rf"^(\| \[{year}\]\([^\n]+?\) \|[^\n]*\| )[^|\n]+( \|)$"
            new, n = re.subn(
                pattern, lambda m: m[1] + f"{count:,}" + m[2], new, flags=re.M
            )
            if n != 1:
                raise ValueError(f"Ambiguous year {year} in {name}")
        new = re.sub(
            r"<!-- published-counts -->.*?<!-- /published-counts -->\n\n",
            "",
            new,
            flags=re.S,
        )
        heading_end = new.index("\n\n", new.index("# ")) + 2
        new = (
            new[:heading_end]
            + "<!-- published-counts -->\n"
            + text
            + "\n<!-- /published-counts -->\n\n"
            + new[heading_end:]
        )
        path.write_text(new)
    for name in ("catalog.json", "vector/catalog.json"):
        path = root / name
        doc = json.loads(path.read_text())
        description = doc["description"]
        description = re.sub(r" Published inventory checked .*", "", description)
        doc["description"] = description + " " + text.replace("**", "")
        path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")


def main():
    """Read the small index and refresh an explicitly selected staging tree."""
    import pyarrow.parquet as pq

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--catalog-root", type=Path, required=True)
    parser.add_argument("--checked-date", required=True)
    args = parser.parse_args()
    refresh(args.catalog_root, pq.read_table(args.index).to_pylist(), args.checked_date)


if __name__ == "__main__":
    main()
