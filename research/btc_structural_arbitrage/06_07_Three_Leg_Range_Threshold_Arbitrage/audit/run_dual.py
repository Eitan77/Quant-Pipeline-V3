"""Replay the 99-scenario matrix across disjoint expiry hours with continuous cash."""
import argparse
import csv
import json
import subprocess
import zlib
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from dual_cache import cache
from legacy_cache import legacy_cache

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE.parent / "research/proportional_full_latency/fee_config.json").read_text())
SCALE = 10_000
NS = 1_000_000_000


def prepare(task):
    raw, folder, feed, lead, legacy, original_lines, clock_model, decoded_root = task
    key = raw[0].name[:11] + ("_" + raw[0].parent.name if legacy else "")
    target = folder / key
    try:
        return target, legacy_cache(raw[0], target, original_lines) if legacy else cache(raw, target, feed, lead, clock_model, decoded_root)
    except (OSError, ValueError, EOFError, StopIteration, zlib.error) as exc:
        return target, {"error": str(exc), "raw": str(raw)}


def replay(engine, prefix, receipt, cash, pending):
    close = receipt["close"]
    ledger = prefix.with_suffix(".ledger")
    with ledger.open("w") as out:
        for i, account in enumerate(CONFIG):
            while pending[i] and pending[i][0][0] <= receipt["first"]:
                _, pay, _ = pending[i].pop(0)
                cash[i] += pay
            out.write(f"{cash[i]} {sum(r[2] for r in pending[i])} {len(pending[i])}\n")
            out.writelines(f"{t} {pay} {locked}\n" for t, pay, locked in pending[i])
    command = [engine, str(close * NS), str(2**31-1), "0", prefix.with_suffix(".meta"),
               ledger, prefix.with_suffix(".bin")]
    result = json.loads(subprocess.check_output(command, text=True))
    update_accounts(result, close, cash, pending)
    return result


