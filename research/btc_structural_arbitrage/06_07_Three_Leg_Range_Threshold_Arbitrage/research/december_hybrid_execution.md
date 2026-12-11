# Hybrid taker entry + adaptive rescue — #6/#7

## Full December replay
All 168 available ZIPs as of Dec 10 21:00 UTC; 102 session-hour keys, 86 matching segments, 84 distinct UTC hours, 83.828385 recorded hours, 427,848,980 messages. Zero latency control reproduces $17,064.48 and agrees with the previous buffered engine on all 86 segments. 40 nonzero scenarios + zero control.

## Causal rule
Use fee-adjusted entry margin, persistence, fraction of profitable depth and buffered IOC limits from the previous engine. At signal time, count executable residual depth in each leg within its largest buffered limit. If the second-smallest depth is at least R times the smallest depth, take the smallest-depth leg first; otherwise send all three legs. After first leg fill, confirm after one latency interval, then send the other two orders sized to actual fills (arriving one more interval later). Reprice variant instead invokes the existing adaptive rescue planner on the first-leg fill at confirmation. In either case, local rescue maximizes minimum modeled payout plus execution cash flow over candidate equalization targets, including fees, then submits price-limited IOC orders. Up to three local rescue executions. No maker orders, arbitrary fixed contract cap or hourly trade cap. Each scenario uses independent shared-across-triangles residual book depth. Fixed route controls use same signal settings (50% depth, 2c edge, 10ms persistence, up to 3 payup ticks/leg); best hybrid rows can have different settings, so compare exact configurations in comparison.csv. Prior full-depth fixed batch/sequential at 25ms: $4,074.43/$4,490.42.

| Delay ms | fixed batch control | fixed seq control | best hybrid |
|---:|---:|---:|---:|
| 5 | 10354.90 | 8782.05 | 10614.29 |
| 10 | 8225.80 | 6341.07 | 8208.23 |
| 25 | 3889.07 | 3193.33 | 5056.05 |
| 50 | 1883.20 | 876.54 | 1655.17 |
| 100 | 63.80 | -316.39 | 721.81 |

## Recommendation
25ms full-depth hybrid: 2c minimum net margin; no additional persistence; up to 3 payup ticks/leg retaining positive worst-limit margin; R=2. 216 batch routes and 1431 sequential routes, $5056.05 conservative floor, $174.92 maximum drawdown of cumulative UTC-hour settlement floors, 53 positive/29 negative UTC hours (2 flat), 4/4 positive dates. Daily: 84.28, 2478.42, 594.14, 1899.21. Gross buy turnover $242676.69, not concurrent required capital. 8226 locally unresolved contracts counted after attempts; all holdings included in modeled payout. Lower-risk 25ms alternative: 50% depth, 10ms persistence, R=3; $3912.25 floor, $34.19 hourly floor drawdown, 60 positive and 16 negative UTC hours (8 flat); daily 276.13, 1895.69, 411.75, 1328.68. 251 batch/700 sequential routes. At 5ms and 10ms prior best buffered/global fixed methods remain ahead of hybrid ($11798.82/$8954.70); preferred low-risk 10ms buffered batch remains $8225.80 / $29.61 hourly floor drawdown. At 50ms earlier filtered sequential remains consistent on all four dates, while higher-profit hybrid and batch variants have losing dates. At 100ms hybrid small and inconsistent; do not recommend as validated.

## Chronological sensitivity (not independent OOS)
Selecting highest floor over Dec 7–8 among new scenarios gives batch control at 5 and 10ms, full hybrid at 25ms, batch control at 50ms, hybrid R=2 at 100ms. Corresponding Dec 9–10 floors: $4535.70, $3790.60, $2493.35, $607.52, $75.84. All four dates already used in previous development; this is not untouched validation. Results are simulated and conditional on exact settlement equivalence, assumed rounded standard taker fees, reconstructed receive-time books, fixed latency, no within-batch skew or own-order feedback, and no capital/rate constraints. Resync may reset residual depth. Worst-settlement sums are conditional lower bounds for the simulated holdings, not guarantees of real-world profit. Settlement-level drawdown excludes live intrahour exposure. Earlier wider windows not included.

## Reproduction
Compile generated replay.cpp with g++ -O3 -std=c++17 -lz -ljson-c (libraries after source). Run scan.py with source archives in /mnt/data and this folder at /mnt/data/dec_hybrid; existing results.jsonl skips completed sessions. analyze.py and summarize.py generate comparison and settlement bounds with prior baseline and settlement artifacts; those are in previous research package. build.py derives from previous dec_exec_buffer/replay.cpp. Detailed route counts in results.jsonl, config definitions in config.json.