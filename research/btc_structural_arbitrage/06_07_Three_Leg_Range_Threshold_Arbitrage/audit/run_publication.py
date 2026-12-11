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
from settlement_mark import payouts

FEEDS = (0, 1, 3, 5, 7, 10, 15, 20)
runner.CONFIG = [c for c in runner.CONFIG if c["delay_ms"] <= 15]


def prepare(files, prefix, decoded):
    return cache(files, prefix, 0, 0, "publication", decoded)


def replay(engine, prefix, receipt, cash, pending, feed, settled):
    ledger = prefix.with_suffix(f".ledger-{feed}")
    with ledger.open("w") as out:
        for i in range(len(runner.CONFIG)):
            while pending[i] and pending[i][0][0] <= receipt["first"]:
                _, pay, _ = pending[i].pop(0)
                cash[i] += pay
            out.write(f"{cash[i]} {sum(x[2] for x in pending[i])} {len(pending[i])}\n")
            out.writelines(f"{t} {pay} {locked}\n" for t, pay, locked in pending[i])
    args = [engine, str(receipt["close"] * runner.NS), str(2**31 - 1), "0",
            prefix.with_suffix(".meta"), ledger, prefix.with_suffix(".bin"), str(feed)]
    answer = json.loads(subprocess.check_output(args, text=True, env=dict(os.environ, CONFIRM_EXTRA_MS="0")))
    runner.update_accounts(answer, receipt["close"], cash, pending)
    pnl = [scenario[1] for scenario in answer["scenarios"]]
    unknown = [set() for _ in pnl]
    for i, ticker, side, qty in answer["positions"]:
        if ticker not in settled:
            unknown[i].add(ticker)
        else:
            pay = settled[ticker]
            pnl[i] += qty * (runner.SCALE - pay if side else pay)
    answer["settled_pnl"] = [None if missing else value for value, missing in zip(pnl, unknown)]
    answer["missing_settlement"] = [sorted(x) for x in unknown]
    return answer


def run(args):
    hours = defaultdict(list)
    for path in sorted(args.input.rglob("*_raw.jsonl.gz")):
        hours[path.name[:11]].append(path)
    args.output.mkdir(parents=True)
    work = args.output / "work"
    work.mkdir()
    settled = payouts(args.catalog)
    cash = {f: [c["capital_usd"] * runner.SCALE for c in runner.CONFIG] for f in FEEDS}
    pending = {f: [[] for _ in runner.CONFIG] for f in FEEDS}
    ordered = sorted(hours)
    (args.output / "input.json").write_text(json.dumps({h: list(map(str, hours[h])) for h in ordered}, indent=2))
    with ProcessPoolExecutor(args.workers) as prep, ThreadPoolExecutor(8) as engines, (args.output / "results.jsonl").open("w", buffering=1) as out:
        jobs = {}
        for i, hour in enumerate(ordered):
            for future_hour in ordered[i:i + args.workers]:
                if future_hour not in jobs:
                    jobs[future_hour] = prep.submit(prepare, hours[future_hour], work / future_hour, args.decoded)
            prefix = work / hour
            try:
                receipt = jobs.pop(hour).result()
            except (OSError, ValueError, KeyError) as exc:
                out.write(json.dumps(dict(hour=hour, error=str(exc))) + "\n")
                print(i + 1, hour, "ERROR", exc, flush=True)
                continue
            result = {}
            if receipt["triangles"]:
                tasks = {f: engines.submit(replay, args.engine, prefix, receipt, cash[f], pending[f], f, settled) for f in FEEDS}
                result = {f: task.result() for f, task in tasks.items()}
            out.write(json.dumps(dict(hour=hour, coverage=receipt, feeds=result), separators=(",", ":")) + "\n")
            for ext in (".exchange", ".bot", ".bin"):
                prefix.with_suffix(ext).unlink(missing_ok=True)
            print(f"{i + 1}/{len(ordered)} {hour} triangles={receipt['triangles']} feeds={len(result)}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "engine", "output", "decoded"):
        parser.add_argument(name, type=Path)
    parser.add_argument("catalog", type=Path, nargs="+")
    parser.add_argument("--workers", type=int, default=8)
    run(parser.parse_args())
