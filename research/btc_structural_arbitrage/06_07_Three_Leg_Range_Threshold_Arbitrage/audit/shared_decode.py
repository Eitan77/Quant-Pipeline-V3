"""Share immutable, decoded hourly events across independent replay processes."""
import hashlib
import json
import marshal
import os
import time
import zlib
from pathlib import Path

CHUNK_ROWS = 16_384
FORMAT = 2
DELTA_FIELDS = ("market_ticker", "price_dollars", "delta_fp", "side", "ts_ms")
SNAPSHOT_FIELDS = ("market_ticker", "yes_dollars_fp", "no_dollars_fp")


def prepare(row):
    message = json.loads(row["raw"])
    kind = message["type"]
    payload = message.get("msg", {})
    fields = DELTA_FIELDS if kind == "orderbook_delta" else SNAPSHOT_FIELDS if kind == "orderbook_snapshot" else ()
    msg = {field: payload[field] for field in fields if field in payload}
    return {"recv_ns": row["recv_ns"], "connection_id": row["connection_id"],
            "message": {"type": kind, "sid": message.get("sid"), "seq": message.get("seq"),
                        "sending_ts_ms": message.get("sending_ts_ms", 0), "msg": msg}}


def cache_path(sources, root):
    keys = [(str(source.resolve()), source.stat().st_size, source.stat().st_mtime_ns)
            for source in sources]
    identity = hashlib.sha256(json.dumps([FORMAT, keys]).encode()).hexdigest()[:24]
    return root / f"{sources[0].name[:11]}-{identity}.marshal"


def decoded_rows(sources, errors, root, raw_rows, populate_only=False):
    if root is None:
        for path, cursor, row, handoff in raw_rows(sources, errors):
            yield path, cursor, prepare(row), handoff
        return

    root.mkdir(parents=True, exist_ok=True)
    stored = cache_path(sources, root)
    lock = stored.with_suffix(".lock")
    start = time.monotonic()

    while not stored.exists():
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if time.monotonic() - start > 900:
                raise TimeoutError(f"Shared decoder lock did not clear: {lock}")
            time.sleep(.25)
            continue
        os.close(fd)
        if stored.exists():
            lock.unlink()
            break
        temp = stored.with_suffix(f".{os.getpid()}.tmp")
        try:
            source_indices = {source: i for i, source in enumerate(sources)}
            with temp.open("wb") as stream:
                chunk = []
                for path, cursor, row, handoff in raw_rows(sources, errors):
                    chunk.append((source_indices[path], cursor, prepare(row), handoff))
                    if len(chunk) == CHUNK_ROWS:
                        marshal.dump(zlib.compress(marshal.dumps(chunk), 1), stream)
                        chunk.clear()
                if chunk:
                    marshal.dump(zlib.compress(marshal.dumps(chunk), 1), stream)
                marshal.dump(errors, stream)
            temp.replace(stored)
        finally:
            temp.unlink(missing_ok=True)
            lock.unlink(missing_ok=True)

    if populate_only:
        return

    with stored.open("rb") as stream:
        while True:
            batch = marshal.load(stream)
            if isinstance(batch, dict):
                errors.update(batch)
                break
            for source, cursor, row, handoff in marshal.loads(zlib.decompress(batch)):
                yield sources[source], cursor, row, handoff
