# BTC structural arbitrage #6 / #7 — range-threshold replication

**Status (2026-12-10): conditional economic edge validated; execution remains unvalidated. No live deployment.** This folder consolidates research for both complementary directions of the same three-leg identity, R = A − B, where R is a range and A/B are nested lower/upper threshold indicators. #6 buys R YES, A NO, B YES (payout $1); #7 buys R NO, A YES, B NO (payout $2). Exact identity requires matching settlement, boundaries and complete quantities. See the original reports for assumptions.

## Start here

- [Research history and latest results](research/HISTORY.md)
- [Execution and batch-order rescue research](research/EXECUTION_RESCUE.md)
- [Reproduction and artifact inventory](REPRODUCTION.md)
- [Historical no-floor results](results/triangle_any/monthly.csv)
- [December latency results](results/dec_latency/summary.csv)
- [Complete preserved research archive](archive/BTC_triangle_06_07_complete_history.zip) (119 files, SHA-256 21369761382b449722abf783336e6b72ed31623ff77856066ffb53edbb8948df)
- [Original reports](research/original_reports/)

Source code is grouped by research stage under code/, run journals under logs/, and CSV/JSONL outputs under results/. Large historical outputs and preliminary tape/episode files are preserved in the archive, not duplicated in the browsable tree. The original shared-directory reports have been retained in place; no unrelated strategy files were moved. Raw market data is stored in Drive, not committed. No new replay or execution test was performed as part of this consolidation.
