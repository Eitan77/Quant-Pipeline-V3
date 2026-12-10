# BTC structural arbitrage #6 and #7 — validation, 2026-12-10

Status: both pass preliminary economic/quote-level validation; neither is live-execution validated. Competition is not a rejection criterion. Do not advance to other families until user approval.

## Mechanism
For matched same-expiration threshold indicators A (above lower strike), B (above upper strike), and range R=A-B, strategy #6 buys (R YES, A NO, B YES) and pays $1 per bundle; #7 buys (R NO, A YES, B NO) and pays $2. The scanner maps range center k to thresholds k-50.01 and k+49.99. This identity is conditional on exact rule equivalence and cent-resolution settlement; ticker-derived mapping is not a substitute for historical market metadata. If a subcent final value lies between the lower strike and range floor, #6 can pay zero. The generic BTC contract rules also specify no-data outcomes resolve NO; if all three resolve NO, #6 pays $1 and #7 pays $2. Asymmetric resolutions remain a risk. Reference: https://kalshi-public-docs.s3.amazonaws.com/contract_terms/BTC.pdf . Verify rule versions and metadata before deployment.

## Data and frozen methodology
Drive Market Data Archive, KXBTC and KXBTCD trade archives September–November 2026, including loaded backfills. Final 30 minutes of each event until nine seconds before close for entries; non-block trades, deduplicated by trade ID within market. Raw record counts include pre-filter and duplicate records. Regular market IDs parsed as NY local close; unusual suffixes not fully validated. October discovery; September and November validation (previously viewed, not fresh blind holdouts). Taker cost per order ceil(0.07*N*p*(1-p)*100)/100 dollars. Series-specific historical overrides not verified.
Trade tape uses most recent same-side print per leg, not actual executable asks. 100 contracts/leg, quote age 250ms, min net margin 6 cents per bundle.
Month,raw records,event IDs,eligible events,#6 hours,#7 hours
SEP,14556442,704,674,33,23
OCT,19504466,725,693,59,14
NOV,16626298,705,674,39,11
Total 50,687,206 records; 2,134 event IDs, 2,041 eligible. No malformed rows or members in final processed coverage. This is all available loaded event IDs, not a guarantee every archive member in Drive was downloaded.

## L2 snapshot replay (not full monthly coverage)
SEP 9–10: 26 event IDs, 3,654,812 raw snapshots.
OCT 13–14: 22 event IDs, 3,072,072 raw snapshots.
NOV 2–3: 23 event IDs, 2,977,211 raw snapshots.
Total 71 event IDs and 9,704,095 raw snapshots. 4,390,007 snapshots in filtered 30-minute windows; 2,551 crossed/locked snapshots invalidated. Best ask derived from YES asks / 1 minus best YES bid for NO. Require displayed top-level size >=100, latest observations at or before decision and delay, maximum age 250ms or 2s. Take first qualifying portfolio per hour per direction (not best retrospectively), with each leg limit frozen at trigger. Independent per-direction runs; sums not a shared-inventory simulation. Fees included.

Primary strict freshness 250ms, margin >=1 cent, 100 contracts per leg:
|Month|Family|0ms candidates|0ms conditional profit|50ms full-quote survivors|50ms conditional profit|50ms partial candidates|100ms full survivors|100ms conditional profit|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|SEP|6|10|40.07|5|25.18|5|3|10.18|
|SEP|7|11|37.72|7|26.90|4|4|22.33|
|OCT|6|7|35.99|4|19.63|3|3|17.88|
|OCT|7|4|11.65|1|1.06|3|1|1.06|
|NOV|6|4|10.04|3|7.67|1|0|0|
|NOV|7|3|14.44|1|1.97|2|1|1.97|
Total 39 zero-delay portfolios, $149.91 conditional profit, 21 full survivors at 50ms, $82.41 conditional profit excluding partial legs, 18 partial candidates. 12 full survivors at 100ms, $53.42 conditional profit excluding partial legs. With first signal across BOTH directions per event: 29 events, $98.96 at zero latency. At 250ms strict freshness, zero full survivors (partly mechanical age constraint). Gross capital upper bound $100 for #6, $200 for #7 per 100-bundle portfolio, absent collateral offsets; overlaps and settlement delays not modeled.

Higher margin >=6 cents with strict 250ms freshness, same size:
SEP #6 1/$10.39, #7 1/$12.84; OCT #6 2/$22.26, #7 1/$7.73; NOV #6 1/$6.46, #7 1/$9.27. Total 7/$68.95 zero delay. Four full survivors at 50ms, $41.60 excluding incomplete portfolios.

Sensitivity: age <=2s, margin >=6 cents:
SEP #6 14/$171.75, #7 15/$147.23; OCT #6 11/$102.18, #7 4/$32.44; NOV #6 10/$88.52, #7 6/$72.18. Total 60/$614.30 zero delay, materially inflated risk from stale asynchronous snapshots. 43 full survivors at 50ms, $417.00 excluding incomplete portfolios. Not realized P&L, not a lower bound on execution losses.

## Competition
Same-size, profitable 3-leg taker trade patterns with total span <=10ms and margin >=1 cent: 12,518 September, 10,603 October, 7,380 November after exact timestamp tuple deduplication (may still share trades). Anonymous trade prints do not establish common owner or detection latency. Competition observed, not disqualifying. Pattern counts are not unique opportunities.

## Decision
Both families are positive in ideal execution quote replays in all sampled months. #6 has more tape signals, #7 also merits retaining. Do not infer empirical win rate, drawdown, monthly return, or positive expected realized P&L from conditional settlement profits; incomplete fills, actual settlement outcomes, feed delay, quote synchronization and residual competition are not modeled. No full monthly L2 replay or December incremental replay completed. No AWS/Rust/live development yet. Only the report and summary results are committed here; raw archive and per-event outputs remain local.