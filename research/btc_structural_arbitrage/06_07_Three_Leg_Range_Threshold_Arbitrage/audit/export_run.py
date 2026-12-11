"""Export a replay and its coverage receipt without including source market data."""
import argparse
import gzip
import json
from pathlib import Path

from heatmap import render
from run_dual import CONFIG, summarize


def load_jsonl(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.endswith("\n")]


def export(source, target, expected_hours):
    receipts = load_jsonl(source / "coverage.jsonl")
    results = load_jsonl(source / "results.jsonl")
    seen = {r["hour"]: r for r in receipts}
    complete = {r["hour"] for r in results}
    if len(results) != len(complete):
        raise ValueError("Duplicate scenario results for a replay key")
    missing_results = [hour for hour, r in seen.items() if r.get("triangles", 0) and hour not in complete]
    runtime_errors = [hour for hour, r in seen.items() if r.get("error") or r.get("source_errors")]
    metadata_exclusions = [hour for hour, r in seen.items() if r.get("triangles") == 0]
    manifest_mismatches = [hour for hour, r in seen.items() if r.get("original_manifest_exact") is False]
    tracked = set(seen) | complete
    if any(len(row["result"]["scenarios"]) != len(CONFIG) for row in results):
        raise ValueError("Some hours are missing capital or latency scenarios")
    coverage = {
        "expected_keys": expected_hours,
        "observed_keys": len(tracked),
        "replayed_keys": len(complete),
        "expected_keys_reconciled": len(tracked) == expected_hours and not missing_results,
        "runtime_or_source_errors": runtime_errors,
        "original_manifest_mismatches": manifest_mismatches,
        "metadata_exclusions_no_valid_triangle": metadata_exclusions,
        "missing_results": missing_results,
    }
    target.mkdir(parents=True, exist_ok=True)
    (target / "status.json").write_text(json.dumps(coverage, indent=2) + "\n", encoding="utf-8")
    for name, data in (("coverage", receipts), ("results", results)):
        with gzip.open(target / (name + ".jsonl.gz"), "wt", encoding="utf-8") as stream:
            stream.writelines(json.dumps(row, separators=(",", ":")) + "\n" for row in data)
    if results:
        summarize(target, [(row["hour"], row["result"]) for row in results])
        label = "Recorded scope" if coverage["expected_keys_reconciled"] else "Partial"
        render(target / "summary.csv", target / "pnl.svg", f"{label} {source.name} · {len(results)} replay keys")
    print(json.dumps(coverage))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--expected", type=int, required=True)
    args = parser.parse_args()
    export(args.run, args.output, args.expected)
