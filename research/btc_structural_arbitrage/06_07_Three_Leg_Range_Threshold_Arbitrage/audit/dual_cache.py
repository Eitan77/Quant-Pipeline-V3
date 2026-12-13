"""Compile recorded combined BTC L2 into deterministic dual-clock cache events."""
import argparse
import gzip
import heapq
import json
import struct
import tempfile
import zlib
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from time import perf_counter

from shared_decode import decoded_rows

RECORD = struct.Struct("<iiqq")
MS = 1_000_000
TIMED = struct.Struct("<qiiqq")


class Timeline:
    """Stable external sort with bounded in-memory runs."""
    def __init__(self, parent, name):
        self.directory = tempfile.TemporaryDirectory(prefix=name, dir=parent)
        self.paths = []
        self.buffer = []

    def append(self, event):
        self.buffer.append(event)
        if len(self.buffer) >= 150_000:
            self.flush()

    def extend(self, events):
        for event in events:
            self.append(event)

    def flush(self):
        if not self.buffer:
            return
        self.buffer.sort(key=lambda row: row[0])
        path = Path(self.directory.name) / str(len(self.paths))
        with path.open("wb") as file:
            file.writelines(TIMED.pack(time, *event) for time, event in self.buffer)
        self.paths.append(path)
        self.buffer.clear()

    @staticmethod
    def read(path):
        with path.open("rb") as file:
            while block := file.read(TIMED.size * 4096):
                for time, kind, index, a, b in TIMED.iter_unpack(block):
                    yield time, (kind, index, a, b)

    def sorted(self):
        self.flush()
        return heapq.merge(*(self.read(path) for path in self.paths), key=lambda row: row[0])


def cents(value):
    amount = Decimal(str(value)) * 100
    if int(amount) != amount:
        raise ValueError(f"Non-cent increment {value}")
    return int(amount)


def triples(events, close, known=None, errors=None, compatible=None):
    markets = {}
    try:
        with gzip.open(events, "rb") as stream:
            for line in stream:
                if b'"metadata"' not in line:
                    continue
                record = json.loads(line)
                if record.get("event") == "metadata":
                    for market in record["markets"]:
                        ticker = market["ticker"]
                        if known is None:
                            markets[ticker] = market
                        else:
                            markets.setdefault(ticker, market)
                            if "recv_ns" in record:
                                known[ticker] = min(known.get(ticker, record["recv_ns"]), record["recv_ns"])
    except (EOFError, OSError, zlib.error, ValueError) as exc:
        if errors is not None:
            errors[str(events)] = str(exc)
    valid = {
        ticker: m for ticker, m in markets.items()
        if m.get("custom_strike", {}).get("round_digits") == "2"
        and m.get("price_level_structure") == "linear_cent"
        and "Bitcoin Real-Time Index (BRTI)" in m.get("rules_primary", "")
        and m.get("close_time")
        and int(datetime.fromisoformat(m["close_time"]).timestamp()) == close
        and m.get("floor_strike") is not None
    }
    if compatible is not None:
        compatible.update(valid)
    thresholds = {cents(m["floor_strike"]): (ticker, m)
                  for ticker, m in valid.items()
                  if ticker.startswith("KXBTCD-") and m.get("strike_type") == "greater"}
    for ticker, m in sorted(valid.items()):
        if not ticker.startswith("KXBTC-") or m.get("strike_type") != "between":
            continue
        low = thresholds.get(cents(m["floor_strike"]) - 1)
        high = thresholds.get(cents(m["cap_strike"]))
        if low and high and m["rules_secondary"] == low[1]["rules_secondary"] == high[1]["rules_secondary"]:
            yield ticker, low[0], high[0]


def hedge_intervals(triangles, markets, known):
    """Map accepted range and threshold contracts into strict cent boundaries."""
    groups = {markets[tri[0]]["rules_secondary"] for tri in triangles}
    extras = {}
    for ticker, market in markets.items():
        if ticker not in known or market.get("rules_secondary") not in groups:
            continue
        lower = cents(market["floor_strike"])
        kind = market.get("strike_type")
        if ticker.startswith("KXBTCD-") and kind == "greater":
            extras[ticker] = lower, None
        elif ticker.startswith("KXBTC-") and kind == "between" and market.get("cap_strike") is not None:
            upper = cents(market["cap_strike"])
            if lower <= upper:
                extras[ticker] = lower - 1, upper
    return extras


