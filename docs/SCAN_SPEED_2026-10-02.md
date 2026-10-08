# Live scan throughput — 2026-10-02

Read-only measurement from committed coverage progress; no benchmark interrupted the run.

## Current fresh-work window

09:27:46–10:06:48 Pacific: 60 coverage tasks in 39.04 minutes. The matching coverage-plan range contains 3,072 fresh surface-target evaluations and 0 reused surface-target evaluations, counting all-group tasks once (security/month tasks are included in elapsed time).

Normalized rate: **2.54 complete-31-target surface equivalents/minute**, or **23.6 seconds/equivalent**. This is an accounting normalization; these are target-slab commits, not necessarily that many complete individual surfaces.

## Wider context

Last roughly 61.5 minutes: 3.69 surface equivalents/minute including reuse, 2.31 fresh equivalents/minute. Whole scan: 16.17 equivalents/minute over 278.9 minutes, dominated by reused distributions. Retired run's final 60.18 active minutes: 906 full surfaces, 15.06 surfaces/minute. These workload mixes differ, so this does not establish a matched-work speedup. Current fresh-work throughput does not support describing the new run as faster.

Sources: this run's events.jsonl, evidence/coverage_plan.jsonl, evidence/reader.json, build_reuse.json and evidence/coverage_resource_metrics.json; retired targetedfix run's events.jsonl. Backend: fused_streaming; resident_input_bytes=0. Remaining at measurement: 1,140/4,040 coverage tasks. Task duration varies; do not extrapolate the reuse-heavy overall average into an ETA.
