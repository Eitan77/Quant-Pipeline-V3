> Follow-up: the separate intraday runtime has been consolidated into shared production execution. See [integration and verification](INTRADAY_EXPANSION.md). Findings below are the original audit snapshot, not a claim that every unrelated finding was repaired.

# Project audit — 2026-10-01

## Scope and conclusion

Reviewed the current working tree at Git base `78a2df0`, including existing uncommitted HF execution changes. This is a code and bounded-test audit, not a new pipeline run or a certification of every formula and historical output. No production source was modified, no pipeline was launched or stopped, and no sealed-period data was queried.

The most consequential findings concern cache integrity, run ownership, and HF resume validation. These can allow stale evidence to be reused or make operational status misleading. Performance work should follow those fixes.

Evidence labels below distinguish **reproduced** behavior from **code-confirmed** weaknesses whose occurrence in existing production artifacts has not been established. P1 means fix before relying on the affected operation; P2 means an important reliability/performance improvement; P3 means documentation cleanup. Proposed fixes are not implemented by this review.

## 1. Shared cache restoration can accept stale destination files

**P1 · Reproduced.** `src/quant_pipeline/production/cache_keys.py:29–67`; caller `production/legacy_core.py:63–71`.

`_link_tree()` skips existing destination files. `restore()` returns success from the cache manifest without validating those files or even requiring every stage artifact to exist. The caller then marks the stage complete. A temporary-directory probe published a cache containing `correct`, restored over a destination containing `stale`, and received a successful result while the destination still contained `stale`.

**Impact:** a partial or incompatible run directory can be blessed as a valid cache hit. Missing cached artifacts can also become delayed downstream failures. Hard links additionally allow an in-place write in a run directory to modify shared cache contents.

**Solution:** publish an artifact inventory with checksums, schema/shape and row identity where applicable. Validate both the cached source and any existing destination. Reject or atomically replace mismatches; mark the stage complete only after reconciliation. Require atomic replacement for all writes to linked artifacts, or use copies where immutability cannot be guaranteed.

**Focused check:** stale, missing, and truncated artifacts must never produce a successful cache hit; writing a restored artifact must not alter another run's cache.

## 2. A rejected second launch overwrites the active run's status

**P1 · Reproduced.** `src/quant_pipeline/app.py:55–74`; `telemetry/telemetry.py:8–22`; `production/research_jobs.py:91–118`.

The numerical-owner lock is inside a `try` whose exception handler writes failure telemetry into the requested run directory. If another owner holds the lock, the rejected process writes `stage=failed`, its own PID and an error into that same run's `STATUS.json`. A temporary-directory probe held the lock, attempted another launch, and observed an existing `hf:scan` status become `failed`.

**Impact:** the running job can appear failed even though it is still computing. Its owner and progress are replaced until its next heartbeat. Request-file creation also occurs before ownership is acquired.

**Solution:** acquire ownership before modifying run-owned files; handle lock contention separately by returning a busy error to the caller. Only the owner may write the run's telemetry. Keep rejection diagnostics outside the active run status.

**Focused check:** a rejected second launch leaves the existing request, status, and event stream unchanged.

## 3. HF surface resume trusts file existence instead of committed contents

**P1 · Code-confirmed.** `src/quant_pipeline/production/hf_execution.py:349–355, 401–416`.

A surface counts as complete when four paths exist. The resume loop does not parse its checkpoint, compare its task, validate Parquet metadata or verify content signatures. The final gate checks only the total row count across candidate-summary partitions. Unlike validating each task's keys, a global count cannot detect duplicate/missing cells that offset each other, incorrect values, or corruption confined to the detailed/event-path files.

**Solution:** record task identity, run/source identity, schema, row counts and checksums in the checkpoint after all outputs commit. Validate those records on resume. Reconcile unique `(surface, target, cell)` keys and the required companion outputs before publishing completion. Keep startup validation incremental using immutable manifests.

