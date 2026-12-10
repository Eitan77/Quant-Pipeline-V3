# Kalshi BTC strategy #8 — bounded-range/threshold dominance

## Result
Retain for execution research, not production. The full available regular-event September–November 2026 trade-tape screen contains 55,525,547 raw records and 2,132 event IDs, with 1,118,339 candidate strike combinations. 6,612,348 duplicate trades removed; 9 malformed gzip members; 46,469,611 usable records of size >=1. Two special expiry IDs screened separately, no 100-contract qualifying matches at 250ms. 213 tail-contract files excluded because their payoff direction was not verified. The 91 wider-grid events were re-screened using inferred $250/$500 bucket widths rather than $100. All results are conditional on correct historical metadata and settlement alignment; ticker inference is not an audit.

## Mechanism
For a bounded range R and threshold T, buy R NO plus threshold YES if the range is a subset of T, or R NO plus threshold NO if the range is disjoint from T. The pair pays at least $1 under ordinary aligned settlement rules; it sometimes pays $2. Use any compatible strike, not merely adjacent strikes. Generic contract rules: https://kalshi-public-docs.s3.amazonaws.com/contract_terms/BTC.pdf. Historic rules and actual settlement metadata not independently verified.

## Trade tape (100 contracts per leg, 250 ms)
| Month | Events | >=1c | >=3c | >=6c |
|---|---:|---:|---:|---:|
| Sep | 704 | 314 | 233 | 163 |
| Oct | 724 | 439 | 271 | 145 |
| Nov | 704 | 411 | 289 | 200 |
| Total | 2132 | 1164 | 793 | 508 |
The first qualifying pair and timestamp are stored by orientation, role, quantity, quote/print age and minimum modeled net edge. The tape uses last same-role trade prints, not executable quotes. Mixed passive/taker modes require maker-side print first; maker-side price is the complementary taker price. Queue priority is not known. At 6c edge the numbers of hours are 508 both taker, 333 maker range first, 388 maker threshold first, 531 both maker. These counts can overlap. Fees: standard taker 7% * N * p * (1-p), round up per order; assumed maker fee zero. Historic series overrides not verified.

## L2 sample
Sep 9–10 (32 events), Oct 13–14 (36), Nov 2–3 (31): 23,314,933 raw snapshots, 6,125,292 deduplicated filtered snapshots (including invalidation records); 2,990 locked/crossed snapshots invalidated; 52 malformed/unreadable gzip members; 502,152 duplicate timestamp observations. Final 30 minutes until 9 seconds before close. First qualifying candidate across both orientations, top-of-book size only. At trigger freeze both limits; simulate order arrival and re-check quote age and available displayed size. Test 250 ms and 2000 ms max quote age, 10/100/250 contract sizes, 1/3/6 cent net edges. Recovery selects cheapest compatible second leg or complementary side of original contract, with latency for acknowledgement and new order; if no recovery, charge full initial leg cost. No partial quantities, inter-snapshot changes, competing trades, queue or true exchange processing modeled. These are modeled payoff floors conditional on this replay, not actual fills or guaranteed realized profits. The 6c setting is exploratory, not a fresh holdout. No full monthly L2 replay or December cross-market incremental replay completed. The designated hourly threshold incremental folder was empty when checked.

### 100 contracts, 250 ms freshness, adaptive recovery
| Minimum net edge | 10 ms | 25 ms | 50 ms | 100 ms |
|---|---:|---:|---:|---:|
| 1c | $123.72 | $1.79 | -$171.62 | -$708.15 |
| 3c | $102.29 | $19.09 | -$53.29 | -$465.04 |
| 6c | $124.90 | $68.61 | $68.61 | -$136.12 |
At 6c, 50 ms, 14 attempts: 12 original full bundles ($109.76 minimum payout margin), 1 alternate hedge completed at a loss, 1 unresolved first leg charged worst-case. 12 profitable and 2 losing attempts, total modeled floor $68.61. Sep $24.89, Oct $27.19, Nov $16.53. This is too small and execution-sensitive to establish scalability. At 100 ms six attempts remain unhedged, and modeled floor is negative. The 250 ms freshness constraint mechanically eliminates full quote survivors at 250ms added delay in this sample.

## Bundle contents
Corrected event JSONL and aggregate CSVs; width-aware Python scanners (default output filenames contain `wide`, but running without --wide-only scans all regular event IDs), summary script, special expiry scan records. Raw source archives not included. Array shapes: tape result [orientation, execution role, size (1,10,100), matching age (10ms,250ms,2000ms), minimum net edge (1,3,6 cents), metrics (count, first profit, max profit, timestamp, acquisition cost, gap)]; L2 first/fills/recovery arrays documented in source. Profit units are 1/10000 USD. To reproduce use original archives in /mnt/data; scanners require numpy, numba and orjson. The supplied final event outputs merge the tail-filtered base scans with the width-corrected reruns. No GitHub branch changes were made.