def read_checkpoints(raw, errors=None):
    for path in sorted((raw.parent / "checkpoints").glob("*.json.gz")):
        # File timestamps and cursor need to match the active file.
        hour = datetime.strptime(raw.name[:11], "%Y%m%dT%H").replace(tzinfo=timezone.utc)
        if not hour.timestamp() * 10**9 <= int(path.name.split(".")[0]) < (hour.timestamp() + 3600) * 10**9:
            continue
        try:
            with gzip.open(path, "rb") as file:
                checkpoint = json.load(file)
        except (EOFError, OSError, zlib.error, ValueError) as exc:
            if errors is not None:
                errors[str(path)] = str(exc)
            continue
        cursor = checkpoint["raw_cursor"]
        if cursor["file"] == raw.name:
            yield cursor["line"], checkpoint


def captured_rows(sources, errors):
    starts = []
    for item in sources:
        try:
            with gzip.open(item, "rb") as stream:
                starts.append((json.loads(next(stream))["recv_ns"], item))
        except (OSError, EOFError, zlib.error, StopIteration, ValueError) as exc:
            errors[str(item)] = str(exc)
    starts.sort()
    for segment, (begin, item) in enumerate(starts):
        end = starts[segment + 1][0] if segment + 1 < len(starts) else None
        try:
            with gzip.open(item, "rb") as stream:
                for cursor, line in enumerate(stream, 1):
                    if not line.endswith(b"\n"):
                        errors[str(item)] = "Partial final JSON line"
                        break
                    row = json.loads(line)
                    if end is not None and row["recv_ns"] >= end:
                        break
                    yield item, cursor, row, begin if segment else 0
        except (OSError, EOFError, zlib.error, ValueError) as exc:
            errors[str(item)] = str(exc)