**Focused check:** corrupt a checkpoint or companion file, or substitute a same-row-count summary; resume must reject or recompute that task.

## 4. Repaired HF scans depend on mutable parent results that are not sealed into the successor

**P1 · Code-confirmed.** `src/quant_pipeline/production/hf_execution.py:290–299, 337–341`; `hf_intraday/repair.py:25–35`.

For unaffected features, scanning reads non-factor target results directly from `hf_repair.source_run`. It checks that the parent's checkpoint task matches, but does not bind the reused result file to a checksum or approved scan implementation. Parent build validation covers build artifacts, not these scan outputs. A successor with an already complete build takes the reuse path without rerunning the repair's parent-build validation.

**Impact:** changing a parent scan file can change newly generated successor surfaces while previously committed successor surfaces remain unchanged. This is a provenance gap, not evidence that existing parent results have been altered.

**Solution:** seal an explicit reuse manifest containing approved parent implementation/source identities and checksums for each reused scan artifact. Validate it on every resume, and copy or otherwise preserve immutable approved inputs. Recompute any result whose compatibility cannot be demonstrated.

## 5. HF execution does not consistently honor configured resource limits

**P2 · Reproduced configuration mismatch; code-confirmed execution behavior.** `src/quant_pipeline/production/resource_policy.py:10–33`; `production/hf_execution.py:35, 53, 66–69, 363–380`; `configs/machines/hf_local.yaml`.

The machine configuration declares `resource_budget.reserve_ram_gb` and `resource_budget.vram_soft_limit_gb`, while `ResourcePolicy` reads separate top-level `host_reserve_gb` and `gpu_working_ceiling_gb`. A probe requesting 17 GiB host reserve and 2 GiB VRAM limit through the nested settings still produced 6 and 9.5 GiB in `ResourcePolicy`. The legacy adapter separately reads the nested host reserve, so paths disagree. HF target residency also uses a hard-coded 8 GiB cap and physical free VRAM rather than the declared soft limit. HF SQL thread settings use CPU count rather than `duckdb_threads`.

**Solution:** normalize machine settings once into a validated resource policy; have all executors use it. Apply one combined VRAM budget to resident targets, accumulators, metadata and streaming buffers. Respect explicitly configured SQL thread limits.

**Focused check:** nondefault resource settings reach both legacy and HF execution, including residency and per-worker admission.

## 6. Insufficient memory still admits at least one HF worker

**P2 · Reproduced GPU admission edge case.** `src/quant_pipeline/production/hf_execution.py:321–329, 363–375`; `production/resource_policy.py:30–33`.

GPU capacity uses `max(1, ...)`, even when free memory is below the reserve or below one worker's requirement. A probe with 100 MiB free, a 350 MiB worker and the default 512 MiB reserve still admitted one worker. Host admission and DuckDB budgeting similarly force positive minimums.

**Impact:** the admission check permits work it has already calculated cannot fit. A worker failure propagates out of the HF executor; this path does not use the legacy stage's resource-recovery wrapper.

**Solution:** allow zero capacity and return a clear blocked-memory result, or reduce residency/chunk size/state tiling until one worker actually fits. Catch resource failures specifically and preserve committed progress; do not retry logic errors as memory errors.

**Focused check:** below-reserve memory produces a safe blocked/reduced-work outcome rather than allocation attempts.

## 7. HF resume stages large inputs even when all surfaces are already complete

**P2 · Code-confirmed inefficiency.** `src/quant_pipeline/production/hf_execution.py:336–355`.

The executor prepares the database, loads resident target columns and builds grouping/previous-row metadata before discovering which tasks remain. A completed run can therefore scan and transfer substantial input data just to discover there is no numerical work. The same overhead applies when only a few surfaces remain.

**Solution:** validate checkpoints and determine pending work first. For a fully committed run, perform publication reconciliation directly. Otherwise stage only the target/group dependencies required by pending tasks.

**Focused check:** resuming a complete fixture never calls target staging or grouping construction.

## 8. HF distribution work repeatedly scans the same observations

