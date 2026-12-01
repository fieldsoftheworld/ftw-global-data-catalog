#!/usr/bin/env python3
"""Run every gate. Exit non-zero if any fails.

The list is explicit rather than globbed so that the gates are visible in one
place and adding one is a deliberate edit. Run from anywhere:

    python3 tests/run_all.py
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

TESTS = [
    "test_links.py",
    "test_git_ext.py",
    "test_counts.py",
    "test_published_counts.py",
    "test_adopt_vector_release.py",
    "test_readme_images.py",
    "test_build_vector_items.py",
    "test_build_raster_items.py",
    "test_thumbnails.py",
    "test_publish.py",
    "test_upload_data.py",
    "test_raster_index_lite.py",
    "test_indexes.py",
    "test_stac_valid.py",
    "test_v03_metadata.py",
    "test_portolan_conformance.py",
]

failed = []
for name in TESTS:
    path = HERE / name
    if not path.exists():
        # A listed gate that is absent must fail loudly; skipping reports green for a gate nobody ran.
        print(f"\nerror  {name} is listed in TESTS but does not exist")
        failed.append(f"{name} (missing)")
        continue
    print(f"\n=== {name} " + "=" * (60 - len(name)), flush=True)
    if subprocess.run([sys.executable, str(path)]).returncode != 0:
        failed.append(name)

print()
if failed:
    print("FAILED: " + ", ".join(failed))
    raise SystemExit(1)
print("all gates passed")
