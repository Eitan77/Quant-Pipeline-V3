# December margin ablation — simultaneous IOC + adaptive rescue

All 168 available archives; 102 session-hour keys, 86 matched segments, 84 distinct UTC hours, 83.8283854553 recorded hours, 427,848,980 raw messages. 30 nonzero scenarios and zero control. All 86 zero and 2c no-wait controls match prior persistence replay exactly. Only entry screen varied: 0–5c (0 means strictly positive), 50% depth, zero persistence, mode 3 adaptive local rescue, up to 3 price-buffer ticks per leg and 3 rescue executions. Entry screen applied to full-depth clips before 50% sizing and price buffers; rounded fees after sizing and payup can reduce margin to below threshold, though quoted worst-limit bundle still positive.

| Delay ms | 0c | 1c | 2c | 3c | 4c | 5c |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 9664.75 | 11958.06 | 11012.98 | 9764.40 | 8437.75 | 7095.40 |
| 10 | 6350.93 | 8242.49 | 8176.32 | 7112.33 | 6130.06 | 4913.39 |
| 25 | 1108.79 | 3698.07 | 3744.51 | 3255.70 | 2584.07 | 1915.55 |
| 50 | -1961.71 | -31.07 | 707.70 | 1377.92 | 466.21 | 495.11 |
| 100 | -4356.00 | -1674.74 | 35.30 | 211.98 | -430.43 | -110.40 |

At 10ms:

| Margin c | Attempts | Net floor USD | Hourly floor drawdown USD | Gross buy turnover USD | Rescue executions |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 8984 | 6350.93 | 166.81 | 1047346.17 | 5450 |
| 1 | 4196 | 8242.49 | 45.69 | 528230.18 | 2532 |
| 2 | 2476 | 8176.32 | 72.00 | 319510.96 | 1406 |
| 3 | 1607 | 7112.33 | 157.59 | 208247.69 | 861 |
| 4 | 1143 | 6130.06 | 75.10 | 137613.12 | 550 |
| 5 | 860 | 4913.39 | 67.01 | 88933.97 | 415 |

Recommendation: fixed 2c as provisional default; 1c also strong at 5–10ms and has lower hourly floor drawdown at 10ms, but requires more turnover and orders. At 10ms both positive all four recorded dates; 2c earns 99.2% of 1c with 41.0% fewer attempts and 39.5% less gross buy turnover (not concurrent capital). 2c extrapolation at 10ms $70,226/720h, not forecast. At 50ms 3c better but latency sensitivity remains pronounced; no independent validation. All figures conditional modeled worst-case portfolio settlement USD including estimated rounded taker fees, rescue and residual exposure. Fixed receive-to-arrival latency, no real batch skew/market impact, shared residual depth, possible resync resets, no rate or capital constraints, intrahour risk unmeasured. Earlier wide windows omitted consistently.

Reproduce with build.py from prior dec_persistence/replay.cpp or compile included replay.cpp (g++ -O3 -std=c++17 replay.cpp -o replay -lz -ljson-c), scan.py with archives in /mnt/data and folder /mnt/data/dec_margin, compare.py and summarize.py use previous persistence/settlement artifacts.