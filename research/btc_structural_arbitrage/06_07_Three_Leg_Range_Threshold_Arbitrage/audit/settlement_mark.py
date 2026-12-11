"""Revalue the replay's fixed fills at finalized local contract payouts."""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from export_run import load_jsonl
from run_dual import CONFIG, SCALE


def payouts(paths):
    settled = {}
    for path in paths:
        with gzip.open(path, "rt", encoding="utf-8") as file:
            for line in file:
                market = json.loads(line)
                if market.get("status") != "finalized" or market.get("settlement_value_dollars") is None:
                    continue
                symbol = market["ticker"]
                payout = Decimal(market["settlement_value_dollars"]) * SCALE
                if payout != int(payout) or not 0 <= payout <= SCALE:
                    raise ValueError(f"{symbol} has an unsupported payout: {payout}")
                if symbol in settled and settled[symbol] != payout:
                    raise ValueError(f"Inconsistent finalized settlement for {symbol}")
                settled[symbol] = int(payout)
    return settled


def value(rows, settled):
    hours = defaultdict(lambda: [0, 0, 0, set()])
    for row in rows:
        hour = row["hour"][:11]
        result = row["result"]
        for index, scenario in enumerate(result["scenarios"]):
            record = hours[index, hour]
            record[0] += scenario[1]
            record[1] += scenario[2]
            record[2] += scenario[3]
        for index, ticker, side, qty in result["positions"]:
            record = hours[index, hour]
            if ticker not in settled:
                record[3].add(ticker)
            else:
                pay = settled[ticker]
                record[0] += qty * (pay if side == 0 else SCALE - pay)
    for key, (settled_pnl, floor, ceiling, missing) in hours.items():
        if not missing and not floor <= settled_pnl <= ceiling:
            raise ValueError(f"Settlement outside modeled bounds for {key}")
    return hours


def performance(values, account):
    cumulative = peak = drawdown = 0
    days = defaultdict(int)
    for hour, pnl in values:
        cumulative += pnl
        peak = max(peak, cumulative)
        drawdown = max(drawdown, peak - cumulative)
        days[hour[:8]] += pnl
    top_hour = max(pnl for _, pnl in values)
    top_day = max(days.values())
    return {
        f"{account}_settled_usd": cumulative / SCALE,
        f"{account}_hourly_drawdown_usd": drawdown / SCALE,
        f"{account}_profitable_hours": sum(pnl > 0 for _, pnl in values),
        f"{account}_profitable_days": sum(pnl > 0 for pnl in days.values()),
        f"{account}_best_hour_usd": top_hour / SCALE,
        f"{account}_best_day_usd": top_day / SCALE,
        f"{account}_without_best_hour_usd": (cumulative - top_hour) / SCALE,
        f"{account}_without_best_day_usd": (cumulative - top_day) / SCALE,
    }


def compare(legacy, dual, catalogs, destination, scope=None):
    settled = payouts(catalogs)
    runs = [value(load_jsonl(folder / "results.jsonl"), settled) for folder in (legacy, dual)]
    common = sorted(runs[0].keys() & runs[1].keys())
    if scope:
        included = set(json.loads(scope.read_text())["comparison_hours_utc"])
        common = [(index, hour) for index, hour in common if hour in included]
    destination.mkdir(parents=True, exist_ok=True)
    hourly = []
    summary = defaultdict(list)
    for index, hour in common:
        a, b = (run[index, hour] for run in runs)
        have_both = not a[3] and not b[3]
        account = CONFIG[index]
        fields = dict(hour_utc=hour, capital_usd=account["capital_usd"], latency_ms=account["delay_ms"],
                      legacy_floor_usd=a[1] / SCALE, dual_floor_usd=b[1] / SCALE,
                      legacy_settled_usd=a[0] / SCALE if not a[3] else "",
                      dual_settled_usd=b[0] / SCALE if not b[3] else "",
                      missing_legacy=" ".join(sorted(a[3])), missing_dual=" ".join(sorted(b[3])))
        hourly.append(fields)
        if have_both:
            summary[index].append((hour, a[0], b[0]))
    rows = []
    for i, values in sorted(summary.items()):
        legacy_metrics = performance([(hour, a) for hour, a, _ in values], "legacy")
        dual_metrics = performance([(hour, b) for hour, _, b in values], "dual")
        rows.append(dict(capital_usd=CONFIG[i]["capital_usd"], latency_ms=CONFIG[i]["delay_ms"],
                         common_settled_hours=len(values),
                         dual_minus_legacy_usd=dual_metrics["dual_settled_usd"]-legacy_metrics["legacy_settled_usd"],
                         **legacy_metrics, **dual_metrics))
    for name, table in (("settlement_hourly", hourly), ("settlement_summary", rows)):
        if table:
            with (destination / (name + ".csv")).open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, list(table[0]))
                writer.writeheader()
                writer.writerows(table)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("legacy", type=Path)
    parser.add_argument("dual", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("catalog", type=Path, nargs="+")
    parser.add_argument("--scope", type=Path)
    args = parser.parse_args()
    compare(args.legacy, args.dual, args.catalog, args.output, args.scope)
