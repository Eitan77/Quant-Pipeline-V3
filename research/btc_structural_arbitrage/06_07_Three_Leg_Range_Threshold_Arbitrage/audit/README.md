# BTC #6 and #7 clock audit

## Coverage and inputs

The combined local hourly recorder at `D:/AlgoResearch/Quant-Pipeline-V3/live/kalshi_btc_1h` contains 126 session-hour raw files spanning 123 UTC hours, from December 6 at 18:00 through December 11 at 20:00, 2026. The last hour may be partial. The overlapping UTC hour keys are December 7 at 05:00 and 18:00 and December 10 at 01:00. Both local series-split export trees have eight session-hour keys and those keys also exist in the combined recorder. The combined originals contain the range and threshold updates together under the recorder session, connection and subscription sequence. The candidate input is the combined source, with no second application of the split files. Split content identity and mounted Drive archive completeness still require independent confirmation.

The published historical grid in `../results/proportional_full_latency_summary.csv` covers 89 original matched segments and 87 UTC hours. The original engine and parameters are in `../research/proportional_full_latency`. The historical grid is an archived control. Independently reproducing it requires matching the original segment manifest and rerunning the original parser and fee engine. The broader corrected grid must use the full local combined scope.

## Causality findings

- The original parser advances one timeline with the running maximum of sending time, falling back to event time where the sending time is missing. Later-published data can therefore influence a decision modeled before actual receipt. Publication time can also leave previously withdrawn liquidity in the execution book.
- The original parser groups contiguous updates by the numeric `clock` alone and evaluates after the group. That number cannot establish simultaneity across markets. The test fixture reproduces a false fill whenever a book withdrawal has occurred at the exchange but has not yet reached the bot.
- Corrected signals and rescue planning read receipt-time books. Arrivals read a distinct event-time book. Book data at the same timestamp as arrival takes priority. The fixture checks a withdrawal before, at and after an 8 ms order arrival.
- Delta timestamps use exchange `ts_ms`; snapshots use publication timestamps as a bound. The replay preserves sequence within each market when event timestamps reverse. It uses recorded `recv_ns` for observed availability and clamps receive reversals within the combined recorder. Extra feed delay changes receipt availability only. The one-way order delay does not include receipt lag. Fill confirmation defaults to the same one-way latency and is independently stressable.
- For a repeated UTC hour the corrected loader cuts the earlier session at the next session's first receipt and waits for initialization on the new connection. It reports the source files and compares already initialized markets to available raw-cursor checkpoints. This conservative policy may exclude liquidity around a handoff.
- The supplemental `clock_signals` statistic counts submitted signals whose exchange top-of-book edge already fails the original fee-adjusted 3-cent screen at detection, plus unknown exchange books. This is a timestamp attribution check. Negative deltas alone cannot distinguish other participants' fills from cancellations, and the current replay has no validated trade-to-delta join.

## Reproduce

From the strategy directory with Python 3.10+ and a C++17 toolchain, using a fresh scratch output per run:

```powershell
python audit/build_engine.py D:/scratch/legacy.exe
python audit/build_engine.py D:/scratch/dual.exe --dual
python audit/test_replay.py D:/scratch/dual.exe

$root = 'D:/AlgoResearch/Quant-Pipeline-V3/live/kalshi_btc_1h'
python audit/clock_inventory.py $root D:/scratch/clocks.csv --workers 8
python audit/run_dual.py $root D:/scratch/legacy.exe D:/scratch/baseline --legacy --original-manifest
python audit/run_dual.py $root D:/scratch/dual.exe D:/scratch/dual

$env:CONFIRM_EXTRA_MS = '10'
python audit/run_dual.py $root D:/scratch/dual.exe D:/scratch/stress --extra-feed-ms 10 --removal-lead-ms 1
Remove-Item Env:CONFIRM_EXTRA_MS

python audit/heatmap.py D:/scratch/dual/summary.csv D:/scratch/dual.svg 'Dual-clock replay'
```

On Windows the build was also exercised with `--cxx path/to/zig.exe c++`. The portable legacy parser is a control port. For literal original reproduction use the original `parser.cpp`, `fee.cpp`, `fee_parse.py` and `run_fee.py` with the archived ZIP layout and their documented GNU dependencies. Keep output with an incomplete hours manifest labeled partial.

## Limitations