def update_accounts(result, close, cash, pending):
    for i, account in enumerate(CONFIG):
        if not account["capital_usd"]:
            continue
        _, flow, pnl, *_ = result["scenarios"][i]
        audit = result["audit"][i]
        cash[i] = audit[6] + flow
        pending[i] = pending[i][audit[8]:]
        if pnl - flow or flow < 0:
            pending[i].append(((close + 900) * NS, pnl - flow, max(0, -flow)))
        assert cash[i] >= 0 and audit[3] <= account["capital_usd"] * SCALE


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def summarize(folder, replays):
    hourly = []
    daily = defaultdict(int)
    groups = defaultdict(list)
    for hour, result in replays:
        for i, account in enumerate(CONFIG):
            row = result["scenarios"][i]
            stats = [a + b for a, b in zip(row[4], row[5])]
            pnl = row[2]
            diagnostics = result.get("clock_signals", [[None, None, None]] * len(CONFIG))[i]
            stale, unknown = diagnostics[:2]
            rescue_floor = diagnostics[2] / SCALE if len(diagnostics) > 2 and diagnostics[2] is not None else ""
            fields = dict(hour_utc=hour, capital_usd=account["capital_usd"], latency_ms=account["delay_ms"],
                          pnl_usd=pnl / SCALE, fees_usd=stats[10] / SCALE, full=stats[1], partial=stats[2],
                          empty=stats[3], unknown=stats[4], requested_baskets=stats[5],
                          initially_matched_baskets=stats[6], initially_excess_legs=stats[7],
                          rescue_buy_legs=stats[11], rescue_sell_legs=stats[12],
                          rescue_attempts=stats[13], unresolved_legs=stats[14],
                          stale_at_detection=stale, unknown_exchange_at_detection=unknown,
                          rescue_floor_change_usd=rescue_floor,
                          within_hour_floor_dd_usd=result["audit"][i][2] / SCALE)
            hourly.append(fields)
            daily[(i, hour[:8])] += pnl
            groups[i].append((pnl, fields))
    write_csv(folder / "hourly.csv", hourly)
    write_csv(folder / "daily.csv", [
        dict(day_utc=day, capital_usd=CONFIG[i]["capital_usd"], latency_ms=CONFIG[i]["delay_ms"],
             pnl_usd=pnl / SCALE) for (i, day), pnl in sorted(daily.items())
    ])
    rows = []
    for i, items in groups.items():
        pnls = [pnl for pnl, _ in items]
        days = [pnl for (j, _), pnl in daily.items() if j == i]
        total = peak = drawdown = 0
        for pnl in pnls:
            total += pnl
            peak = max(peak, total)
            drawdown = max(drawdown, peak - total)
        best_hour, best_day = max(pnls), max(days)
        demand = sum(row["requested_baskets"] for _, row in items)
        any_fills = sum(row["full"] + row["partial"] for _, row in items)
        arrivals = sum(row["full"] + row["partial"] + row["empty"] for _, row in items)
        rows.append(dict(capital_usd=CONFIG[i]["capital_usd"], latency_ms=CONFIG[i]["delay_ms"],
                         pnl_usd=total / SCALE, hourly_floor_dd_usd=drawdown / SCALE,
                         hours=len(pnls), profitable_hours=sum(x > 0 for x in pnls),
                         days=len(days), profitable_days=sum(x > 0 for x in days),
                         best_hour_usd=best_hour / SCALE, best_day_usd=best_day / SCALE,
                         best_hour_pct_of_positive_hours=100 * best_hour / sum(p for p in pnls if p > 0) if best_hour > 0 else "",
                         best_day_pct_of_positive_days=100 * best_day / sum(p for p in days if p > 0) if best_day > 0 else "",
                         any_fill_rate=any_fills / arrivals if arrivals else "",
                         full_fill_rate=sum(row["full"] for _, row in items) / arrivals if arrivals else "",
                         stale_at_detection=sum(row["stale_at_detection"] for _, row in items) if items[0][1]["stale_at_detection"] is not None else "",
                         rescue_floor_change_usd=sum(row["rescue_floor_change_usd"] for _, row in items) if items[0][1]["rescue_floor_change_usd"] != "" else "",
                         without_best_hour_usd=(total - best_hour) / SCALE,
                         without_best_day_usd=(total - best_day) / SCALE,
                         matched_basket_ratio=sum(row["initially_matched_baskets"] for _, row in items) / demand if demand else "",
                         unresolved_legs=sum(row["unresolved_legs"] for _, row in items),
                         fees_usd=sum(row["fees_usd"] for _, row in items)))
    write_csv(folder / "summary.csv", rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("engine", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--extra-feed-ms", type=int, default=0)
    parser.add_argument("--removal-lead-ms", type=int, default=0)
    parser.add_argument("--legacy", action="store_true")
    parser.add_argument("--original-manifest", action="store_true")
    parser.add_argument("--clock-model", choices=("recorded_bound", "envelope"), default="recorded_bound")
    parser.add_argument("--resume", action="store_true", help="Continue a stopped run with the same inputs and clocks")
    parser.add_argument("--decoded-root", type=Path, help="Share the hourly raw decode across clock variants")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=args.resume)
    available = defaultdict(list)
    for path in sorted(args.root.rglob("*_raw.jsonl.gz")):
        available[path.name[:11]].append(path)
    expected = {}
    if args.original_manifest:
        manifest = HERE.parent / "research/proportional_full_latency/old.jsonl"
        for row in map(json.loads, manifest.read_text().splitlines()):
            if row["status"] == "done":
                expected[row["session"], row["utc_hour"]] = row
        available = {
            hour: [path for path in files if (path.parent.name, hour.replace("T", "")) in expected]
            for hour, files in available.items()
        }
        available = {
            hour + "_" + path.parent.name: [path] for hour, files in available.items()
            for path in sorted(files, key=lambda p: expected[p.parent.name, hour.replace("T", "")]["first"])
        }
        missing = set(expected) - {(paths[0].parent.name, label[:11].replace("T", "")) for label, paths in available.items()}
        if missing:
            print("Original manifest inputs missing:", sorted(missing), flush=True)
    cash = [account["capital_usd"] * SCALE for account in CONFIG]
    pending = [[] for _ in CONFIG]
    replays = []
    existing = set()
    coverage_path = args.output / "coverage.jsonl"
    results_path = args.output / "results.jsonl"
    if args.resume and coverage_path.exists() and results_path.exists():
        receipts = {r["hour"]: r for r in map(json.loads, coverage_path.read_text().splitlines())}
        for row in map(json.loads, results_path.read_text().splitlines()):
            hour, result = row["hour"], row["result"]
            receipt = receipts[hour]
            assert receipt.get("extra_feed_ms", 0) == args.extra_feed_ms
            assert receipt.get("removal_lead_ms", 0) == args.removal_lead_ms
            assert receipt.get("clock_model", "recorded_bound") == args.clock_model
            for queue in pending:
                while queue and queue[0][0] <= receipt["first"]:
                    queue.pop(0)
            update_accounts(result, receipt["close"], cash, pending)
            replays.append((hour, result))
            existing.add(hour)
        existing.update(hour for hour, receipt in receipts.items()
                        if receipt.get("triangles") == 0 or "error" in receipt)
    with coverage_path.open("a", buffering=1) as coverage, results_path.open("a", buffering=1) as results:
        with ProcessPoolExecutor(args.workers) as pool:
            by_hour = sorted(available, key=lambda h: (h[:11], expected[available[h][0].parent.name, h[:11].replace("T", "")]["first"] if expected else 0))
            by_hour = [hour for hour in by_hour if hour not in existing]
            for start in range(0, len(by_hour), args.workers):
                batch = by_hour[start:start + args.workers]
                tasks = [(available[h], args.output, args.extra_feed_ms, args.removal_lead_ms, args.legacy,
                          expected[available[h][0].parent.name, h[:11].replace("T", "")]["lines"] if expected else None,
                          args.clock_model, args.decoded_root)
                         for h in batch if not args.legacy or len(available[h]) == 1]
                prepared = iter(pool.map(prepare, tasks))
                for hour in batch:
                    if args.legacy and len(available[hour]) != 1:
                        receipt = {"hour": hour, "error": "Unreconciled overlapping sources",
                                   "files": list(map(str, available[hour]))}
                        coverage.write(json.dumps(receipt) + "\n")
                        continue
                    prefix, receipt = next(prepared)
                    if expected and "error" not in receipt:
                        match = expected[available[hour][0].parent.name, hour[:11].replace("T", "")]
                        receipt["original_manifest_exact"] = all(receipt[k] == match[k] for k in ("lines", "first", "last"))
                    coverage.write(json.dumps({"hour": hour, **receipt}) + "\n")
                    if "error" not in receipt and receipt["triangles"]:
                        result = replay(args.engine, prefix, receipt, cash, pending)
                        results.write(json.dumps({"hour": hour, "result": result}) + "\n")
                        replays.append((hour, result))
                    print(hour, receipt, flush=True)
                    prefix.with_suffix(".bin").unlink(missing_ok=True)
                    summarize(args.output, replays)


if __name__ == "__main__":
    main()