**P2 · Code-confirmed inefficiency; no new production speed claim.** `src/quant_pipeline/production/hf_execution.py:99–104, 114, 134–136, 198–208, 310–315`.

Each GPU surface builds a full host state vector, then scans active rows again for moments. Exact medians issue additional grouped SQL scans per target batch, recomputing the state expression. This repeats across ordinary resolutions and tail surfaces. Shared CUDA moments accelerate only part of this path; GPU residency alone does not remove CPU scans and exact-median work.

**Solution:** instrument per-surface state construction, SQL, transfer, kernel, median and publication time. Benchmark bounded reuse of feature/rank input blocks or active row indexes across compatible surfaces. Keep exact medians and the full requested task plan; avoid introducing an unbounded intermediate table that increases memory or I/O.

**Validation:** compare durable committed surfaces per hour on representative dense and tail tasks, including staging and memory pressure. Kernel-only timings are insufficient.

## 9. Partial HF builds replay completed causal history on resume

**P2 · Code-confirmed inefficiency.** `src/quant_pipeline/hf_intraday/runner.py:158–191`; `hf_intraday/repair.py:89–118`; `hf_intraday/engine.py:53–85`.

The complete-build fast path is useful, but an interrupted build still starts an engine and replays history. In the normal path `engine.build()` happens before checking whether that discovery day's outputs already exist. The repair path likewise recomputes before checking the day marker. History memmaps are temporary state, not a general validated resume checkpoint.

**Solution:** checkpoint the complete causal engine state at bounded session intervals: rolling feature history, model returns, market history, liquidity history, prior close, security axis and implementation/source identity. Resume from the latest valid state before the unfinished session. Retain deterministic replay as a fallback.

**Focused check:** interrupt a small multi-session fixture, resume it and compare every output against an uninterrupted build while counting avoided builds.

## 10. The targeted repair requires undocumented, run-specific bootstrap state

**P2 · Code-confirmed reproducibility gap.** `src/quant_pipeline/hf_intraday/repair.py:70–87`; `scratch/hf_prepare_targeted.py:10–35`.

`run_repair()` requires `repair_seed.json` in the new run directory, but normal `run` initialization does not create it. A scratch script creates the file using particular run names, 81 completed sessions and a fixed last-session date. The research YAML alone is therefore insufficient to recreate this repair in a clean owned run directory.

**Solution:** move seed preparation into a supported, validated command or explicit pipeline stage. Derive its session boundary and file inventory from committed state, record all dependencies, and fail preflight with actionable missing-seed diagnostics before expensive work.

**Focused check:** a clean repair run is either reproducibly initialized through the supported interface or rejected during preflight with the exact missing dependency.

## 11. HF scanner discards stable security IDs and groups by ticker

**P2 · Code-confirmed identity weakness; affected production names not measured.** `src/quant_pipeline/hf_intraday/runner.py:34–39, 192–199`; `production/hf_execution.py:30, 83–94, 233–240`.

HF build outputs carry `security_id`, and the universe loader explicitly acknowledges ticker changes. Prepared scanner inputs omit that ID. Groups, episode partitions and unique-name counts instead use `symbol`. A ticker change splits one security's specialist history and can inflate aggregate unique-name counts; reuse of a ticker by different securities can merge distinct histories.

**Solution:** retain `security_id` throughout execution, use it for security-level groups and uniqueness, and attach session-appropriate ticker labels separately. Keep ticker-level summaries only as explicitly named optional views.

**Focused check:** one security changing symbols remains one security; two securities sharing a historical symbol remain separate.

## 12. Source identity is broad but weaker than a content identity

**P2 · Code-confirmed provenance/performance tradeoff.** `src/quant_pipeline/data/source_manifest.py:12–29`; `hf_intraday/runner.py:118–121`.

The external source manifest recursively inventories every Parquet file under `data_root`, hashing relative path, size and modification time rather than file contents. Reference Parquets receive content hashes, but external data do not. Unrelated data additions invalidate a run; conversely, equal-size edits with restored timestamps evade this identity. The source catalog definition itself is not included in this manifest.

