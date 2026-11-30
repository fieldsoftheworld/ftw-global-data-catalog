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
        f"As of {checked_date}, the published vector index lists "
        f"**{sum(counts.values()):,} predicted field boundaries** for "
        f"{min(counts)}–{max(counts)}. The updated releases (2018 and 2020–2025) "
        f"hold **{updated:,}** of them. Each year is counted separately, so a "
        "field mapped in several years appears once per year. The totals sum "
        "`n_parcels` over every zone file in [the published vector index]"
        "(https://data.source.coop/ftw/global-data-2e/index/vector.parquet)."
    )


# The summary sentence in a catalog description, in its current or earlier wording.
SUMMARY_RE = re.compile(
    r"\s*(?:As of \d{4}-\d{2}-\d{2}, the published vector index"
    r"|Published inventory checked).*?index/vector\.parquet\)\."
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
        # Replace the summary where it sits; the root description continues
        # after it, so stripping to the end would drop the 1st Edition text.
        plain = " " + text.replace("**", "")
        description, n = SUMMARY_RE.subn(
            lambda _, p=plain: p, doc["description"], count=1
        )
        doc["description"] = description if n else doc["description"] + plain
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
