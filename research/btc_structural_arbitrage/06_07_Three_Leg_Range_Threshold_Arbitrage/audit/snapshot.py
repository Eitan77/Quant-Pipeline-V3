"""Save reports and heatmaps on completed common replay hours."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

from heatmap import render
from run_dual import summarize


def read_run(folder):
    groups = defaultdict(list)
    with (folder / "results.jsonl").open() as stream:
        for line in stream:
            if line.endswith("\n"):
                row = json.loads(line)
                hour = row["hour"][:11]
                groups[hour].append(row["result"])
    return {hour: combine(segments) for hour, segments in groups.items()}


def combine(segments):
    if len(segments) == 1:
        return segments[0]
    # Historical baseline settles each recorder segment separately. Add its
    # recorded floor contributions when grouping those segments by UTC hour.
    first = segments[0]
    scenarios = []
    for i, sample in enumerate(first["scenarios"]):
        entries = [segment["scenarios"][i] for segment in segments]
        totals = [sum(entry[j] for entry in entries) for j in range(1, 4)]
        counts = [[sum(entry[group][k] for entry in entries) for k in range(len(sample[group]))]
                  for group in (4, 5)]
        scenarios.append([sample[0], *totals, *counts])
    audit = [max((s["audit"][i] for s in segments), key=lambda x: x[2])
             for i in range(len(scenarios))]
    result = dict(scenarios=scenarios, audit=audit)
    if all("clock_signals" in segment for segment in segments):
        result["clock_signals"] = [[sum(s["clock_signals"][i][k] for s in segments)
                                    for k in range(len(first["clock_signals"][i]))]
                                   for i in range(len(scenarios))]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("legacy", type=Path)
    parser.add_argument("dual", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--expected-common", type=int)
    args = parser.parse_args()
    baseline = read_run(args.legacy)
    dual = read_run(args.dual)
    shared = sorted(baseline.keys() & dual.keys())
    complete = args.expected_common is not None and len(shared) == args.expected_common
    if not shared:
        parser.error("No completed common hours")
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "scope.json").open("w") as file:
        json.dump({"comparison_hours_utc": shared, "status": "recorded_common_scope_complete" if complete else "partial",
                   "units": "USD; combined strategy settlement-floor P&L"}, file, indent=2)
    for name, results in (("legacy", baseline), ("dual", dual)):
        location = args.output / name
        location.mkdir(exist_ok=True)
        summarize(location, [(hour, results[hour]) for hour in shared])
        render(location / "summary.csv", location / "pnl.svg",
               f"{'Matched' if complete else 'Partial'} {name} replay · {len(shared)} common UTC hour(s)")
