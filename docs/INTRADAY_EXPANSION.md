# Intraday expansion through shared production CUDA

The `intraday_expansion` feature pack contains the preserved 117 features, 31 targets, 305 numbered pairs, and exact tail contract (6,210 surfaces). Its calculator produces causal session inputs. `V3ProductionRunner`, the standard coverage planner, and the original fused CUDA accumulator perform the scan. Exact medians and episode statistics are a consumer of the same committed tasks; they do not schedule a second scan engine.

## Configuration

Use `configs/research/intraday_expansion.yaml` and `configs/machines/intraday_local.yaml`. A new selection needs a new run name, not modified numerical source. Optional request fields:

```yaml
feature_selection:
  ids: [ret_tod_tail_1m, body_share_1m]
target_selection:
  ids: [fwd_raw_1m, fwd_raw_2m]
singles: [ret_tod_tail_1m, body_share_1m]
pairs:
  - {id: 1, a: ret_tod_tail_1m, b: body_share_1m}
tails:
  features: [ret_tod_tail_1m]
  fractions: [0.01]
  resolutions: [5, 10]
```

Omitted selections use the full declared pack. An empty singles/pairs list disables that family. Pair orientation and numbered duplicates are preserved. Available groupings are all, stable security identity, and month. Counts and FP64 moments use CUDA; distribution medians remain bounded DuckDB work. A large input set streams through the fused kernel when it cannot fit in GPU memory.

## Reuse and storage

Run `intraday_expansion_shared_20261002` reuses 251 completed sessions (45,404,726 observations) from `hf_intraday_run_all_20261001_targetedfix`. The reuse receipt at `D:/AlgoResearch/Quant-Pipeline-V3/reuse/intraday_expansion_20261002.json` records identical calculator-method ASTs, identical math/specification files, source identity, artifact signatures, and hashes for 4,328 completed distribution surfaces. Build artifacts are hard-linked without modification. Distributions reuse existing statistics and recalculate ticker-change grouping for FI/FISV and MMC/MRSH. Every reused global moment is checked against the shared executor.

The original run is historical and must not be resumed with the removed runner. Its artifacts remain intact. The new run has its own numerical identity and coverage checkpoints. Previously completed surface counts are not presented as completed new coverage.

Packed inputs remain regular files inside the run on D, as required by the verified reader's artifact-root guard. Derived distribution task folders are split across D and C using directory junctions: three out of every five all-group tasks use `C:/Users/decla/QuantPipelineV3Cache/intraday_expansion_shared_20261002/distributions`. The run records all junction targets in `evidence/distribution_placement.json`. Preserve both locations. This is storage placement only; numerical code and the stored request remain unchanged. The machine profile reserves 8 GiB and bounds the recomputable moment cache to 2 GiB.

Initial startup caught an inaccessible Windows Store AppData path, then the reader correctly rejected an input junction outside the artifact root. Both failures occurred before scan results were committed. Inputs were relocated and verified against every committed hash before resuming the unchanged run.

## Launch, resume and observe

```powershell
.\.venv\Scripts\python -m quant_pipeline pack-preflight --request configs\research\intraday_expansion.yaml --machine configs\machines\intraday_local.yaml
.\.venv\Scripts\python -m quant_pipeline run --request configs\research\intraday_expansion.yaml --machine configs\machines\intraday_local.yaml
.\.venv\Scripts\python -m quant_pipeline resume --run-id intraday_expansion_shared_20261002 --machine configs\machines\intraday_local.yaml
```

The run root contains `STATUS.json`, `events.jsonl`, `build_complete.json`, and `evidence/coverage_status.json`. Resource/backend evidence is in `evidence/coverage_resource_metrics.json`. Supplemental results are committed beneath `evidence/distributions`; the optional `reuse_status.json` counts reused/computed surface-target batches, not unique surfaces. Completion requires `EVIDENCE_COMPLETE.json` with status complete and mandatory coverage complete. Never infer completion from process exit alone.

Discovery stays within 2025-05-01 through 2026-04-30; later periods remain sealed. This is analysis-data generation, not an execution or portfolio backtest.

## Review

Focused validation covered CPU/CUDA agreement, actual fused-kernel invocation, request-only selection changes, exact lazy tail masks, stored-input reuse, interrupted-output recovery, ticker changes within and across months, and the existing smoke path. Independent formula tests were also passed before the final plumbing changes. The retired HF runtime and one-off activation/backup Python scripts were archived outside the repository before removal.
