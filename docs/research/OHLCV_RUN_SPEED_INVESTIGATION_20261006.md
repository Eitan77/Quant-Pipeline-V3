# OHLCV run throughput investigation - 2026-10-06

Initial read-only investigation, followed by the validated acceleration described below. Research inputs and sealed boundaries remain unchanged.

## Verified explanation

The previous shared run reused every ordinary surface: 1,266 ordinary and 3,062 tail surfaces reused, with only 1,882 tail surfaces fresh. Current pack has 1,905 ordinary and 1,252 tail surfaces, all fresh. Counts come from each evidence/reader.json surface definition joined to build_reuse.json distribution keys. Thus the previous run never paid the fresh ordinary-distribution cost that dominates the current stage.

The previously reported fresh-work reference window (old coverage tasks 2840-2900) was entirely 2 percent single-feature tails at resolutions 5 and 10. Current tasks 60-90 are full-population dual grids at resolutions 3, 5 and 10. These are not matched workloads. A normalized surface-target rate alone does not correct for population size, sorting, or cell count.

Current 60-90 window: 142.0827 minutes, 1,536 surface-target evaluations, 384 surface/target-slab SQL calculations. Approximately 22.2 seconds per surface/target-slab including the GPU/grouped evidence work. Input universe is 45,404,726 rows.

## Code-confirmed cost

production/distribution_metrics.py runs a separate DuckDB query for each surface. It assigns cells, performs symbol/session/cell ordered lag windows for episode starts, and computes exact medians, distinct security counts and other statistics for all/security/month grouping sets. consume() processes surfaces sequentially. coverage.py partitions targets into four-target slabs, repeating this work across target slabs and resolutions. DuckDB auto threads resolves to 2 in DistributionConsumer._connect(). GPU acceleration applies to moment reductions; it does not eliminate these SQL calculations.

Both runs report fused_streaming with resident_input_bytes=0. GPU non-residency is therefore not a new difference. Current compressed source observations are 10.01 GB versus 13.51 GB previously, so larger compressed source files do not explain it. All 11 machinery file SHA256 hashes match the launch audit receipt.

Recent artifacts and worker CPU advance; active stderr is empty. No evidence of a stalled worker or engine change. The 2-3 day estimate from task count was a rough extrapolation, not a reliable forecast: later tasks include tails with different costs.

## Improvement worth evaluating separately

Profile fresh ordinary distribution SQL and test bounded reuse of cell assignments/episode ordering across compatible target slabs, while preserving exact medians and all required evidence. Test explicit DuckDB thread counts against memory/spill behavior on a representative isolated case. Do not assume that more threads helps, remove exact statistics, or patch/restart the live run without validating evidence equivalence and run identity policy.

Sources: both run roots under D:/AlgoResearch/Quant-Pipeline-V3/runs; evidence/reader.json, evidence/coverage_plan.jsonl, events.jsonl, build_reuse.json, coverage_resource_metrics.json; docs/SCAN_SPEED_2026-10-02.md; docs/research/OHLCV_PIPELINE_MACHINERY_HASHES_20261005.json; src/quant_pipeline/production/{coverage,distribution_metrics,resource_policy}.py.

## Implemented acceleration

Old worker and heartbeat were stopped before edits. Successor `ohlcv_intraday_states_fast_20261006` preserves the old run, imports all 251 discovery sessions and 90 committed tasks, and verifies every packed-input SHA256. Research inputs, targets, horizons, surfaces, periods and sealed boundaries are unchanged. SUCCESSOR_REUSE.json records provenance and original build fingerprints.

Shared distribution path can now prepare immediate predecessor feature ranks and target validity masks once per session. Unique security/session/minute keys are required; duplicates fail. Episode starts match the original per-cell ordered lag definition because continuation requires the immediately prior clock minute, the same cell, and a valid target. Prepared inputs are committed atomically and verified on reuse. Global/security/month aggregates use integer dictionary keys internally, restored to canonical labels for output. Exact SQL medians and all eight statistics remain; the consumer retains independent moment reconciliation against CUDA outputs.

The explicit 1 GiB accumulator cap is admitted against all planned batches (largest 442,109,952 bytes). Ordinary-grid resident inputs require 8,218,255,406 bytes. The earlier 5 GiB reservation prevented residency; the smaller admitted cap allows the existing resident CUDA executor to be used. The larger tail grid may still stream. No GPU kernel was changed.

