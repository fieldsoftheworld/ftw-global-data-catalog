"""Summary updates preserve public links and reject ambiguous inventories."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from published_counts import refresh, totals


class PublishedCountsTests(unittest.TestCase):
    def test_invalid_counts(self):
        for count in (None, -1, 2.5, True):
            with self.assertRaises(ValueError):
                totals([{"year": 2020, "zone": 1, "n_parcels": count}])
        row = {"year": 2020, "zone": 1, "n_parcels": 4}
        with self.assertRaises(ValueError):
            totals([row, row])

    def test_update_is_idempotent_and_preserves_assets(self):
        rows = [{"year": y, "zone": 1, "n_parcels": y} for y in range(2017, 2026)]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "vector").mkdir()
            readme = "# Fields\n\nKeep this caveat.\n\n## Collections\n\n"
            readme += "| Year | Processing | Raster tiles | Predicted parcels |\n|---|---|---:|---:|\n"
            for row in rows:
                year = row["year"]
                readme += (
                    f"| [{year}](./{year}/collection.json) | Updated | 123 | 999 |\n"
                )
            for name in ("README.md", "vector/README.md"):
                (root / name).write_text(readme)
            doc = {"description": "Keep provenance.", "links": [{"href": "keep.json"}]}
            for name in ("catalog.json", "vector/catalog.json"):
                (root / name).write_text(json.dumps(doc))
            refresh(root, rows, "2026-11-30")
            before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
            refresh(root, rows, "2026-11-30")
            self.assertEqual(before, {p: p.read_bytes() for p in before})
            text = (root / "README.md").read_text()
            self.assertIn(
                "[2020](./2020/collection.json) | Updated | 123 | 2,020 |", text
            )
            self.assertIn("Keep this caveat.", text)
            self.assertEqual(
                json.loads((root / "catalog.json").read_text())["links"], doc["links"]
            )

    def test_catalog_summary_replaced_in_place(self):
        rows = [{"year": y, "zone": 1, "n_parcels": y} for y in range(2017, 2026)]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "vector").mkdir()
            readme = "# Fields\n\nIntro.\n\n"
            readme += "| Year | Processing | Raster tiles | Predicted parcels |\n|---|---|---:|---:|\n"
            for y in range(2017, 2026):
                readme += f"| [{y}](./{y}/collection.json) | Updated | 1 | 2 |\n"
            for name in ("README.md", "vector/README.md"):
                (root / name).write_text(readme)
            old = (
                "Head. Published inventory checked 2026-11-01: 1 records. Counts sum "
                "`n_parcels` in [the index](https://x/index/vector.parquet). Tail."
            )
            for name in ("catalog.json", "vector/catalog.json"):
                (root / name).write_text(json.dumps({"description": old}))
            refresh(root, rows, "2026-11-30")
            text = json.loads((root / "catalog.json").read_text())["description"]
            self.assertTrue(text.startswith("Head. As of 2026-11-30,"), text)
            self.assertTrue(text.endswith("vector.parquet). Tail."), text)
            self.assertNotIn("Published inventory", text)


if __name__ == "__main__":
    unittest.main()
