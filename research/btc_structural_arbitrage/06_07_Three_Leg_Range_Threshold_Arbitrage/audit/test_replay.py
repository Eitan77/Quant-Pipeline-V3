"""Exercise the native dual-clock replay with known exchange/receive ordering."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from dual_cache import RECORD
from run_dual import CONFIG
from shared_decode import decoded_rows

MS = 1_000_000
CLOSE = 1_800_003_600
START = (CLOSE - 600) * 1_000_000_000
SCENARIO = next(i for i, c in enumerate(CONFIG) if c["capital_usd"] == 10000 and c["delay_ms"] == 8)


def fixture(engine, withdrawal_ms, rescue_window=False, extra_confirmation_ms=0):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        meta, ledger, data = (path / name for name in ("markets", "ledger", "events"))
        meta.write_text("KXBTC-H-R KXBTCD-H-T99.99 KXBTCD-H-T200.00\n")
        ledger.write_text("".join(f"{c['capital_usd'] * 10000} 0 0\n" for c in CONFIG))
        with data.open("wb") as out:
            def emit(*record):
                out.write(RECORD.pack(*record))

            emit(4, 0, START, 0)
            for leg, level in enumerate((175, 75, 175)):
                emit(1, leg, level, 10000)
                emit(8, leg, level, 10000)
                emit(6, leg, 1, 0)
                emit(9, leg, 1, 0)
                emit(2, leg, START, 0)
            emit(3, 0, 0, 0)
            emit(4, 0, START + withdrawal_ms * MS, 0)
            emit(8, 1, 75, 0)
            if rescue_window:
                emit(4, 0, START + 10 * MS, 0)
                for leg in (0, 2):
                    emit(1, leg, 24, 10000)
                    emit(8, leg, 24, 10000)
            emit(4, 0, START + 15 * MS, 0)
            emit(1, 1, 75, 0)
            if rescue_window:
                emit(4, 0, START + 30 * MS, 0)
                for leg in (0, 2):
                    emit(1, leg, 24, 0)
                    emit(8, leg, 24, 0)
            emit(4, 0, START + 200 * MS, 0)
            emit(7, 0, 0, 0)
        return json.loads(subprocess.check_output(
            [engine, str(CLOSE * 10**9), "2147483647", "0", meta, ledger, data], text=True,
            env=dict(os.environ, CONFIRM_EXTRA_MS=str(extra_confirmation_ms))
        ))["scenarios"][SCENARIO][4]


def shared_decode_fixture():
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        source = directory / "20261207T05_raw.jsonl.gz"
        source.touch()

        def rows(_, errors):
            errors[str(source)] = "fixture trailer"
            update = {"type": "orderbook_delta", "seq": 1, "sid": 1, "sending_ts_ms": 123,
                      "msg": {"market_ticker": "KXBTC-H-R", "side": "yes", "ts_ms": 121,
                              "price_dollars": "0.25", "delta_fp": "-1.5"}}
            yield source, 1, {"recv_ns": 124 * MS, "connection_id": "test", "raw": json.dumps(update)}, 0

        def must_not_read_raw(*_):
            raise AssertionError("Repeat reader decompressed raw input")

        expected = list(decoded_rows([source], {}, None, rows))
        shared = directory / "shared"
        assert list(decoded_rows([source], {}, shared, rows)) == expected
        errors = {}
        assert list(decoded_rows([source], errors, shared, must_not_read_raw)) == expected
        assert errors == {str(source): "fixture trailer"}


if __name__ == "__main__":
    shared_decode_fixture()
    executable = str(Path(sys.argv[1]).resolve())
    before = fixture(executable, 7)
    equal = fixture(executable, 8)
    after = fixture(executable, 9)
    assert before[2] == equal[2] == 1, (before, equal)
    assert before[6] == equal[6] == 0, (before, equal)
    assert after[1] == 1 and after[6] > 0, after
    normal = fixture(executable, 7, rescue_window=True)
    delayed = fixture(executable, 7, rescue_window=True, extra_confirmation_ms=10)
    assert normal[12] > 0 and delayed[12] == 0, (normal, delayed)
    print("PASS: rescue arrival moves with fill confirmation and can miss time-limited liquidity.")
    print("PASS: later exchange updates do not leak into fills, same-ms removal wins the tie, and a delayed publication cannot supply withdrawn liquidity.")
