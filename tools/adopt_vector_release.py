"""Adopt receipt-bound generated vector metadata without rebuilding data.

Input: a production release directory containing publication.json,
publication-plan.json and artifacts/vector/YEAR/. Reapply apply_v03_metadata.py
after adoption to retain this repository's Portolan conventions. No uploads.
"""

import argparse
import hashlib
import json
from pathlib import Path


def adopt(release, catalog):
    """Validate the complete document set before replacing any local metadata."""
    raw = (release / "publication-plan.json").read_bytes()
    proof = json.loads((release / "publication.json").read_text())
    if (
        not proof.get("published")
        or not proof.get("pass")
        or hashlib.sha256(raw).hexdigest() != proof["plan_sha256"]
    ):
        raise ValueError("Publication receipt does not bind the plan")
    plan = json.loads(raw)
    year = proof["year"]
    if plan["year"] != year or plan["filter_generation"] != "cross-zone-v3":
        raise ValueError("Unexpected release generation/year")
    selected = {}
    for name, row in plan["metadata"].items():
        path = Path(name)
        if not name.startswith(f"vector/{year}/") or path.suffix not in (
            ".json",
            ".md",
        ):
            continue
        if ".." in path.parts:
            raise ValueError("Unsafe metadata path")
        src = release / "artifacts" / path
        # Unchanged styles may already be in the checkout, instead of restaged.
        if not src.is_file() and "styles" in path.parts:
            src = catalog / path
        data = src.read_bytes()
        if (
            len(data) != row["bytes"]
            or hashlib.sha256(data).hexdigest() != row["sha256"]
        ):
            raise ValueError(f"Metadata byte binding differs: {name}")
        selected[path] = data
    thumbnail = f"vector/{year}/thumbnail.png"
    row = plan["payload"][thumbnail]
    data = (release / "artifacts" / thumbnail).read_bytes()
    if len(data) != row["bytes"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise ValueError("Thumbnail byte binding differs")
    selected[Path(thumbnail)] = data
    required = {
        Path(f"vector/{year}/{name}")
        for name in ("README.md", "AGENTS.md", "collection.json")
    }
    required |= {
        Path(f"vector/{year}/utm{z:02d}/utm{z:02d}.json") for z in range(1, 61)
    }
    if not required <= selected.keys():
        raise ValueError("Incomplete vector metadata snapshot")
    for path, data in selected.items():
        target = catalog / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return {
        "year": year,
        "documents": len(selected),
        "publication_sha256": hashlib.sha256(
            (release / "publication.json").read_bytes()
        ).hexdigest(),
        "plan_sha256": proof["plan_sha256"],
    }


def main():
    """Adopt one explicitly selected, completed release."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--catalog", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(adopt(args.release, args.catalog)))


if __name__ == "__main__":
    main()