Inferred L2 depth is counterfactual. The replay cannot model exchange responses to its own fills, unknown within-millisecond ordering, exact clock synchronization, matching-engine queue priority, broker processing delay or real API leg submission skew. The withdrawal-lead stress shifts removals earlier and additions later, subject to same-market sequencing. Drawdown in the summaries is cumulative hourly settlement-floor drawdown. It differs from mark-to-market drawdown. Fees and position values use the original settlement-floor model, with a shared cash ledger for both strategy directions. Initial fill and unmatched exposure counts come from modeled IOC fills. Full separate rescue loss and final price-based settlement have not been established.



## Provisional result

The checked-in partial comparison covers the seven common UTC hours on December 7, 05:00–11:59 UTC. It is an interim diagnostic. The first hour includes the combined feed handoff in the dual-clock run. The sending-clock input for these hours matches the archived line count and first and last send timestamps.

At $10,000 and 8 ms the sending-clock replay produced -$13.15, with 3 full fills in 26 modeled attempts and 160 unresolved legs. The dual-clock replay produced -$300.79, with no full fills in 25 attempts and 991 unresolved legs. All 25 dual-clock submissions had already lost the fee-adjusted edge on the reconstructed exchange book when the recorded feed triggered them. This supports asynchronous quote staleness in these hours. The originating market activity for the withdrawals remains unverified.

The supplied 14-hour reference used a separate implementation and its data keys were not supplied. No calibration to its figures was performed.

The focused December 7 05:00 UTC trace has eight stale submissions and 14 stale legs with a logged depletion. Thirteen of these legs have a unique raw depletion receipt after detection. Five of those 13 match public prints at the same ticker, side, integer millisecond, price and aggregate size. All five were already published by the exchange when detection fired. Comparing both exchange timestamp fields with the triggering feed update shows that the five depletions occurred 1–120 ms after the trigger event. Four were sent 2–119 ms after the first trigger publication and one tied at millisecond precision. The evidence supports short-lived liquidity that disappeared in the gap from trigger to bot receipt. The public trade and book records lack a common transaction identifier, so exact-size matches are attribution candidates.

Run the native engine with `TRACE_CSV` set to a per-hour output path and `TRACE_SCENARIO=40` for the $10,000 / 8 ms scenario. Pass that CSV, the locally available public trade tree, and the original combined raw file(s) to `python audit/attribute_trades.py TRACE TAPE OUTPUT RAW [RAW ...]`.

## Completed capture inventory

The initial 126 combined files yielded 576,021,997 readable messages and 437,620,637 BTC deltas. The inventory found 4,597,518 adjacent cross-market equal-clock observations, 5,531,549 delta publication lags above 8 ms and 15,203,401 receipt timestamps earlier than exchange event time. Two files terminated with compressed-stream errors. The updated loader records the error, consumes readable complete lines and resumes at the next available recorder session. It records checkpoint comparisons and mismatches.

The optimistic clock-envelope sensitivity uses the fastest receipt-to-publication gap observed so far on the connection as a lower-envelope clock reference. It assumes zero transit for that observation and can remove a positive common receipt-clock offset. Run it with `--clock-model envelope`. Use `audit/export_run.py RUN OUTPUT --expected N` to export coverage, scenario evidence, daily and hourly tables and a heatmap. The live recorder can create additional UTC-hour files during an audit. Each invocation enumerates its input paths before launching workers.

## Aligned replay checkpoint

The comparison in `aligned_partial` covers 19 common UTC hours on December 7, through 23:59 UTC. At $10,000 and 8 ms, sending-clock settlement-floor P&L was -$49.39 and clock-aligned dual-clock settlement-floor P&L was -$3,355.38. Initial full-basket fills fell from 20.25% to 1.27%. Unresolved legs rose from 963 to 9,863. The aligned replay counted 147 signals whose edge had already disappeared at detection. Rescue changed the local minimum-settlement value by -$551.48 in aggregate. The legacy source has two recorder segments in the 18:00 UTC hour. The report adds their original segment floors for the hourly comparison. The dual-clock run uses a single expiry-hour portfolio and processed both readable source spans, recording the truncated first gzip and the checkpoint handoff.

## Finalized-payout comparison on the fixed replay fills

