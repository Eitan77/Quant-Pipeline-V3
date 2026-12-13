"""Compare every execution policy with its control on identical settlement hours."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path


def compare(hourly):
    scenarios = defaultdict(dict)
    with hourly.open(newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["feed_ms"], row["order_ms"], row["capital_usd"]
            scenarios[key, row["policy"]][row["hour_utc"]] = row
    for (key, policy), rows in sorted(scenarios.items()):
        if policy == "portfolio_serial" or policy.startswith(("maker_", "anticipatory_")):
            control_name = "guarded_serial"
        elif policy.startswith(("guarded_cap_", "persistent_")) or policy in ("guarded_6", "guarded_7"):
            control_name = "guarded"
        else:
            control_name = "baseline"
        control = scenarios[key, control_name]
        if rows.keys() != control.keys():
            raise ValueError(f"Different replay hours for {key} {policy}")
        hours = sorted(rows)
        common = [h for h in hours if rows[h]["settled_usd"] and control[h]["settled_usd"]]
        pnl = sum(float(rows[h]["settled_usd"]) for h in common)
        baseline = sum(float(control[h]["settled_usd"]) for h in common)
        floor = sum(float(rows[h]["floor_usd"]) for h in hours)
        control_floor = sum(float(control[h]["floor_usd"]) for h in hours)
        paired = [float(rows[h]["settled_usd"]) - float(control[h]["settled_usd"]) for h in common]
        yield dict(feed_ms=key[0], order_ms=key[1], capital_usd=key[2], policy=policy,
                   control=control_name, replay_hours=len(hours), common_finalized_hours=len(common),
                   pnl_usd=round(pnl, 4) if common else "", delta_usd=round(pnl-baseline, 4) if common else "",
                   improved_hours=sum(delta > 0 for delta in paired),
                   worse_hours=sum(delta < 0 for delta in paired),
                   unchanged_hours=sum(delta == 0 for delta in paired),
                   floor_usd=round(floor, 4), floor_delta_usd=round(floor-control_floor, 4))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hourly", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = list(compare(args.hourly))
    if rows:
        with args.output.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
