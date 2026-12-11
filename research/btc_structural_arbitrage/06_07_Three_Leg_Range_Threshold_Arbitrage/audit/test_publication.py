"""A publication delay must never shift exchange liquidity."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from dual_cache import TIMED
from run_publication import runner

MS = 1_000_000
CLOSE = 1_800_003_600
START = (CLOSE - 100) * 10**9
I = next(i for i, c in enumerate(runner.CONFIG) if c["capital_usd"] == 10000 and c["delay_ms"] == 8)

with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp) / "case"
    p.with_suffix(".meta").write_text("KXBTC-H-R KXBTCD-H-T99.99 KXBTCD-H-T200.00\n")
    p.with_suffix(".ledger").write_text("".join(f"{c['capital_usd'] * 10000} 0 0\n" for c in runner.CONFIG))
    with p.with_suffix(".exchange").open("wb") as ex, p.with_suffix(".bot").open("wb") as bot:
        for i, key in enumerate((175, 75, 175)):
            ex.write(TIMED.pack(START, 8, i, key, 10000))
            ex.write(TIMED.pack(START, 9, i, 1, 0))
            bot.write(TIMED.pack(START + 4*MS, 1, i, key, 10000))
            bot.write(TIMED.pack(START + 4*MS, 6, i, 1, 0))
            bot.write(TIMED.pack(START + 4*MS, 2, i, 0, 0))
        ex.write(TIMED.pack(START + 15*MS, 8, 1, 75, 0))
        bot.write(TIMED.pack(START + 23*MS, 1, 1, 75, 0))
        bot.write(TIMED.pack(START + 50*MS, 2, 1, 0, 0))

    def fill(feed):
        args = [sys.argv[1], str(CLOSE * 10**9), "2147483647", "0",
                p.with_suffix(".meta"), p.with_suffix(".ledger"), p.with_suffix(".bin"), str(feed)]
        return json.loads(subprocess.check_output(args, text=True))["scenarios"][I][4]

    assert fill(0)[1] == 1, fill(0)
    assert fill(3)[2] == 1, fill(3)
    assert fill(5)[2] == 1, fill(5)
    print("PASS: shifting bot publication by 3 ms changes the fill at the unchanged exchange withdrawal time.")
