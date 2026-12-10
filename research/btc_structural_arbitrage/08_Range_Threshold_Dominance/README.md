# Strategy 08 — Hourly BTC range/threshold dominance

**Status: retain for shared execution-engine research; not production validated.** Updated 2026-12-10. No live trading authorized.

## Structural edge
For a bounded range R and a threshold outcome T of the same expiration and settlement rules, R contained in T implies NO(R) + YES(T) pays at least $1; R disjoint from T implies NO(R) + NO(T) pays at least $1. The pair can pay $2. Require a strictly positive worst-case margin after order fees. Settlement alignment, exact boundary inclusivity, historical strike metadata, and fee overrides still require independent verification. No prediction of BTC direction is required.

## Evidence (modeled, not realized)
Completed-hedge profits only, after modeled entry fees but excluding unmatched-leg losses:

| Period | Overlapping coverage | Signals | 0 ms | 10 ms | 25 ms | 50 ms | 100 ms | 250 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Sep snapshots | 225 expiry IDs | 366 | $934.73 | $895.48 | $762.50 | $647.89 | $526.64 | $25.74 |
| Oct snapshots | 724 expiry IDs | 3122 | $29,878.52 | $28,322.05 | $24,902.70 | $20,321.18 | $13,802.81 | $11.26 |
| Nov snapshots | 75 expiry IDs | 194 | $1,988.29 | $1,719.19 | $1,587.92 | $1,161.46 | $534.67 | $0 |
| Dec incremental | 2 recorded hours | 382 | $183.86 | $171.99 | $108.27 | $60.80 | $4.96 | $6.76 |

September–November: 59 archives, 199,648,981 raw snapshots, 1,024 overlapping expiries, 3,682 qualifying signals, 26,721 attempts across eight latency scenarios. Incomplete September/November coverage; 52 malformed members. October zero-delay peak gross unsettled acquisition cost $59,460.30. At 50 ms October's no-recovery worst-case floor is -$107,931.32, not a realized or expected loss. No arbitrary size or per-hour caps in final snapshot replay; greedy consumption approximation and 250ms freshness constraint apply.

December: 2026-12-10 19:00–21:00 UTC, 8,070,732 raw messages; 44 zero-delay full attempts and 11,209 bundles. At 50 ms, six full attempts and twenty partial attempts, 3,467 unmatched contracts, -$2,078.42 no-recovery worst-case floor. Two independently seeded hours only; full December is **not complete**. Added latency is on receive-time clock; observed median sending-to-receive lag ~850–870ms, not modeled in execution. Snapshot and incremental clocks/freshness differ; do not compare as equivalent live forecasts.

## Folder guide
- `research/`: original research report; chronology and decisions in HISTORY.md.
- `code/`: original scanners, recovery sample, uncapped and incremental replay, aggregation, historical code versions.
- `results/`: historical trade-tape/capped/uncapped summaries, all signals, expiry coverage, two completed December hours, individual attempt ledgers and diagnostics for those hours.
- `logs/`: original execution logs.
- `archive/`: complete 2,099-file local research archive, including all 26,721 historical execution attempt rows, full intermediate JSONL and per-expiry output files. See archive/README.md for reconstruction and checksum.

## Remaining work
Complete all overlapping December incremental coverage; audit gaps and checkpoint integrity; model actual exchange-time order arrival and data latency; concurrently submit both legs, keep matched bundles, immediately liquidate unmatched quantities at available bid depth and include all costs. Alternative hedges are optional only if cheaper and provably compatible. Shared execution-engine research with #6/#7; do not treat completed-hedge P&L as net strategy profit.

Source market archives are external and not included. This folder preserves results and original experimental code, not a deployable bot.
