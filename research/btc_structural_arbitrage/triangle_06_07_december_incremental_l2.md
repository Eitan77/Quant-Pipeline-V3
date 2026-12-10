# December incremental L2: BTC triangle arbitrage #6 and #7

## Final result (2026-12-10)
All 84 session-hour keys in the available hourly raw/events inventory accounted for; 12 threshold-only segments had no matchable range contract, 72 matched segments (70 distinct UTC hours, 69.829 observed hours). Archive ends 2026-12-10 03:00 UTC. No December 1–5 hourly recordings in this archive. 353,529,250 raw messages and 268,721,819 relevant deltas processed in first pass. All three wider-grid expirations separately replayed over their full two-hour recorded subscription windows, replacing their final-hour results and adding $0.17. Metadata audit confirmed no additional earlier matched open windows in the recorded paired segments.

| UTC recording date | #6 | #7 | Combined |
|---|---:|---:|---:|
| Dec 7 | $1,826.37 | $1,138.00 | $2,964.37 |
| Dec 8 | $4,585.57 | $1,509.31 | $6,094.88 |
| Dec 9 | $1,992.71 | $1,465.12 | $3,457.83 |
| Dec 10 (partial) | $190.14 | $108.06 | $298.20 |
| Total | $8,594.79 | $4,220.49 | $12,815.28 |

1,175,092 bundles; 8,163 entries; $1,558,495.72 gross fee-inclusive turnover; 70/70 distinct matched UTC hours with positive conditional P&L. Largest individual clip 2,309 bundles; largest individual clip cost $4,371.14; largest session-hour spend $105,970.66. Median session-hour profit $73.105; largest $1,849.69. Restricting to zero observed gaps, no gzip error, and >3590s duration yields $10,927.19 conditional profit. No starting capital model.

## Method and caveats
Raw orderbook snapshots and deltas in receiver order; checkpoint seed where first raw cursor available; sid 1 sequence tracking including control acknowledgments; invalidate on gaps and reinitialize only on fresh snapshots; group consecutive updates with identical exchange clock. Match actual range and threshold metadata on close time, BRTI benchmark/secondary rules, exact strike boundaries, and two-digit custom strike precision. Strategy #6 R YES/lower NO/upper YES pays $1 and #7 inverse pays $2 if final settlement conventions and complete fills match. Actual settlement outcomes not reconciled. Shared observed/residual depth, subtract simulated fills and apply observed deltas, do not replenish unchanged liquidity. Whole-contract quantities, linear cent books, unrestricted profitable depth; positive net dollars after estimated 7% taker formula rounded up per leg/price slice, no extra margin floor. Nine-second pre-close exclusion. No additional execution latency, no non-atomic failed-leg model, no impact or actual orders. Two damaged ending-session streams replayed only readable prefixes; nine matched segments had gaps/truncation. Gap or reconnect reinitialization may count previously consumed depth again. Previous snapshot backtest used a 1 cent net margin floor so direct comparison is not controlled. These are conditional quote-replay profits, not empirical win rate or realized P&L. No infrastructure or other strategy work undertaken.

Full per-segment results, metadata audit and replay code are packaged in BTC_triangle_December_incremental_L2.zip in the chat.