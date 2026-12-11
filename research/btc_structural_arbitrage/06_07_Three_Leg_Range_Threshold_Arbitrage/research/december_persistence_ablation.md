# December persistence ablation — simultaneous IOC + adaptive rescue

All 168 archived ZIPs, 102 session-hour keys, 86 matched segments, 84 distinct UTC hours, 83.8283854553 recorded hours and 427,848,980 raw messages. 25 nonzero configurations plus zero-latency control. Identical results for all 86 segments for all five prior 10 ms persistence controls and zero latency ($17,064.48). Only parameter varied within each latency was persistence (0,1,2,5,10 ms); mode 3 simultaneous adaptive local rescue, 50% depth, 2c fee-adjusted margin, up to 3 payup ticks per leg, up to 3 rescue executions. Persistence measures age of positive observed top-of-book signal, not age of 2c margin at executable size; checks occur on book updates, not timer ticks.

| Entry latency ms | 0 ms wait | 1 | 2 | 5 | 10 |
|---|---:|---:|---:|---:|---:|
|5|11012.98|10968.23|10604.64|10542.52|10354.90|
|10|8176.32|8202.84|8038.75|8163.02|8225.80|
|25|3744.51|3706.92|3847.25|3934.55|3889.07|
|50|707.70|729.59|672.11|1577.59|1883.20|
|100|35.30|-129.94|-71.10|-359.48|63.80|

At 10 ms no wait: 2476 attempts, 1298 fully filled initially, 190462 initially matched bundles, 1406 rescue executions, $72 hourly settlement-floor drawdown, all four UTC dates positive. 10ms wait: 1721 attempts, 1069 full, 179287 matched, 803 rescues, $29.61 hourly floor drawdown. No wait produces 43.9% more attempts for 0.60% less net profit; at 5ms it produces 6.36% more profit. Recommend no wait as simple low-latency candidate, retain wait control for fresh-data comparison; at 50ms waiting improves in-sample results materially but both variants have losing days. All figures conservative modeled portfolio settlement-floor USD, including estimated fees, residual exposure and rescue. Not live or independent OOS, no capital/rate constraints, no real exchange batch processing skew or market impact, no intrahour drawdown guarantee. Earlier wider windows excluded as in prior replay.