def cache(raw, prefix, feed_ms, early_ms, clock_model="recorded_bound", decoded_root=None, tape=None, all_hedges=False):
    sources = raw if isinstance(raw, list) else [raw]
    raw = sources[0]
    hour = datetime.strptime(raw.name[:11], "%Y%m%dT%H").replace(tzinfo=timezone.utc)
    close = int(hour.timestamp()) + 3600
    metadata_received = {}
    compatible = {} if all_hedges else None
    source_errors = {}
    triangles = sorted({triangle for item in sources for triangle in
                        triples(item.with_name(item.name.replace("_raw.", "_events.")), close, metadata_received, source_errors, compatible)
                        if all(ticker in metadata_received for ticker in triangle)})
    prefix.with_suffix(".meta").write_text("".join(" ".join(t) + "\n" for t in triangles))
    ids = dict.fromkeys(t for tri in triangles for t in tri)
    extra = {}
    if all_hedges:
        for ticker, interval in sorted(hedge_intervals(triangles, compatible, metadata_received).items()):
            if ticker not in ids:
                ids[ticker] = None
                extra[ticker] = interval
        with prefix.with_suffix(".meta.hedges").open("w") as file:
            for ticker, (lower, upper) in extra.items():
                file.write(f"{ticker} {lower} {upper if upper is not None else '-'}\n")
    ids = {ticker: index for index, ticker in enumerate(ids)}
    books = {}
    visibility = Timeline(prefix.parent, "bot-")
    execution = Timeline(prefix.parent, "exchange-")
    checkpoint_count = checkpoint_compared = checkpoint_bad = gaps = missing = reversals = line_count = 0
    dirty = set()
    warm_until = {}
    last_event = {}
    last_raw_event = {}
    checkpoints = {}
    if triangles:
        for item in sources:
            for cursor, cp in read_checkpoints(item, source_errors):
                checkpoints[item, cursor] = (int(cp["created_ns"]),
                                             {ticker: state for ticker, state in cp["books"].items() if ticker in ids})
    first = last = last_sequence = 0
    publication = clock_model == "publication"
    last_send = missing_publication = 0
    offsets = {}
    adjusted_receipts = 0
    conn = None

    def snapshot(bids, asks, inverted=False):
        book = {}
        for side, levels in enumerate((bids, asks)):
            for price, quantity in levels or ():
                p = cents(price)
                if side and inverted:
                    p = 100 - p
                if 0 < p < 100 and cents(quantity):
                    book[side * 100 + p] = cents(quantity)
        return book

    def add(timeline, time, index, book, old, exchange):
        for key in old.keys() | book.keys():
            before, after = old.get(key, 0), book.get(key, 0)
            if before != after:
                timeline.append((time, (8 if exchange else 1, index, key, after)))
        timeline.append((time, (9 if exchange else 6, index, 1, 0)))
        if not exchange:
            timeline.append((time, (2, index, time, 0)))

    if triangles:
        for item, cursor, record, handoff in decoded_rows(sources, source_errors, decoded_root, captured_rows):
            line_count += 1
            raw_recv = int(record["recv_ns"])
            message = record["message"]
            send = message.get("sending_ts_ms", 0)
            connection = record["connection_id"]
            # A receipt precedes transmission only when the wall clocks differ.
            # Use the minimum nonnegative offset implied by packets seen so far.
            if publication:
                if not send:
                    missing_publication += 1
                    # Ignore this update until a new snapshot or checkpoint can restore the book.
                last_send = max(last_send, send * MS)
                if not last_send:
                    continue
                offset = 0
            elif clock_model == "envelope":
                # Optimistic sensitivity: the fastest packet observed so far anchors
                # the clock difference with zero transit after server publication.
                offset = offsets.get(connection, send * MS - raw_recv if send else 0)
                if send:
                    offset = max(offset, send * MS - raw_recv)
            else:
                offset = max(offsets.get(connection, 0), send * MS - raw_recv)
            if send:
                offsets[connection] = offset
            adjusted_receipts += offset != 0
            recv = last_send if publication else max(raw_recv + offset, last - feed_ms * MS)
            bot = recv + feed_ms * MS
            first, last = first or bot, max(last, bot)
            sequence = message.get("seq")
            if message.get("sid") == 1 and sequence is not None:
                changed_connection = record["connection_id"] != conn
                if (conn is not None and changed_connection) or (not changed_connection and sequence != last_sequence + 1):
                    gaps += 1
                    for index in books:
                        visibility.append((bot, (10, index, 0, 0)))
                        execution.append((min(recv, send * MS or recv), (11, index, 0, 0)))
                    dirty.update(books)
                conn, last_sequence = record["connection_id"], sequence
            msg = message.get("msg", {})
            index = ids.get(msg.get("market_ticker")) if isinstance(msg, dict) else None
            kind = message["type"]
            if index is not None and not publication:
                eligible = metadata_received[msg["market_ticker"]] + offset + feed_ms * MS
                bot = max(bot, eligible, warm_until.get(index, 0))
            if index is not None and kind == "orderbook_snapshot":
                new = snapshot(msg.get("yes_dollars_fp"), msg.get("no_dollars_fp"))
                old = books.get(index, {})
                event = recv if publication else max(handoff, send * MS or recv)
                # Snapshot publication bounds when its book can safely initialize execution.
                add(visibility, bot, index, new, old, False)
                add(execution, event, index, new, old, True)
                books[index] = new
                last_event[index] = event
                last_raw_event.pop(index, None)
                dirty.discard(index)
            elif index is not None and kind == "orderbook_delta" and index in books and index not in dirty:
                event_ms = msg.get("ts_ms")
                key = (0 if msg["side"] == "yes" else 100) + cents(msg["price_dollars"])
                old = books[index].get(key, 0)
                new = old + cents(msg["delta_fp"])
                event = (event_ms or 0) * MS
                if new < 0 or not event or (publication and not send) or event > recv:
                    missing += 1
                    visibility.append((bot, (10, index, 0, 0)))
                    execution.append((min(recv, send * MS or recv), (11, index, 0, 0)))
                    dirty.add(index)
                else:
                    if event < last_raw_event.get(index, 0):
                        reversals += 1
                    last_raw_event[index] = max(event, last_raw_event.get(index, 0))
                    # Preserve the authoritative same-market sequence. Never transfer this
                    # local correction to timestamps of updates in another market.
                    event = max(event + (-early_ms if new < old else early_ms) * MS, last_event[index])
                    last_event[index] = event
                    books[index][key] = new
                    visibility.extend(((bot, (1, index, key, new)), (bot, (2, index, bot, 0))))
                    execution.append((event, (8, index, key, new)))

            checkpoint = checkpoints.get((item, cursor))
            if checkpoint is not None:
                checkpoint_count += 1
                when = recv if publication else max(recv, checkpoint[0] + offset)
                for ticker, state in checkpoint[1].items():
                    index = ids.get(ticker)
                    if index is None:
                        continue
                    new = snapshot(state["bid"], state["ask"], True)
                    old = books.get(index, {})
                    if index in books and index not in dirty:
                        checkpoint_compared += 1
                    if index in books and index not in dirty and {k:v for k,v in old.items() if v} != new:
                        checkpoint_bad += 1
                        # Quarantine suspect history after the mismatch and restore from this receipt.
                        dirty.add(index)
                    if index not in books or index in dirty:
                        available = (when if publication else max(when, metadata_received[ticker] + offset)) + feed_ms * MS
                        add(visibility, available, index, new, old, False)
                        add(execution, when, index, new, old, True)
                        books[index] = new
                        last_raw_event.pop(index, None)
                        dirty.discard(index)
                        last_event[index] = when
                        warm_until[index] = available

    prints = 0
    tape_markets = 0
    if publication and tape is not None:
        from maker_tape import trade_events
        for ticker, index in ids.items():
            paths = tape.get(ticker, ())
            if not paths:
                continue
            try:
                for time, side, price, quantity in trade_events(paths, ticker, (close-3600)*10**9, close*10**9):
                    execution.append((time, (12, index, 100*side+price, quantity)))
                    prints += 1
                tape_markets += 1
            except (OSError, ValueError, EOFError) as exc:
                source_errors[f"tape:{ticker}"] = str(exc)
    if publication:
        sort_started = perf_counter()
        for ext, timeline in ((".exchange", execution), (".bot", visibility)):
            path = prefix.with_suffix(ext)
            with path.open("wb", buffering=1024**2) as stream:
                for time, event in timeline.sorted():
                    stream.write(TIMED.pack(time, *event))
        event_sort_seconds = perf_counter() - sort_started
        combined = ()
    else:
        combined = heapq.merge(execution.sorted(), visibility.sorted(), key=lambda row: row[0])
    with prefix.with_suffix(".bin").open("wb") as out:
        def emit(*event):
            out.write(RECORD.pack(*event))

        current = None
        for time, event in combined:
            if time != current:
                if current is not None:
                    emit(3, 0, 0, 0)
                emit(4, 0, time, 0)
                current = time
            emit(*event)
        if current is not None:
            emit(3, 0, 0, 0)
        if last:
            emit(4, 0, last + 1, 0)
        emit(7, 0, 0, 0)
    execution.directory.cleanup()
    visibility.directory.cleanup()
    receipt = dict(lines=line_count, first=first, last=last, close=close, triangles=len(triangles),
                   checkpoint_count=checkpoint_count, checkpoint_books_compared=checkpoint_compared, checkpoint_mismatches=checkpoint_bad,
                   gaps=gaps, missing_or_invalid=missing, same_market_reversals=reversals,
                   extra_feed_ms=feed_ms, removal_lead_ms=early_ms,
                   source_files=list(map(str, sources)), source_errors=source_errors,
                   max_receive_clock_offset_ns=max(offsets.values(), default=0), adjusted_receipts=adjusted_receipts, clock_model=clock_model, messages_missing_publication=missing_publication)
    if publication:
        receipt["event_sort_backend"] = "cpu"
        receipt["event_sort_seconds"] = round(event_sort_seconds, 3)
    if all_hedges:
        receipt["extra_hedge_markets"] = len(extra)
    if tape is not None:
        receipt.update(tape_prints=prints, tape_markets=tape_markets, modeled_markets=len(ids))
    prefix.with_suffix(".json").write_text(json.dumps(receipt, indent=2))
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("prefix", type=Path)
    parser.add_argument("--extra-feed-ms", type=int, default=0)
    parser.add_argument("--removal-lead-ms", type=int, default=0)
    parser.add_argument("--clock-model", choices=("recorded_bound", "envelope"), default="recorded_bound")
    args = parser.parse_args()
    print(cache(args.raw, args.prefix, args.extra_feed_ms, args.removal_lead_ms, args.clock_model))


if __name__ == "__main__":
    main()
