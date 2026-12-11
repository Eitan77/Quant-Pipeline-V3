# Final December send-clock review (2026-12-10 PT)

## Accounting and coverage checks

- Consolidated hourly file: 1,182 rows; 1,143 usable scenario/hour rows; zero duplicate configuration/latency/expiry keys.
- Verified cash + minimum payout = floor P&L for every row (maximum absolute floating-point residual $1.4e-12).
- Verified each usable-hour aggregate reconciles to the latency summary (maximum residual $4.6e-13).
- Primary 10 ms: 97 usable expiry windows, 19 attempts, 19,913 matched pairs, 6 initial one-leg events, 10 rescue orders, 5,823 rescue contracts, 1,585 residual contracts, $523.85 fees. Net floor and known settlement P&L both +$526.57.
- Original mixed (9 windows): +$0.86. Strict merged (5 windows): $0.00. Checkpoint-split (83 windows): +$525.71.
- Dec 7 15:00 UTC checkpoint-split hour: +$1,018.13, 3 attempts, 7,894 matched pairs. Excluding that single hour, primary 10 ms is -$491.56. This outlier is not independently validated.
- Full-depth 10 ms: -$127.98. Full-depth 1/5/50 ms have 90 usable windows rather than 97; use the common-latency table for like-for-like comparison.
- Five unavailable expirations: Dec 10 07, 08, 09, 10, 11 UTC. The 09 and 10 UTC expirations lack target metadata; others have no valid overlap.

## Execution model review

The primary replay uses exchange sending_ts_ms, with modeled delay applied to order arrival, confirmation and rescue intervals. No extra local receive-time feed delay. A 250 ms book freshness gate and connection resets limit stale-book artifacts. The checkpoint extractor allows positive sequence gaps in filtered hourly data, which cannot establish complete continuity after splitting the originally multiplexed feeds. Same-ms grouping, monotonic timestamp clamping, simulated displayed-depth consumption, conservative residual threshold payout, and assumed taker fees remain modeling limitations. Alternative-strike/global recovery, live latency/priority and capital constraints are not validated. The original $24,808 result is invalid as an executable-profit estimate.

**Research-only; do not deploy.** Concentration and feed integrity remain blockers.

## Code provenance and reproduction

All 16 source files match their original Git blob hashes calculated directly from the final replay bundle. Six documentation/result files committed earlier also match the local Git blob hashes. No source modifications were made for this archival commit. Original superseded archives remain unchanged.

This GitHub folder contains code, documentation and consolidated results, not raw market data or the full per-batch replay bundle. Exact original archive-member indexes (archive_detail.json and archive_detail_split.json), per-batch jobs/targets, intermediate logs and rows remain in the final replay bundle strategy10_december_send_clock_recovery.zip (SHA-256 40e58ca8e564611d974f62fea0aedf05ee651236bc7f554cef02df5f387c5e1e). Restore those inputs and the referenced Drive market archives to reproduce the precise batch run. Paths in the archived scripts assume the original /mnt/data layout.

Build replay_seed and replay with g++ -O3 -std=c++17; build fast_extract and fast_extract_seedfix with -lz -ljson-c; build extract_strict.cpp as extract with -ljson-c; build merge_seq.cpp as merge. Python dependencies include NumPy and pandas. Use send_saved_pipeline.py / send_seed_pipeline.py for corrected checkpoint runs; older send_pipeline.py and original/strict controls are retained for reproducibility. The legacy run_all.sh includes event-clock sensitivity; only send-clock outputs enter the final summary. See SEND_FINAL_README.md for full methodology.
