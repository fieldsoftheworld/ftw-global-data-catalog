"""Stamp common field-coverage card previews without rebuilding collections."""

import argparse
import hashlib
import json
from pathlib import Path

from png_stats import dimensions


def stamp(collection, image):
    """Change only the thumbnail asset; preserve counts, links and data assets."""
    doc = json.loads(collection.read_text())
    year = int(collection.parent.name)
    if year not in range(2017, 2026):
        raise ValueError("Unexpected vector year")
    data = image.read_bytes()
    if dimensions(data) != (1024, 571):
        raise ValueError("Unexpected preview frame")
    asset = doc["assets"]["thumbnail"]
    if asset["href"] != "./thumbnail.png":
        raise ValueError("Unexpected thumbnail location")
    asset.update({
        "title": f"Fields {year} rendered with the field coverage style",
        "description": (
            f"Global preview of the {year} fields, rendered from this collection's "
            "PMTiles with the field coverage style (`styles/coverage`)."
        ),
        "file:size": len(data),
        "file:checksum": "1220" + hashlib.sha256(data).hexdigest(),
    })
    collection.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")


def main():
    """Stamp staged collection/thumbnail pairs after their render QA passes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vector-root", type=Path, required=True)
    args = parser.parse_args()
    for year in range(2017, 2026):
        root = args.vector_root / str(year)
        stamp(root / "collection.json", root / "thumbnail.png")


if __name__ == "__main__":
    main()
