"""Summarize the publication grid from persisted hourly records."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from run_publication import FEEDS, runner


def export(run, out):
    by_case = defaultdict(list)
    coverage = {}
    with (run / "results.jsonl").open() as stream:
        for line in stream:
            if not line.endswith("\n"):
                continue
            record = json.loads(line)
            hour = record["hour"]
            if hour in coverage:
                raise ValueError(f"Duplicate result for {hour}")
            coverage[hour] = {"feeds": len(record.get("feeds", {})), **record.get("coverage", {})}
            if record.get("error"):
                coverage[hour]["error"] = record["error"]
            if record.get("feeds") and (set(map(int, record["feeds"])) != set(FEEDS) or
                    any(len(item["scenarios"]) != len(runner.CONFIG) for item in record["feeds"].values())):
                raise ValueError(f"Incomplete scenario grid for {hour}")
            for feed, result in record.get("feeds", {}).items():
                for i, scenario in enumerate(result["scenarios"]):
                    stats = [a + b for a, b in zip(scenario[4], scenario[5])]
                    by_case[int(feed), i].append((record["hour"], scenario[2], result["settled_pnl"][i], stats))
    rows, hourly, daily = [], [], []
    for (feed, i), records in sorted(by_case.items()):
        account = runner.CONFIG[i]
        key = dict(feed_ms=feed, order_ms=account["delay_ms"], capital_usd=account["capital_usd"])
        floor = sum(r[1] for r in records)
        marked = [(h, mark) for h, _, mark, _ in records if mark is not None]
        days = defaultdict(int)
        cumulative = peak = drawdown = 0
        for h, mark in marked:
            days[h[:8]] += mark
            cumulative += mark
            peak = max(peak, cumulative)
            drawdown = max(drawdown, peak - cumulative)
        totals = [sum(r[3][j] for r in records) for j in range(15)]
        rows.append(dict(**key, replay_hours=len(records), settled_hours=len(marked),
                         net_settled_usd=cumulative / runner.SCALE if marked else "",
                         floor_on_settled_hours_usd=sum(r[1] for r in records if r[2] is not None) / runner.SCALE,
                         settlement_floor_usd=floor / runner.SCALE,
                         full_basket_fill_pct=100 * totals[1] / (totals[0] + totals[4]) if totals[0] + totals[4] else "",
                         unmatched_initial_legs=totals[7], unresolved_after_rescue=totals[14],
                         fees_usd=totals[10] / runner.SCALE,
                         settled_drawdown_usd=drawdown / runner.SCALE if marked else "",
                         settled_without_best_hour_usd=(cumulative-max(p for _, p in marked))/runner.SCALE if marked else "",
                         settled_without_best_day_usd=(cumulative-max(days.values()))/runner.SCALE if days else ""))
        daily_floors = defaultdict(int)
        for hour, minimum, _, _ in records:
            daily_floors[hour[:8]] += minimum
        for day, minimum in sorted(daily_floors.items()):
            daily.append(dict(day_utc=day, **key, floor_usd=minimum / runner.SCALE,
                              settled_usd=days[day] / runner.SCALE if day in days else "",
                              settled_hours=sum(hour.startswith(day) for hour, _ in marked)))
        for hour, minimum, mark, stats in records:
            hourly.append(dict(hour_utc=hour, **key, floor_usd=minimum / runner.SCALE,
                               settled_usd="" if mark is None else mark / runner.SCALE,
                               attempts=stats[0] + stats[4], full_baskets=stats[1], unresolved=stats[14]))
    out.mkdir(parents=True, exist_ok=True)
    runner.write_csv(out / "summary.csv", rows)
    runner.write_csv(out / "hourly.csv", hourly)
    runner.write_csv(out / "daily.csv", daily)
    expected = json.loads((run / "input.json").read_text())
    (out / "coverage.json").write_text(json.dumps({
        "indexed_hours": len(expected),
        "processed_hours": len(coverage),
        "replayed_hours": sum(bool(x["feeds"]) for x in coverage.values()),
        "unprocessed": sorted(expected.keys() - coverage.keys()),
        "hours": coverage,
    }, indent=2) + "\n")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(f"{len(export(args.run, args.output))} scenario summaries")
