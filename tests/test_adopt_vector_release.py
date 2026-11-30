"""Reject incomplete or altered release snapshots before changing the catalog."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from adopt_vector_release import adopt


class AdoptionTests(unittest.TestCase):
    def test_complete_snapshot_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            release, catalog = Path(tmp) / "release", Path(tmp) / "catalog"
            release.mkdir()
            catalog.mkdir()
            names = ["README.md", "AGENTS.md", "collection.json", "thumbnail.png"]
            names += [f"utm{z:02d}/utm{z:02d}.json" for z in range(1, 61)]
            metadata, payload = {}, {}
            for name in names:
                key = f"vector/2020/{name}"
                data = name.encode()
                path = release / "artifacts" / key
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                row = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                (payload if name.endswith(".png") else metadata)[key] = row
            plan = {
                "year": 2020,
                "filter_generation": "cross-zone-v3",
                "metadata": metadata,
                "payload": payload,
            }

            def save_plan():
                raw = json.dumps(plan).encode()
                (release / "publication-plan.json").write_bytes(raw)
                proof = {
                    "year": 2020,
                    "published": True,
                    "pass": True,
                    "plan_sha256": hashlib.sha256(raw).hexdigest(),
                }
                (release / "publication.json").write_text(json.dumps(proof))

            save_plan()
            file = release / "artifacts/vector/2020/README.md"
            file.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "byte binding"):
                adopt(release, catalog)
            self.assertEqual(list(catalog.iterdir()), [])
            file.write_bytes(b"README.md")
            row = metadata.pop("vector/2020/utm60/utm60.json")
            save_plan()
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                adopt(release, catalog)
            self.assertEqual(list(catalog.iterdir()), [])
            metadata["vector/2020/utm60/utm60.json"] = row
            save_plan()
            (release / "publication-plan.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "does not bind"):
                adopt(release, catalog)
            self.assertEqual(list(catalog.iterdir()), [])
            save_plan()
            self.assertEqual(adopt(release, catalog)["documents"], 64)
            self.assertEqual(
                (catalog / "vector/2020/README.md").read_bytes(), b"README.md"
            )


if __name__ == "__main__":
    unittest.main()
