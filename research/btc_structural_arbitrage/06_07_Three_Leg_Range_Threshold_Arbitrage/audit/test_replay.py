"""Exercise the native dual-clock replay with known exchange/receive ordering."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from dual_cache import RECORD
from run_dual import CONFIG

MS = 1_000_000
CLOSE = 1_800_003_600
START = (CLOSE - 600) * 1_000_000_000
SCENARIO = next(i for i, c in enumerate(CONFIG) if c["capital_usd"] == 10000 and c["delay_ms"] == 8)


def fixture(engine, withdrawal_ms):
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
            emit(4, 0, START + 15 * MS, 0)
            emit(1, 1, 75, 0)
            emit(4, 0, START + 100 * MS, 0)
            emit(7, 0, 0, 0)
        return json.loads(subprocess.check_output(
            [engine, str(CLOSE * 10**9), "2147483647", "0", meta, ledger, data], text=True
        ))["scenarios"][SCENARIO][4]


if __name__ == "__main__":
    executable = str(Path(sys.argv[1]).resolve())
    before = fixture(executable, 7)
    equal = fixture(executable, 8)
    after = fixture(executable, 9)
    assert before[2] == equal[2] == 1, (before, equal)
    assert before[6] == equal[6] == 0, (before, equal)
    assert after[1] == 1 and after[6] > 0, after
    print("PASS: later exchange updates do not leak into fills, same-ms removal wins the tie, and a delayed publication cannot supply withdrawn liquidity.")
