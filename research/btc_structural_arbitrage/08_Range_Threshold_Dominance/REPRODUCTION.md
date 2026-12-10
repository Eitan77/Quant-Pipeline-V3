# Reproduction

Install Python, numpy, numba and orjson. Original historical and incremental source archives are external, not committed. Historical scanners use /mnt/data and source ZIP glob patterns. Preserve paths or adapt them explicitly.

1. For complete historical intermediates and ledgers, reconstruct the archive using archive/README.md and extract into /mnt/data (or adjust script paths). The corrected tape JSONL supplies inferred widths. The helper reconstruct_width_metadata.py can derive inferred widths independently; neither establishes true settlement metadata.
2. Historical tape scanner: code/arb8_scan_final.py. Capped L2 sample: code/arb8_l2_final.py. Historical uncapped: code/arb8_uncapped.py, then code/arb8_uncapped_aggregate.py. Aggregate expects all 1,024 overlapping expiry outputs.
3. December: code/arb8_dec_replay.py and code/arb8_dec_batch.py. Use raw archive members and valid checkpoints; raw members can be split across ZIPs. Original batch script is an experimental partial-run runner, not a validated full-period continuous replay. It may overwrite output; preserve original files. Completed T19/T20 JSON diagnostics and CSVs are in results/dec_incremental_partial/.
4. All amounts in raw internal outputs ending in units are 1/10000 USD; final CSVs include explicit cents/USD columns. Read the research report and incremental README before interpreting results. Profit on fully completed trades is not net strategy profit. No full immediate liquidation or exchange-clock replay completed.

No live orders were placed. No source market-data archives are bundled.
