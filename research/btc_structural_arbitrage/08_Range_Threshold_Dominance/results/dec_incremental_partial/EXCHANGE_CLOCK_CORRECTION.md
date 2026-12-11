# Exchange-clock correction — December 10, 2026
SUPERSEDES all previously published December receive-clock latency results. Strategy 8 execution viability is NOT established.

Replayed two full raw archive members (00028, 00029), 8,070,732 messages, approximately 11 a.m.–1 p.m. Pacific. Exchange delta time msg.ts_ms; snapshots sending_ts_ms; sequence validation; same-ms updates grouped before orders; two independently seeded hours. No home-PC recv_ns used. Two modes: event-only (optimistic, ignores venue dissemination lag), and send-adjusted (order arrival = max(event bucket timestamp, relevant bucket sending_ts_ms) + modeled latency). This latter is an approximation, not a complete dual-clock order/market-data simulator; delayed signals reserve shadow liquidity early, and receive ordering within the venue clock needs further validation. 77 of 79 signal observations had positive exchange send delay; 219 exchange timestamp regressions <=4 ms clamped to preserve sequence ordering. No sequence gaps observed in completed runs. 7% modeled taker fees, no liquidation, bounded inferred range widths, integer displayed depth. No actual execution.

| delay ms | prior receive-clock completed P&L | event-only completed P&L | send-adjusted completed P&L | send-adjusted worst-case floor |
|---:|---:|---:|---:|---:|
|0|183.86|180.81|0.46|-326.47|
|10|171.99|2.82|0|-249.53|
|25|108.27|6.66|0|-149.49|
|50|60.80|0|0|-149.36|
|100|4.96|0|0|-138.54|
|250|6.76|0|0|-196.53|
|500|0|0|0|-203.74|
|1000|0|0|0|-137.28|

Worst-case floor writes off unmatched legs at entry cost; not realized P&L. The event-only 10ms floor was -3217.98. Same-ms grouping and revised scheduling mean this is not a pure one-variable comparison. Full December archive remains untested; no extrapolation. Historical code arb8_uncapped.py uses Predexon timestamp, arb8_scan_final.py uses created_time. Neither uses recv_ns. Predexon timestamp provenance is not verified, so historical latency results remain provisional. Do not mark as execution-passed.
