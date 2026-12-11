"""Match traced stale bid depletion to public trades and original L2 receipts."""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from clock_inventory import EVENT, RECV, SENT, TICKER, number
from dual_cache import MS, cents


def join(trace, raw_files, tape):
    with trace.open(newline="") as stream:
        all_legs = list(csv.DictReader(stream))
    legs = [r for r in all_legs if r["exchange_edge_failed"] == "1" and int(r["depletion_ns"])
            and int(r["visible_bid_cent"]) > int(r["exchange_bid_cent"])]
    detection_tickers = defaultdict(set)
    trigger_sends = defaultdict(list)
    trigger_events = defaultdict(list)
    for row in all_legs:
        detection_tickers[int(row["detection_ns"])].add(row["ticker"].encode())
    candidates = defaultdict(list)
    for i, row in enumerate(legs):
        key = row["ticker"], int(row["depletion_ns"]) // MS
        candidates[key].append(i)
    markets = {ticker for ticker, _ in candidates}
    encoded = {ticker.encode(): ticker for ticker in markets}
    for path in raw_files:
        with gzip.open(path, "rb") as stream:
            for line in stream:
                if b'\\"type\\":\\"orderbook_delta\\"' not in line:
                    continue
                match = TICKER.search(line)
                recv_ns = number(RECV, line)
                if match and recv_ns in detection_tickers and match[1] in detection_tickers[recv_ns]:
                    sent_ms = number(SENT, line)
                    if sent_ms:
                        trigger_sends[recv_ns].append(sent_ms)
                    event_ms = number(EVENT, line)
                    if event_ms:
                        trigger_events[recv_ns].append(event_ms)
                ticker = encoded.get(match[1]) if match else None
                if not ticker:
                    continue
                event = number(EVENT, line)
                targets = candidates.get((ticker, event))
                if not targets:
                    continue
                outer = json.loads(line)
                inner = json.loads(outer["raw"])
                msg = inner["msg"]
                for i in targets:
                    row = legs[i]
                    if (msg["side"] == row["bid_side"]
                            and cents(msg["price_dollars"]) == int(row["visible_bid_cent"])
                            and -cents(msg["delta_fp"]) == int(row["depleted_hundredths"])):
                        row.setdefault("raw_receipts", set()).add((outer["recv_ns"], inner.get("sending_ts_ms")))

    trades = defaultdict(dict)
    for path in tape.rglob("*.jsonl.gz"):
        ticker = path.name.removesuffix(".jsonl.gz")
        if ticker not in markets:
            continue
        with gzip.open(path, "rb") as stream:
            for line in stream:
                trade = json.loads(line)
                taker = trade.get("taker_outcome_side") or trade.get("taker_side")
                if trade.get("is_block_trade") or taker not in ("yes", "no"):
                    continue
                event = int(datetime.fromisoformat(trade["created_time"]).timestamp() * 1000)
                if (ticker, event) not in candidates:
                    continue
                resting = "no" if taker == "yes" else "yes"
                price = cents(trade[f"{resting}_price_dollars"])
                qty = cents(trade["count_fp"])
                trades[ticker, event, resting, price][trade["trade_id"]] = qty

    for row in legs:
        receipt = sorted(row.pop("raw_receipts", ()))
        event = int(row["depletion_ns"]) // MS
        key = row["ticker"], event, row["bid_side"], int(row["visible_bid_cent"])
        prints = trades[key]
        total = sum(prints.values())
        output = dict(row, candidate_trade_count=len(prints), candidate_trade_hundredths=total,
                      exact_sum_match=total == int(row["depleted_hundredths"]),
                      unique_raw_receipt=len(receipt) == 1, withdrawal_received_late=False,
                      withdrawal_published_late=False)
        if len(receipt) == 1:
            recv, sent = receipt[0]
            trigger = trigger_sends[int(row["detection_ns"])]
            trigger_event = trigger_events[int(row["detection_ns"])]
            output.update(withdrawal_received_late=recv > int(row["detection_ns"]),
                          trigger_exchange_min_ms=min(trigger_event) if trigger_event else None,
                          trigger_exchange_max_ms=max(trigger_event) if trigger_event else None,
                          trigger_sending_min_ms=min(trigger) if trigger else None,
                          trigger_sending_max_ms=max(trigger) if trigger else None,
                          withdrawal_sent_before_trigger=bool(sent and trigger and sent < min(trigger)),
                          withdrawal_published_late=bool(sent and sent * MS > int(row["detection_ns"])),
                          delta_recv_ns=recv, delta_sending_ms=sent)
        yield output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("tape", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("raw", type=Path, nargs="+")
    args = parser.parse_args()
    rows = list(join(args.trace, args.raw, args.tape))
    if rows:
        fields = list(dict.fromkeys(key for row in rows for key in row))
        with args.output.open("w", newline="", encoding="utf-8") as stream:
            report = csv.DictWriter(stream, fields)
            report.writeheader()
            report.writerows(rows)
    print(f"{len(rows)} stale decision legs, {sum(r['exact_sum_match'] and r['withdrawal_received_late'] for r in rows)} exact-size trade candidates with late receipt")
