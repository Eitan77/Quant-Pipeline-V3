"""Save reports and heatmaps on completed common replay hours."""
import argparse
import json
from pathlib import Path

from heatmap import render
from run_dual import summarize


def read_run(folder):
    results = {}
    with (folder / "results.jsonl").open() as stream:
        for line in stream:
            if line.endswith("\n"):
                row = json.loads(line)
                hour = row["hour"][:11]
                if hour in results:
                    raise ValueError(f"Multiple segments for {hour}; reconcile before comparing")
                results[hour] = row["result"]
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("legacy", type=Path)
    parser.add_argument("dual", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    baseline = read_run(args.legacy)
    dual = read_run(args.dual)
    shared = sorted(baseline.keys() & dual.keys())
    if not shared:
        parser.error("No completed common hours")
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "scope.json").open("w") as file:
        json.dump({"comparison_hours_utc": shared, "status": "partial",
                   "units": "USD; combined strategy settlement-floor P&L"}, file, indent=2)
    for name, results in (("legacy", baseline), ("dual", dual)):
        location = args.output / name
        location.mkdir(exist_ok=True)
        summarize(location, [(hour, results[hour]) for hour in shared])
        render(location / "summary.csv", location / "pnl.svg",
               f"Partial {name} replay · {len(shared)} common UTC hour(s)")