**Solution:** use immutable, ingestion-time content manifests scoped to the actual source tables and governed snapshot/warmup window, and fingerprint the catalog/view definitions used to resolve them. Reuse stored content hashes rather than rehashing the entire lake on every resume.

**Focused check:** an unrelated dataset addition leaves the snapshot identity unchanged; a referenced data or view-definition change invalidates reuse.

## 13. HF results are not discoverable through the standard research interface

**P2 · Code-confirmed integration gap.** `src/quant_pipeline/hf_intraday/runner.py:95–105`; `production/hf_execution.py:350–352, 401–406`; `production/research_service.py:28–64, 136–149`.

HF publishes its own partitioned result layout and completion marker. `ResearchService.describe()` expects `evidence/reader.json` and `evidence/catalog.json`, so it reports this layout as unavailable/legacy-summary-only; `query()` requires the standard reader. Sharing the execution kernel does not make the HF output interoperable with the standard research API.

**Solution:** add a bounded HF result adapter with accurate table/coverage descriptions and key-filtered queries, or publish an explicitly supported common catalog. Do not fabricate standard reader metadata for incompatible arrays. Document which operations are available for each layout.

**Focused check:** describe and a single-cell query on an HF fixture return correct coverage and committed results without reading the full dataset.

## 14. Operations documentation names different active runs

**P3 · Code/document-confirmed.** `docs/CODEX_OPERATION_MANUAL.md:3–8` versus `README.md:5–9` and `docs/HF_INTRADAY_RUN_ALL.md:3–5`.

The operation manual names `hf_intraday_run_all_20261001_coveragefix` as active; the README and HF guide name `hf_intraday_run_all_20261001_targetedfix`, and the HF guide says the full rebuild is stopped. These are conflicting instructions, not a live-process status determination.

**Solution:** keep one authoritative active-run record with request path, machine path and supersession state, and link operational documentation to it. Correct the stale manual reference.

## Recommended order

1. Fix cache restoration and ownership/status handling (#1–2).
2. Seal and validate HF resume/reuse artifacts (#3–4).
3. Normalize resource budgets and safe admission (#5–6).
4. Fix security identity and repair reproducibility (#10–11).
5. Measure and reduce redundant staging/scanning/replay (#7–9).
6. Strengthen source manifests, expose HF research results, and reconcile documentation (#12–14).

Use a new run identity for numerical changes. Preserve existing artifacts until compatibility has been established. These findings do not by themselves prove that completed historical results are wrong.

## Validation record

Four isolated temporary-directory/mocked-resource probes reproduced findings #1, #2, #5 and #6. They did not access production data or modify live run files.

Command:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/unit/test_production_repair.py tests/unit/test_reliability.py tests/integration/test_research_publication.py tests/unit/test_hf_execution.py -k 'not cuda'
```

Result: **18 passed, 1 failed, 1 deselected**, in 92.21 seconds. The CPU HF exact-reference comparison passed. The publication integration test failed at `ResearchService.query()` because `ResourcePolicy.state_budget('cpu')` raised `MemoryError: Insufficient live host/GPU headroom for a subgroup tile` (`production/resource_policy.py:23`). This is an observed resource-gate failure on the current host, not evidence of incorrect publication math. The rest of that integration scenario was not reached. Its tiny fixture currently depends on live host memory; mock available memory for deterministic functional coverage and test admission separately. No repeat run was launched under the same memory pressure.

The review also checked existing safeguards: the discovery envelope and sealed-access rejection, finite-coverage gate before HF scanning, exact-minute missing-bar handling, and completion publication after HF row-count reconciliation. Those safeguards exist; the findings above concern gaps around them.

Limitations: no full-suite run, no full-year data scan, no new throughput benchmark, and no exhaustive review of every historical script under `tools/` or `scratch/`. GPU numerical parity was not exercised in this audit.