Validation: gap/missing/tail/resolution parity test passed; actual shared CUDA coverage/resume/query integration test passed. Matched full-year ordinary dual r10 query, four targets, same 2 GiB SQL limit: reference 37.905s; accelerated four threads 32.160s; accelerated eight threads 21.577s. Eight threads selected: 1.757x query speedup. Counts, episodes, securities, medians and wins match; floating moments match production tolerances. The approximately 359-second preparation is paid once, with session checkpoints for resume. This is a component speed gate, not verified overall scan acceleration or an ETA.

Launch: normal pipeline resume into the successor with configs/machines/intraday_distribution_fast.yaml. RESUME_RECEIPT.json records logs/PID. The 25-minute heartbeat now follows the successor and measures durable fresh-work batches; it must never resume the old run. Full completion remains pending.

Live startup confirmation: 251 sessions / 45,404,726 observations reused. Two newly published r5 surfaces match their old full-year outputs within production tolerances. One adjacent publication interval improved from 33.477s to 18.333s (1.826x); durable batch throughput remains pending. See LIVE_ACCELERATION_CHECK.json.

## Repeated SQL fix and current successor

The first accelerated worker failed at 2026-10-06T15:45:15Z after SQL was dynamically admitted with only a 1 GB limit. GPU-staged inputs still retained their CPU file mappings. Coverage now releases these mappings after successful GPU residency and before SQL consumption. The focused CUDA integration test verifies coverage, resume and independent moment reconciliation on this path.

Current successor: `ohlcv_intraday_states_cached_20261006`, machine `configs/machines/intraday_distribution_cached.yaml`. Both prior runs are preserved and must not be resumed. It imports 90/750 committed tasks, 251 sessions and 45,404,726 observations; packed input hashes were verified. Feature definitions, target horizons, scope and GPU reduction kernels are unchanged.

For each surface, SQL now creates cell and episode membership once for all 12 targets. Bounded four-target exact aggregations read that shared temporary table. The full result is committed to an integrity-checked, restart-safe, 4 GiB disk cache. Subsequent target batches load the cached slice without opening SQL. LRU eviction affects only disposable derived cache entries. Final evidence still reconciles counts, sums and squared sums against the independent CUDA reductions.

Matched full-year dual r10 gate, 45,404,726 rows, same eight threads and actual 4.6 GiB SQL limit: prior three source queries total 64.894s; shared-membership calculation 47.531s; two cache hits plus comparisons 0.690s. Total 48.221s, 1.346x speedup, 25.7% less time. All 12 targets and all/security/month outputs match the reference within production tolerances. See `TARGET_CACHE_VALIDATION.json` in the current run. An earlier all-target median layout was rejected because it was slower; the launched layout bounds simultaneous median state.

Focused validation: cache persistence/no-SQL restart/integrity test and CUDA shared coverage/resume integration passed (2 tests). The normal pipeline was resumed at 2026-10-06T16:28:17Z, with logs and launcher PID in `RESUME_RECEIPT.json`. This is a component timing result; durable fresh-batch throughput and full 750/750 completion remain pending. The 25-minute monitor follows only the current successor.

Live startup verified at 16:31:57Z: one launcher/child worker, empty active stderr, advancing CPU, new all-12-target surface caches published at 16:30:58Z and 16:31:46Z, and 10.3 GiB available host RAM. Coverage remains 90/750 until the current batch commits. `MONITOR_STATE.json` records this fresh-artifact baseline without treating imported metrics as current throughput.

## Follow-up engine consistency check

Compared current files directly against `OHLCV_PIPELINE_MACHINERY_HASHES_20261005.json`: 8/11 are identical, including segmented_task.py, segmented_scan.py, segmented_cuda.py, pack_inputs.py, evidence_store.py, evidence_artifacts.py, evidence_reducer.py and session_build.py. Runner orchestration, coverage and exact distribution SQL have changed for the documented shared caching/admission acceleration. The added distribution_inputs.py helper and resource-policy settings are also shared infrastructure. A search of coverage, distribution metrics, predecessor preparation and CUDA execution found no OHLCV pack/run-name special branch. The active runner resolves the feature registry and invokes the shared coverage executor and DistributionConsumer.

Current resource metrics confirm `fused_resident` with 8,218,255,406 resident input bytes. The prior shared expansion reported `fused_streaming`; this is an existing shared backend option, not a new numerical kernel. The live result cache has served 641 surface batches without recalculation as of 22:51Z. The matched full-year parity benchmarks support faster execution for their measured cases. They do not establish identical whole-run pace for every new surface: the previous expansion reused all 1,266 ordinary surfaces plus 3,062 tails, whereas the new pack computes 1,905 ordinary surfaces and 1,252 tails fresh. No batch-specific engine rewrite or regression was identified in these checks; a universal same-pace claim would exceed the evidence.
