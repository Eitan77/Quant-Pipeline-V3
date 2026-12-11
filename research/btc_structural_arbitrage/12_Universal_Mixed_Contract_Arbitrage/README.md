# Arb 12 — Universal mixed-contract payoff optimization

**Research status: preliminary; not deployment-ready.** This is strategy #12, not #11 (15-minute versus range dominance). Includes #1–11-style simpler covers; do not sum its P&L with those strategies without deduplicating fills and capital.

## Thesis and settlement model
Kalshi BTC markets KXBTC15M (UP/DOWN), KXBTC (hourly ranges) and KXBTCD (hourly thresholds) can have overlapping payouts at the same observation time. Join original contract catalog and market data on ticker, verify benchmark, observation time, rounding and equality conventions, and construct complete mutually exclusive settlement atoms. Use exact catalog floor/cap strikes, not inferred ticker boundaries. The 15-minute UP comparator is inclusive with two-decimal rounding; the hourly threshold comparator is strict. Do not mix contracts on incompatible observation windows.

For payout matrix A, integer quantities x, fee-inclusive cost C(x), maximize g-C(x) subject to A x >= g in every settlement atom and 0 <= x <= available displayed depth. The reference integer solver allows unequal quantities and arbitrary numbers of legs. Negative-cycle screening is a faster greedy approximation for interval payoffs and is not a global integer optimum. Only completed covers guarantee their modeled minimum payout; independent leg execution is not atomic.

## Data and historical report
Data source: [Market Data Archive](https://drive.google.com/drive/folders/17GTc83kOgqdUay6F-brCZsFgnjVIt8AD); [catalog manifest](https://drive.google.com/file/d/1JtThTNQmklRu_OwBRggOYHhF_K21T7eb/view). October discovery, September/November out-of-sample. Prior research conversation reported 789,829 catalog records validated, 2,132 shared settlement times matching, 965 three-series snapshot expirations (224/720/21), and 2,154 total indexed expirations with any series coverage. Reported 149.2 million snapshots and 23,300 simulated bundles, zero execution delay, 250 ms quote freshness, no fixed quantity/hourly trade cap. Missing data was not counted as zero profit.

Historical monthly figures in historical_reported.csv are transcribed from the prior conversation, rounded to dollars. **The full historical replay source, detailed per-bundle ledger and raw monthly result files were not recoverable in this workspace at archival time. These figures have not been independently reproduced from the saved files and must not be treated as verified or executable performance.** September's largest hour ($618,896 difference on rounded figures) is especially suspicious. The saved October pilot used assumed historical strike/boundary inputs; it predates catalog validation and is not the full monthly replay.

## December incremental L2 pilot (two expirations only)
Raw output files contain exact per-latency result records. December 6 19:00 UTC is a two-series 15m/binary threshold-dominance subset, not a novel three-series strategy. December 7 06:00 UTC uses three-series books; reported 377 contracts, 1.586M book records and zero mismatches across 5,657 checkpoint comparisons. Receive-time delay is a proxy, not measured exchange order arrival. Model: IOC price limits, displayed depth consumption, rounded taker fees, immediate residual liquidation, one pending bundle, no arbitrary quantity cap. A failed liquidation remains exposed; conservative P&L differs from actual-settlement P&L when uncovered inventory remains. The replay is greedy and does not prove global optimality, market impact, queue position or live fill probability.

| Latency (ms) | Dec 6 subset | Dec 7 mixed | Combined | Dec 7 three-series only |
|---:|---:|---:|---:|---:|
| 0 | 657.64 | 114.45 | 772.09 | 2.69 |
| 10 | 203.47 | -59.18 | 144.29 | -14.64 |
| 25 | -185.11 | -137.52 | -322.63 | -22.88 |
| 50 | -151.47 | -249.03 | -400.50 | -22.87 |
| 100 | -210.93 | -234.40 | -445.33 | -22.87 |
| 250 | -0.78 | -204.76 | -205.54 | -12.79 |
| 500 | -101.49 | -165.56 | -267.05 | -11.25 |
| 1000 | -203.97 | -186.42 | -390.39 | -30.49 |

USD, after modeled fees and unmatched-leg unwind. At 10 ms aggregate P&L is positive only because of the simpler Dec 6 subset; the Dec 7 universal strategy and specifically three-series attempts are already negative. No full December validation exists. No evidence of durable sub-10ms profitability yet.

## Reproduction and next steps
Run `python arb12_optimizer.py --self-test` (NumPy/SciPy; four synthetic tests passed in the archival environment). The research scripts are prototypes, with hardcoded source archive paths and expiry choices; inspect before running. Dependencies include numpy, scipy, numba, orjson. Raw market data remains in Drive, not in Git. Obtain and verify the full historical ledger, process every available December expiration across all three series, audit quote integrity/sequence resets/checkpoints, isolate novel mixed covers versus simpler strategies, and stress execution/competition/capital. Do not deploy on the basis of these results.
