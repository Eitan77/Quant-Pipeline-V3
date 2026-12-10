"""Recreate the width-only metadata consumed by the uncapped replay; do not replace an existing full tape result."""
import json
from pathlib import Path
from datetime import date, timedelta

wide250 = "26NOV0117,26NOV0217,26NOV0317,26NOV0417,26NOV0517,26NOV0717,26NOV0817,26NOV0917,26NOV1017,26NOV1117,26NOV1217,26NOV1417,26NOV1517,26NOV1617,26NOV1717,26NOV1817,26NOV1917,26NOV2117,26NOV2217,26NOV2317,26NOV2417,26NOV2517,26NOV2617,26NOV2817,26NOV2917,26NOV3017,26OCT0117,26OCT0317,26OCT0417,26OCT0517,26OCT0617,26OCT0717,26OCT0817,26OCT1017,26OCT1117,26OCT1217,26OCT1317,26OCT1417,26OCT1517,26OCT1717,26OCT1817,26OCT1917,26OCT2017,26OCT2117,26OCT2217,26OCT2417,26OCT2517,26OCT2617,26OCT2717,26OCT2817,26OCT2917,26OCT3117,26SEP0117,26SEP0217,26SEP0317,26SEP0517,26SEP0617,26SEP0717,26SEP0817,26SEP0917,26SEP1017,26SEP1217,26SEP1317,26SEP1417,26SEP1517,26SEP1617,26SEP1717,26SEP1917,26SEP2017,26SEP2117,26SEP2217,26SEP2317,26SEP2417,26SEP2617,26SEP2717,26SEP2817,26SEP2917,26SEP3017".split(",")
wide500 = "26NOV0617,26NOV1317,26NOV2017,26NOV2717,26OCT0217,26OCT0917,26OCT1617,26OCT2317,26OCT3017,26SEP0417,26SEP1117,26SEP1817,26SEP2517".split(",")
# Only the exceptions are needed explicitly. Default width records are included for
# regular event candidates to preserve the original width lookup on overlapping hours.
path=Path("/mnt/data/arb8_tape_corrected.jsonl")
if path.exists():
    raise SystemExit("Refusing to overwrite existing tape result")
with path.open("x") as f:
    day=date(2026,9,1)
    while day<date(2026,12,1):
        for hour in range(24):
            expiry=day.strftime("%y%b%d").upper()+f"{hour:02}"
            width=250 if expiry in wide250 else 500 if expiry in wide500 else 100
            f.write(json.dumps({"expiry":expiry,"inferred_width_dollars":width})+"\n")
        day+=timedelta(days=1)
