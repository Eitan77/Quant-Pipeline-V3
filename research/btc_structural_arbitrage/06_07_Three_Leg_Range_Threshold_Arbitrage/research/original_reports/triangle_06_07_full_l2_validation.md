# BTC triangle arbitrage #6 and #7: full available L2 depth replay — 2026-12-10

## Decision
Retain both as structural research candidates, not deployment-ready strategies. No new arbitrage family researched. This report supersedes the previous 71-hour L2 sample, and includes all matchable regular hourly events in the 59 downloaded September–November range and threshold snapshot archives. October includes every date. September and November do not have full overlapping L2 coverage.

## Coverage
|Month|Matched expirations|Raw snapshot rows|Invalid books|Unreadable members|
|---|---:|---:|---:|---:|
|Sep 1–10|225|24,393,697|6,560|25|
|Oct 1–31|723|153,361,791|24,921|0|
|Nov 1–4|75|14,134,748|0|26|
|Total|1,023|191,890,236|31,481|51|

981 standard $100-grid events plus 42 wider $250/$500-grid events (9 September, 30 October, 3 November). October had 724 regular paired event IDs, of which 723 permit exact ticker-derived replication; October 28 17:00 had incompatible range and threshold grids. Nonregular ticker suffixes and nonmatching contracts are not included. The 51 corrupt gzip members occur in SEP1015 and NOV0321; they were skipped. Raw counts refer to first-pass snapshot rows, not unique exchange updates. All four CPU cores used for ordinary hours; wide-grid concurrency reduced to two after hitting the 4 GiB VM limit. Native parser checked against original Python results on four events.

## Method
Family 6 buys range YES, lower threshold NO, upper threshold YES; conditional payout $1/bundle. Family 7 buys range NO, lower threshold YES, upper threshold NO; conditional payout $2/bundle. Use observed modal range center spacing w and thresholds center ± w/2 minus $0.01. Verify actual historical metadata, rule versions, rounding precision and settlement boundaries before trading. Generic contract terms: https://kalshi-public-docs.s3.amazonaws.com/contract_terms/BTC.pdf . The exact payout identity requires cent-resolution settlement and matching reference/time. No-data and asymmetric settlement contingencies must be reviewed.

Replay entire archived trading window through nine seconds before close, with zero execution latency, maximum quote age 250ms (2s sensitivity), price levels in whole cents, whole-contract quantities floored, crossed/locked and invalid books rejected, timestamp duplicates collapsed to last observation. All candidate portfolios share a per-market-side-price residual depth ledger. After a hypothetical fill, depth is deducted; subsequent snapshots update residual by observed quantity delta, floored at zero. Unchanged snapshots do not replenish hypothetical fills. Order-level cap 1/10/100/uncapped, not an hourly cap. Greedy chronological sweep of profitable marginal depth, stable tie ordering. Same-price depth may be refreshed by observed additions; counterfactual market impact not simulated. Taker fees estimated at 0.07*N*p*(1-p), rounded upward to cents on each leg/price slice. Actual historical fee overrides not verified. Not atomic, no failed legs, no market impact, no competition, no capital constraint, no peak cross-expiration collateral timeline. No execution-latency test in this full-depth run. Timestamps only approximate simultaneous exchange liquidity.

## Main results, 250ms maximum quote age, >=1c net margin, zero latency
|Month|Max 100 bundles per entry #6|#7|Combined|Uncapped #6|#7|Combined|
|---|---:|---:|---:|---:|---:|---:|
|Sep|426.46|247.12|673.58|2,259.25|1,475.59|3,734.84|
|Oct|6,475.57|3,364.23|9,839.80|43,609.06|13,429.74|57,038.80|
|Nov|548.69|186.74|735.43|2,491.46|775.05|3,266.51|
|Total|7,450.72|3,798.09|11,248.81|48,359.77|15,680.38|64,040.15|

October max 100: 245,501 bundles, 3,969 entries, $336,893.20 gross fee-inclusive purchase cost, largest expiration spend $11,740.20. Uncapped: 1,114,395 bundles, 3,796 entries, $1,450,416.20 gross turnover, largest expiration spend $80,628.81, largest single clip 19,800 bundles, largest clip cost $38,472.91. Gross turnover is not initial capital. Overlapping expirations, settlement release and position limits are not modeled. Both policies show positive opportunities in 693 of 723 October expirations and positive conditional profit on 31/31 covered dates. Cap-100 mean/median/min daily: $317.41/$294.36/$178.85. Uncapped mean/median/min daily: $1,839.96/$1,219.75/$450.92. All covered dates in Sep (10) and Nov (4) also positive conditionally. This is selection of profitable quote portfolios, not observed win rate or validated daily returns.

## Sensitivity: combined net USD
|Month|250ms, >=6c, cap100|250ms, >=6c, uncapped|2s, >=1c, cap100|2s, >=1c, uncapped|
|---|---:|---:|---:|---:|
|Sep|269.82|2,290.86|5,288.10|16,788.93|
|Oct|4,694.43|34,374.95|60,068.03|224,996.32|
|Nov|358.81|1,876.15|5,795.36|20,890.61|

2s quote freshness is much more optimistic and must not be mistaken for execution delay. Oct 1 alone contributes $10,807.84 uncapped; excluding that day leaves $46,230.96 and 30/30 positive covered dates. The largest individual depth sweep occurred seconds after market opening: 26OCT0112, 15:00:17.785 UTC, range B85750 YES at 6c, threshold T85699.99 NO at 53c, T85799.99 YES at 6c, quantity 19,067; conditional profit $6,190.41 after modeled fees. Quote ages 50/79/0ms, respectively. This was a historical snapshot opportunity, not evidence of actual fillable volume at a common instant. Opening dislocations deserve a dedicated execution audit.

## Limitations
No actual settlement-result verification, no atomic execution, no feed-delay or queue/competition model, no portfolio collateral simulation, no post-fill market-impact model. Observed quote snapshots are not incremental order-level events. Strategies are retained for further verification, not represented as guaranteed real-world profits. Earlier tape validation covered 50.7m trade records and documented matching triplet executions; identities/ownership are unknown. September and November L2 missing dates are untested, not zero-profit dates. No full December incremental L2 replay in this report. 
Daily primary results are saved alongside this report. The full per-expiration scenario outputs and replay source are in the downloadable research package provided in chat.
