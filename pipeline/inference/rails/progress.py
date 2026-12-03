"""Per-year progress of the RAILS COG run: counts, pair integrity, fingerprints, throughput, ETA.

Read-only. Usage: python3 progress.py [--fingerprints]   (fingerprint scan opens every QA JSON)
"""

import json
import sys
import time
from collections import Counter
from pathlib import Path

R = Path("/projects/bjey/isaaccorley/ftw-rails-inference")
YEARS = (2022, 2021, 2020, 2019, 2017)


def zone_gzd(tk: str) -> tuple[str, str]:
    return tk[:2], tk[:3]


def main() -> None:
    scan_fp = "--fingerprints" in sys.argv
    now = time.time()
    total_left = 0
    print(f"{'year':>4} {'expected':>8} {'existing':>8} {'remain0':>7} {'done':>6} {'left':>6} "
          f"{'orphan':>6} {'qa_only':>7} {'TB':>5}")
    for y in YEARS:
        h = R / "inputs/handoff"
        keep = (h / f"keep_{y}.txt").read_text().split()
        rem = set((h / f"remaining_{y}.txt").read_text().split())
        existing = json.loads((h / f"existing_{y}.json").read_text())
        done, orphan, qa_only, nbytes, fps = 0, [], [], 0, Counter()
        for tk in rem:
            z, g = zone_gzd(tk)
            cog = R / f"out/raster/{y}/zone={z}/gzd={g}/{tk}/{tk}.tif"
            qa = R / f"out/_qa/{y}/{tk}.json"
            c, q = cog.exists(), qa.exists()
            if c and q and cog.stat().st_size > 0 and qa.stat().st_size > 0:
                done += 1
                nbytes += cog.stat().st_size
                if scan_fp:
                    fps[json.loads(qa.read_text())["prov"]["fingerprint"]] += 1
            elif c:
                orphan.append(tk)
            elif q:
                qa_only.append(tk)
        left = len(rem) - done
        total_left += left
        print(f"{y:>4} {len(keep):>8} {len(existing):>8} {len(rem):>7} {done:>6} {left:>6} "
              f"{len(orphan):>6} {len(qa_only):>7} {nbytes / 1e12:>5.2f}")
        if orphan:
            print(f"     COG without QA (reconcile, do not delete): {orphan[:5]}")
        if fps:
            print(f"     fingerprints: {dict(fps)}")
    # Rate from QA mtimes over the last hour across all years.
    last_hour = sum(1 for p in (R / "out/_qa").glob("*/*.json") if now - p.stat().st_mtime < 3600)
    print(f"\ntiles in last hour: {last_hour}   remaining (all years): {total_left}")
    if last_hour:
        print(f"ETA at this rate: {total_left / last_hour:.1f} h ({total_left / last_hour / 24:.1f} d)")


if __name__ == "__main__":
    main()
