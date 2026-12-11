"""Audit the receive, publication and exchange event clocks of combined raw files."""
import argparse
import csv
import gzip
import json
import zlib
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

RECV = re.compile(rb'"recv_ns":(\d+)')
TICKER = re.compile(rb'\\"market_ticker\\":\\"(KXBTC(?:D)?-[^\\"]+)')
CLOCK = re.compile(rb'\\"clock\\":(\d+)')
SENT = re.compile(rb'\\"sending_ts_ms\\":(\d+)')
EVENT = re.compile(rb'\\"ts_ms\\":(\d+)')
SEQ = re.compile(rb'\\"sid\\":(\d+),\\"seq\\":(\d+)')
CONNECTION = re.compile(rb'"connection_id":"([^"]+)"')
LATENCIES = (1, 3, 5, 8, 10, 12, 15, 20, 25)


def number(pattern, line):
    match = pattern.search(line)
    return int(match[1]) if match else 0


def inspect(path):
    counts = Counter()
    last_seq = {}
    last_event = {}
    last_clock = last_ticker = last_connection = None
    last_sent = first_recv = last_recv = max_event = 0
    try:
        with gzip.open(path, "rb") as stream:
            for line in stream:
                counts["messages"] += 1
                seq = SEQ.search(line)
                connection = CONNECTION.search(line)
                if seq and connection:
                    key = (connection[1], seq[1])
                    index = int(seq[2])
                    if key in last_seq and last_seq[key] + 1 != index:
                        counts["sequence_breaks"] += 1
                    last_seq[key] = index
                ticker = TICKER.search(line)
                if not ticker or b'\\"type\\":\\"orderbook_delta\\"' not in line:
                    continue
                counts["btc_deltas"] += 1
                market = ticker[1]
                conn = connection[1] if connection else None
                clock = number(CLOCK, line)
                event = number(EVENT, line)
                sent = number(SENT, line)
                recv = number(RECV, line)
                first_recv = first_recv or recv
                counts["recv_reversals"] += bool(recv and recv < last_recv)
                last_recv = recv
                if clock and clock == last_clock and conn == last_connection:
                    counts["adjacent_equal_clock"] += 1
                    counts["cross_market_equal_clock"] += market != last_ticker
                last_clock, last_ticker, last_connection = clock, market, conn
                counts["missing_event"] += not event
                counts["missing_send"] += not sent
                if sent:
                    counts["send_reversals"] += sent < last_sent
                    last_sent = max(last_sent, sent)
                if not event:
                    continue
                counts["cross_stream_event_reversals"] += event < max_event
                max_event = max(max_event, event)
                counts["same_market_event_reversals"] += event < last_event.get(market, 0)
                last_event[market] = max(event, last_event.get(market, 0))
                if sent:
                    counts["event_after_send"] += event > sent
                    for delay in LATENCIES:
                        counts[f"publication_lag_gt_{delay}ms"] += sent - event > delay
                if recv:
                    counts["recv_before_event"] += recv < event * 1_000_000
                    counts["recv_event_delta_ns_sum"] += recv - event * 1_000_000
    except (OSError, EOFError, zlib.error) as exc:
        counts["error"] = str(exc)
    return {"file": str(path), "first_btc_recv_ns": first_recv,
            "last_btc_recv_ns": last_recv, "btc_markets_with_event_time": len(last_event),
            **counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Canonical combined hourly recorder export")
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    paths = sorted(args.root.rglob("*_raw.jsonl.gz"))
    if not paths:
        parser.error("No combined raw files found")
    progress = args.output.with_suffix(".jsonl")
    rows = [json.loads(line) for line in progress.read_text().splitlines()] if progress.exists() else []
    done = {row["file"] for row in rows}
    with progress.open("a", buffering=1) as receipts, ProcessPoolExecutor(args.workers) as executor:
        for row in executor.map(inspect, (path for path in paths if str(path) not in done)):
            rows.append(row)
            receipts.write(json.dumps(row) + "\n")
            print(row["file"], row.get("messages", 0), row.get("error", ""), flush=True)
    columns = list(dict.fromkeys(key for row in rows for key in row))
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, columns)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
