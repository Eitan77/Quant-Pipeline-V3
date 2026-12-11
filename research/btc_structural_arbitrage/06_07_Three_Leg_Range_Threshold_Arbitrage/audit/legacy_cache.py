"""Rebuild the legacy sending-clock cache from combined gzip files."""
import gzip
import json
import zlib
from itertools import islice
from collections import defaultdict
from datetime import datetime, timezone

from clock_inventory import CLOCK, CONNECTION, EVENT, RECV, SENT, SEQ, TICKER, number
from dual_cache import RECORD, cents, read_checkpoints, triples


def raw_lines(stream, warnings):
    try:
        yield from stream
    except (OSError, EOFError, zlib.error) as exc:
        warnings.append(str(exc))


def legacy_cache(raw, prefix, original_lines=None):
    hour = datetime.strptime(raw.name[:11], "%Y%m%dT%H").replace(tzinfo=timezone.utc)
    close = int(hour.timestamp()) + 3600
    triangles = list(triples(raw.with_name(raw.name.replace("_raw.", "_events.")), close))
    prefix.with_suffix(".meta").write_text("".join(" ".join(t) + "\n" for t in triangles))
    ids = {ticker.encode(): i for i, ticker in enumerate(dict.fromkeys(t for tri in triangles for t in tri))}
    seed = next((cp for i, cp in islice(read_checkpoints(raw), 5) if i <= 10), None)
    books = {}
    clock = -1
    sequence = 0
    conn = None
    skip = 0
    changed = False
    warnings = []
    first = last = send_max = gaps = negatives = invalid = lines = 0

    with prefix.with_suffix(".bin").open("wb") as out, gzip.open(raw, "rb") as stream:
        def emit(kind, index=0, a=0, b=0):
            out.write(RECORD.pack(kind,index,a,b))

        def load(index, yes, no, invert):
            prior = books.get(index, {})
            new = {}
            for side, levels in enumerate((yes, no)):
                for price, qty in levels or ():
                    p = cents(price)
                    if invert and side:
                        p = 100 - p
                    if 0 < p < 100:
                        new[side * 100 + p] = cents(qty)
            for key in sorted(prior.keys() | new.keys()):
                emit(1, index, key, new.get(key, 0))
            books[index] = defaultdict(int, new)
            emit(6, index, 1)

        if seed:
            conn = seed["connection_id"].encode()
            sequence = int(seed["sequences"].get("1", 0))
            skip = seed["raw_cursor"]["line"]
            for ticker, state in seed["books"].items():
                index = ids.get(ticker.encode())
                if index is not None:
                    load(index, state["bid"], state["ask"], True)

        source = raw_lines(stream, warnings)
        if original_lines is not None:
            source = islice(source, original_lines)
        for lines, line in enumerate(source, 1):
            if lines <= skip or not line.endswith(b"\n"):
                continue
            sent = number(SENT, line) or number(EVENT, line)
            send_max = max(send_max, sent)
            t = send_max * 1_000_000 or number(RECV, line)
            first, last = first or t, t
            delta = b'\\"type\\":\\"orderbook_delta\\"' in line
            snap = b'\\"type\\":\\"orderbook_snapshot\\"' in line
            seq = SEQ.search(line)
            control = not (delta or snap) and seq and seq[1] == b"1"
            if not (delta or snap or control):
                continue
            match = CONNECTION.search(line)
            new_conn = match[1] if match else b""
            qseq = int(seq[2]) if seq else 0
            if new_conn != conn or (qseq and sequence and qseq != sequence + 1):
                if changed:
                    emit(3)
                    changed = False
                clock = -1
                gaps += conn is not None
                books.clear()
                emit(5)
            conn, sequence = new_conn, qseq
            msg_clock = number(CLOCK, line)
            if control or not msg_clock or msg_clock != clock:
                if changed:
                    emit(3)
                    changed = False
                emit(4, a=t)
                clock = msg_clock if not control else -1
            ticker = TICKER.search(line)
            if control or not ticker or ticker[1] not in ids:
                continue
            index = ids[ticker[1]]
            msg = json.loads(json.loads(line)["raw"])["msg"]
            if snap:
                load(index, msg.get("yes_dollars_fp"), msg.get("no_dollars_fp"), False)
            else:
                if index not in books:
                    invalid += 1
                    continue
                p = cents(msg["price_dollars"])
                if not 0 < p < 100:
                    invalid += 1
                    continue
                key = 100 * (msg["side"] != "yes") + p
                qty = books[index][key] + cents(msg["delta_fp"])
                if qty < 0:
                    books.pop(index)
                    negatives += 1
                    emit(6, index, 0)
                    continue
                books[index][key] = qty
                emit(1, index,key,qty)
            emit(2,index,t)
            changed = True
        if changed:
            emit(3)
        emit(4,a=last)
        emit(7)
    return dict(lines=lines, first=first, last=last, close=close, triangles=len(triangles),
                gaps=gaps, invalid=invalid, negatives=negatives, source_errors=warnings)