The 25 common hours in the updated aligned snapshot have complete finalized settlement coverage for the $10,000 / 8 ms scenario. The original and dual-clock fills settled at +$115.29 and +$217.12, respectively. The dual-clock result becomes -$195.35 without its best hour and -$126.50 without its best UTC day. Its hourly realized-settlement drawdown was $278.51. Its worst-case settlement floor was -$3,482.88, and initial full fills were 1.35% compared with 22.82% on the sending clock.

The valuation uses finalized KXBTC and KXBTCD settlement catalogs for December 2026. It reapplies the payouts to the fixed executed positions and verifies that each valuation falls inside the replay's payoff range. The funded simulation still releases the original conservative floor at the original time. The actual payouts do not change account sizing or subsequent trades.

## Shared input decoding

Pass the same scratch directory as `--decoded-root` to the aligned, stress and clock-envelope replays. They reuse compressed normalized records keyed by the source paths, sizes and modification times. Book availability, event ordering and execution remain separate in each replay. The reuse test checks identical normalized records, preserved source-error receipts and absence of a second raw decode.

The next aligned snapshot covers 43 common hours with finalized payouts. At $10,000 and 8 ms, P&L was +$607.01 on the legacy fills and +$416.18 on the aligned fills. Aligned P&L was +$3.71 without the best hour and +$72.56 without the best day. Its fee-inclusive settlement floor was -$9,983.82. The initial full-basket rate was 0.74%, and 395 submissions appeared stale on the reconstructed exchange book at detection.

## Exact original reproduction

The original control in `results/original` matches all 89 session-hour manifest keys, raw line counts and first and last publication times. All 99 archived capital-by-order-latency settlement-floor P&L cells reproduce exactly. At $10,000 and 8 ms the reproduced value is +$1,451.4465. Both original segments are preserved in the two UTC hours with two archived recorder sessions.

## Complete comparison on the original UTC-hour scope

The `results/matched` comparison covers all 87 UTC hours represented by the original 89 segments. At $10,000 and 8 ms, the original floor was +$1,451.45 and the aligned dual-clock floor was -$9,999.38. Initial three-leg fills fell from 29.41% to 0.70%. The aligned run logged 417 stale submissions, 34,093 unresolved legs, $304.10 in fees and -$917.25 in local floor change attributable to rescue. The original logged 4,481 unresolved legs and $1,631.36 in fees.

Finalized local payouts cover both replay paths for 76 of these hours at $10,000 and 8 ms. The fixed fills revalue to +$752.04 on the sending clock and +$419.62 on the dual clock. Removing the dual-clock best hour leaves +$7.14. Removing its best UTC day leaves +$76.00. Its realized-settlement hourly drawdown on those common hours was $362.91. The missing-settlement columns identify the contracts outside that revaluation.

## Publication-clock replay

Run `audit/build_engine.py ENGINE --publication`, then `audit/run_publication.py INPUT ENGINE OUTPUT DECODED RANGE_CATALOG THRESHOLD_CATALOG --workers 10`. Use `audit/report_publication.py OUTPUT REPORT` for the hourly and scenario tables. The engine groups observed updates by exchange publication time plus the configured feed delay. It consumes event-time liquidity for IOC arrivals, with event updates winning ties. Per-connection sequence is retained when publication timestamps reverse. Initial exchange snapshots and cursor checkpoints are anchored to the publication timestamp of the corresponding source message. Checkpoints are an initialization and recovery proxy. Order confirmations use the specified one-way order latency, then each rescue order incurs another outbound latency. Finalized payouts revalue fixed fills where all positions have known outcomes. Sizing and release of capital use the original settlement-floor ledger.

The run takes a snapshot of the input path list at launch. An hour with no qualifying three-contract metadata is recorded with zero configurations replayed. Coverage receipts identify source damage and skipped or invalid book messages. The recorder receipt model remains available in the previous audit artifacts.

### Publication-clock sweep results

The run checked all 125 indexed UTC hours and replayed 110 eligible hours across 616 configurations. Fifteen hours lacked qualifying triangle metadata. Three replayed hours have source or active-tail gzip errors and use their readable complete lines. At $10,000 and 8 ms one-way order latency, 0/1/3/5/7/10/15/20 ms feed produced finalized-payout P&L of +$350.11/+$166.68/-$54.42/-$183.54/-$296.27/-$417.30/-$490.99/-$558.61. Finalized catalog coverage spans 84–85 traded or no-position hours at these settings. The settlement floor covers all 110 eligible hours and is negative at all eight feed settings for this capital and order delay. Results and coverage are under `results/publication`.
