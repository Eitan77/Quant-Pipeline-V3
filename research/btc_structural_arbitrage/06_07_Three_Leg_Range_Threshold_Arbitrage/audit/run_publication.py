"""Run the publication-by-order latency matrix using one L2 preparation per hour."""
import argparse
import json
import os
import subprocess
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import run_dual as runner
from dual_cache import cache
from batch_settlement import cpu_mark
from settlement_mark import payouts

FEEDS = (0, 1, 3, 5, 7, 10, 15, 20)
runner.CONFIG = [c for c in runner.CONFIG if c["delay_ms"] <= 15]


TAPE = None


def init_worker(index):
    global TAPE
    TAPE = index


def prepare(files, prefix, decoded, all_hedges=False):
    return cache(files, prefix, 0, 0, "publication", decoded, TAPE, all_hedges)


def ledger_rows(receipt, cash, pending):
    rows = []
    for i in range(len(runner.CONFIG)):
        while pending[i] and pending[i][0][0] <= receipt["first"]:
            _, pay, _ = pending[i].pop(0)
            cash[i] += pay
        rows.append((cash[i], sum(x[2] for x in pending[i]), pending[i]))
    return rows


def replay(engine, prefix, receipt, rows, feed):
    ledger = prefix.with_suffix(f".ledger-{feed}")
    with ledger.open("w") as out:
        for cash, locked, pending in rows:
            out.write(f"{cash} {locked} {len(pending)}\n")
            out.writelines(f"{t} {pay} {due}\n" for t, pay, due in pending)
    args = [engine, str(receipt["close"] * runner.NS), str(2**31 - 1), "0",
            prefix.with_suffix(".meta"), ledger, prefix.with_suffix(".bin"), str(feed)]
    return json.loads(subprocess.check_output(args, text=True, env=dict(os.environ, CONFIRM_EXTRA_MS="0")))


def run(args):
    global FEEDS
    if args.execution_policies or args.early_entry or args.all_policies:
        from execution_policies import scenarios
        runner.CONFIG = scenarios(args.early_entry or args.all_policies, args.all_policies)
        FEEDS = (1, 3, 5, 10)
    hours = defaultdict(list)
    for path in sorted(args.input.rglob("*_raw.jsonl.gz")):
        hours[path.name[:11]].append(path)
    args.output.mkdir(parents=True, exist_ok=args.resume)
    work = args.output / "work"
    work.mkdir(exist_ok=args.resume)
    settled = payouts(args.catalog)
    cash = {f: [c["capital_usd"] * runner.SCALE for c in runner.CONFIG] for f in FEEDS}
    pending = {f: [[] for _ in runner.CONFIG] for f in FEEDS}
    ordered = sorted(hours)
    inventory = {h: list(map(str, hours[h])) for h in ordered}
    results_path = args.output / "results.jsonl"
    input_path = args.output / "input.json"
    config_path = args.output / "scenarios.json"
    completed = 0
    if args.resume:
        if json.loads(config_path.read_text()) != runner.CONFIG:
            raise ValueError("Cannot resume with a different scenario matrix")
        inventory = json.loads(input_path.read_text())
        hours = {hour: [Path(path) for path in paths] for hour, paths in inventory.items()}
        ordered = sorted(hours)
        with results_path.open("r+b") as previous:
            while line := previous.readline():
                if not line.endswith(b"\n"):
                    previous.seek(-len(line), 1)
                    previous.truncate()
                    break
                row = json.loads(line)
                if completed >= len(ordered) or row["hour"] != ordered[completed]:
                    raise ValueError("Replay results do not match their input inventory")
                receipt = row.get("coverage", {})
                answers = row.get("feeds", {})
                if answers and set(map(int, answers)) != set(FEEDS):
                    raise ValueError("Cannot resume with different feed latency settings")
                for feed, answer in answers.items():
                    f = int(feed)
                    ledger_rows(receipt, cash[f], pending[f])
                    runner.update_accounts(answer, receipt["close"], cash[f], pending[f])
                completed += 1
    else:
        config_path.write_text(json.dumps(runner.CONFIG, indent=2))
        input_path.write_text(json.dumps(inventory, indent=2))
    tape = None
    if args.tape is not None:
        from maker_tape import index_tape
        tape = index_tape(args.tape)
    with ProcessPoolExecutor(args.workers, initializer=init_worker, initargs=(tape,)) as prep, ThreadPoolExecutor(8) as engines, results_path.open("a" if args.resume else "w", buffering=1) as out:
        jobs = {}
        for i in range(completed, len(ordered)):
            hour = ordered[i]
            for future_hour in ordered[i:i + args.workers]:
                if future_hour not in jobs:
                    jobs[future_hour] = prep.submit(prepare, hours[future_hour], work / future_hour, args.decoded, args.all_hedges)
            prefix = work / hour
            try:
                receipt = jobs.pop(hour).result()
            except (OSError, ValueError, KeyError) as exc:
                out.write(json.dumps(dict(hour=hour, error=str(exc))) + "\n")
                print(i + 1, hour, "ERROR", exc, flush=True)
                continue
            result = {}
            if receipt["triangles"]:
                ledgers = {f: ledger_rows(receipt, cash[f], pending[f]) for f in FEEDS}
                tasks = {f: engines.submit(replay, args.engine, prefix, receipt, ledgers[f], f) for f in FEEDS}
                result = {f: task.result() for f, task in tasks.items()}
                for answer in result.values():
                    cpu_mark(answer, settled)
                for f, answer in result.items():
                    runner.update_accounts(answer, receipt["close"], cash[f], pending[f])
            out.write(json.dumps(dict(hour=hour, coverage=receipt, feeds=result), separators=(",", ":")) + "\n")
            for ext in (".exchange", ".bot", ".bin"):
                prefix.with_suffix(ext).unlink(missing_ok=True)
            print(f"{i + 1}/{len(ordered)} {hour} triangles={receipt['triangles']} feeds={len(result)}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "engine", "output", "decoded"):
        parser.add_argument(name, type=Path)
    parser.add_argument("catalog", type=Path, nargs="+")
    parser.add_argument("--execution-policies", action="store_true")
    parser.add_argument("--all-policies", action="store_true")
    parser.add_argument("--all-hedges", action="store_true")
    parser.add_argument("--early-entry", action="store_true")
    parser.add_argument("--tape", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--workers", type=int, default=8)
    options = parser.parse_args()
    if (options.early_entry or options.all_policies) != (options.tape is not None):
        parser.error("maker scenarios require --tape")
    run(options)
