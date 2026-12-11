"""Use spare local cores to populate the shared hourly decode cache ahead of replay."""
import argparse
import shutil
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from dual_cache import captured_rows
from shared_decode import cache_path, decoded_rows


def prefetch(task):
    root, sources = task
    location = cache_path(sources, root)
    if location.exists() or location.with_suffix(".lock").exists():
        return
    if shutil.disk_usage(root).free < 12 * 1024**3:
        return
    for _ in decoded_rows(sources, {}, root, captured_rows, populate_only=True):
        pass
    if location.exists():
        print(f"{location.name} {location.stat().st_size:,} compressed bytes", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("shared", type=Path)
    parser.add_argument("--from-hour", default="")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    args.shared.mkdir(parents=True, exist_ok=True)
    hours = defaultdict(list)
    for raw in sorted(args.input.rglob("*_raw.jsonl.gz")):
        hour = raw.name[:11]
        if hour >= args.from_hour:
            hours[hour].append(raw)
    tasks = [(args.shared, sources) for _, sources in sorted(hours.items())]
    with ProcessPoolExecutor(args.workers) as pool:
        tuple(pool.map(prefetch, tasks))
