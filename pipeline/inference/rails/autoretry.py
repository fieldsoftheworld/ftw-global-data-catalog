#!/usr/bin/env python3
"""Resubmit failed/timed-out 2017/2019 c18 chunks (same frozen manifest, same index).

One pass per call. A chunk is retried only if no attempt COMPLETED and none is
pending/running, at most MAX_RETRIES times. Prints one line per action.
"""
import datetime
import subprocess
from collections import defaultdict

R = "/projects/bjey/isaaccorley/ftw-rails-inference"
YEARS = (2017, 2019)
MAX_RETRIES = 3
BAD = ("FAILED", "TIMEOUT", "NODE_FAIL", "OUT_OF_MEMORY", "CANCELLED", "PREEMPTED", "BOOT_FAIL")
LIVE = ("PENDING", "RUNNING", "REQUEUED", "RESIZING", "SUSPENDED", "CONFIGURING", "COMPLETING")


def sacct(name: str) -> list[list[str]]:
    out = subprocess.run(
        ["sacct", "-X", "-n", "-P", "--name", name, "-S", "2026-11-30T20:00",
         "--format=JobID,State,Account,NodeList"],
        capture_output=True, text=True, check=True).stdout
    return [line.split("|") for line in out.splitlines() if line.strip()]


def indices(spec: str) -> list[int]:
    """Array indices from '398' or a pending range like '[0-404%8]' / '[3,7-9]'."""
    spec = spec.strip("[]").split("%")[0]
    out = []
    for part in spec.split(","):
        lo, _, hi = part.partition("-")
        out.extend(range(int(lo), int(hi or lo) + 1))
    return out


def main() -> None:
    for year in YEARS:
        attempts = defaultdict(list)  # idx -> [(state, account, node)]
        for job, state, account, node in sacct(f"ftw-cogs-{year}"):
            if "_" not in job:
                continue
            for idx in indices(job.split("_", 1)[1]):
                attempts[idx].append((state.split()[0], account, node))
        for idx, tries in sorted(attempts.items()):
            states = [s for s, _, _ in tries]
            if "COMPLETED" in states or any(s in LIVE for s in states):
                continue
            fails = [t for t in tries if t[0] in BAD]
            if not fails:
                continue
            if len(fails) > MAX_RETRIES:
                print(f"GIVE_UP {year} chunk {idx}: {len(fails)} failures {fails}")
                continue
            account = fails[-1][1]
            jid = subprocess.run(
                ["sbatch", "--parsable", f"--account={account}", f"--array={idx}",
                 "--exclude=rails04,rails08",
                 f"--export=ALL,YEAR={year},JOBLIST={R}/jobs/joblist_{year}_c18.txt",
                 f"--output={R}/logs/%A_%a.out", f"--error={R}/logs/%A_%a.err",
                 f"--job-name=ftw-cogs-{year}", f"{R}/jobs/ftw-cogs-list.sbatch"],
                capture_output=True, text=True, check=True).stdout.strip()
            now = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%MZ")
            msg = (f"{year} chunk {idx} {fails[-1][0]} on {fails[-1][2]} "
                   f"(failure {len(fails)}); autoretry -> {jid} ({account})")
            with open(f"{R}/NOTES.md", "a") as notes:
                notes.write(f"- {now} {msg}\n")
            print(f"RETRY {msg}")


if __name__ == "__main__":
    main()
