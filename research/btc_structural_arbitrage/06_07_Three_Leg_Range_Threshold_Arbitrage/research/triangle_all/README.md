# BTC triangle arbitrage #6 and #7 — full available historical L2 depth replay

## Results
All 1,023 matchable regular hourly expirations from 59 downloaded range and threshold snapshot ZIP archives across September–November 2026 were processed (225 September, 723 October, 75 November). October spans all 31 dates; September and November overlapping coverage stops on September 10 and November 4, respectively. 191,890,236 raw snapshot rows, 31,481 invalid books, 51 unreadable gzip members. Standard $100 grid: 981 events; wider $250/$500 grid: 42. October 28 17:00 had incompatible strike grids and was not paired.

Zero execution delay, maximum quote age 250 ms, minimum net margin 1 cent per three-contract bundle, estimated taker fees:

| Month | #6, clip cap 100 | #7, clip cap 100 | Combined | #6, uncapped | #7, uncapped | Combined |
|---|---:|---:|---:|---:|---:|---:|
| September | $426.46 | $247.12 | $673.58 | $2,259.25 | $1,475.59 | $3,734.84 |
| October | $6,475.57 | $3,364.23 | $9,839.80 | $43,609.06 | $13,429.74 | $57,038.80 |
| November | $548.69 | $186.74 | $735.43 | $2,491.46 | $775.05 | $3,266.51 |
| Total | $7,450.72 | $3,798.09 | $11,248.81 | $48,359.77 | $15,680.38 | $64,040.15 |

October has 693 positive expiration IDs out of 723 tested and all 31 covered dates show positive conditional profit. This is not an observed trading win rate. At 6 cents minimum net margin, October theoretical profit is $4,694.43 with clip cap 100 and $34,374.95 uncapped. October 1 was an outlier ($10,807.84 uncapped); excluding it gives $46,230.96. At 2s quote age, outcomes are far more optimistic and should not be treated as tradable.

## Replay
#6 buys range YES, lower threshold NO, upper threshold YES; assumed payout $1. #7 buys the opposite three outcomes; assumed payout $2. Exact payout requires matched settlement benchmarks and cent-resolution rules; historical market metadata and settlement outcomes have not been independently validated. See https://kalshi-public-docs.s3.amazonaws.com/contract_terms/BTC.pdf .

All archived timestamps before nine seconds to close were eligible; quote age is distinct from order execution latency (zero in this test). Range width is inferred from modal strike spacing. Candidate scan followed by full price-level depth sweep. Greedy chronological shared liquidity ledger consumes depth and reconciles observed snapshot changes, avoiding repeated use of unchanged quotes. Whole-cent prices and whole-contract quantities; invalid/crossed/locked quotes discarded. Fees estimated at 0.07*N*p*(1-p), rounded upward to cents for each leg/price slice. No hourly trade limit; cap is per entry. No total budget limit or overlapping collateral calculation. All prices, sizes, timestamp alignment and fillability are counterfactual, not realized executions. Actual exchange fee overrides, competition, partial fills and legging risk are not modeled. Large early-opening dislocations require special scrutiny. Older 2s quote age is sensitivity only.

## Reproduction
The source expects the original ZIP archives under `/mnt/data` and creates JSONL outputs in `/mnt/data/triangle_all`. Adjust `ROOT` and `OUT` in `replay.py` if needed. The 59 archive names and sizes are listed in `archives.csv`.

Linux prerequisites: Python, NumPy, Numba, orjson, g++, libdeflate development headers/library.

```sh
cd /mnt/data/triangle_all
g++ -O3 -shared -fPIC fastparse.cpp -ldeflate -o fastparse.so
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 WORKERS=2 python replay.py all_depth
python summarize.py
```

Use a fresh output tag for an independent rerun; `summarize.py` reads `all_depth.jsonl`. The replay checkpoints completed event IDs; standard runs used four workers, wide-grid runs used two to avoid memory pressure. `all_depth.jsonl` contains the completed per-event scenario results. `hourly_results.csv`, `daily_summary.csv`, `monthly_summary.csv` use cents for cost and profit fields, while `daily_primary.csv` uses USD. `coverage.csv` records raw row counts and read errors. `outlier_audit.json` contains sample fill-slice diagnostics, not order executions.

## Status
Retain both candidates for more execution and settlement validation. Not a deployable strategy, no AWS or Rust backend work undertaken, no other strategy family advanced.
