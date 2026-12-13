"""Inventory exact ticker coverage and normalize trades for passive-order replay."""
import argparse
import gzip
import json
from datetime import datetime, timezone
from pathlib import Path

from dual_cache import cents

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def trade_events(paths, ticker, start_ns, end_ns):
    seen = set()
    for path in paths:
        with gzip.open(path, "rt") as file:
            for line in file:
                row = json.loads(line)
                if row.get("ticker") != ticker:
                    raise ValueError(f"Ticker mismatch in {path}")
                taker = row.get("taker_outcome_side") or row.get("taker_side")
                if taker not in ("yes", "no") or row.get("is_block_trade"):
                    continue
                elapsed = datetime.fromisoformat(row["created_time"]) - EPOCH
                time_ns = (elapsed.days * 86400 + elapsed.seconds) * 10**9 + elapsed.microseconds * 1000
                trade_id = row["trade_id"]
                if time_ns < start_ns or time_ns >= end_ns or trade_id in seen:
                    continue
                seen.add(trade_id)
                resting = "no" if taker == "yes" else "yes"
                yield time_ns, int(resting == "no"), cents(row[f"{resting}_price_dollars"]), cents(row["count_fp"])


def trade_through_fill(event, side, bid, remaining, arrival_ns, cancel_ns, expiry_ns):
    """Conservative whole-contract proxy for a resting buy, priced at its limit."""
    time_ns, resting_side, print_price, hundredths = event
    if (resting_side != side or print_price >= bid
            or not arrival_ns < time_ns < min(cancel_ns, expiry_ns)):
        return 0
    return min(remaining, hundredths // 100)


def index_tape(tape, tickers=None):
    paths = {}
    for path in tape.rglob("KXBTC*.jsonl.gz"):
        ticker = path.name.removesuffix(".jsonl.gz")
        if tickers is None or ticker in tickers:
            paths.setdefault(ticker, []).append(path)
    return paths


def inventory(tape, metas):
    hours = {p.stem: set(p.read_text().split()) for p in metas}
    index = index_tape(tape, set().union(*hours.values()))
    for hour, tickers in sorted(hours.items()):
        if not tickers:
            continue
        start = int(datetime.strptime(hour, "%Y%m%dT%H").replace(tzinfo=timezone.utc).timestamp()) * 10**9
        counts, errors = {}, {}
        for ticker in sorted(tickers):
            if not index.get(ticker):
                continue
            try:
                counts[ticker] = sum(1 for _ in trade_events(index[ticker], ticker, start, start + 3600 * 10**9))
            except (ValueError, OSError, EOFError) as exc:
                errors[ticker] = str(exc)
        yield dict(hour=hour, markets=len(tickers), file_present=sum(bool(index.get(t)) for t in tickers),
                   with_prints=sum(n > 0 for n in counts.values()), prints=sum(counts.values()), errors=errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape", type=Path)
    parser.add_argument("work", type=Path, nargs="+")
    args = parser.parse_args()
    metas = {path.stem: path for work in args.work for path in work.glob("*.meta")}
    for receipt in inventory(args.tape, metas.values()):
        print(json.dumps(receipt), flush=True)
