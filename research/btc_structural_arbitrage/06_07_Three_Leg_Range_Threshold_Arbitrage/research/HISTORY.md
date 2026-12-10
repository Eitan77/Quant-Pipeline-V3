# Research chronology and decision record

Date: 2026-12-10. Strategies #6 and #7, hourly BTC range and threshold. Other strategy families are out of scope.

1. Initial tape and partial historical L2 validation (71-hour preliminary report). Superseded for capacity estimates; preserved verbatim in original_reports/triangle_06_07_validation.md and complete history archive, including preliminary tape and episode CSVs.
2. Full available historical snapshots: 59 ZIPs, 1,023 expirations (Sep 225, Oct 723, Nov 75), 191,890,236 snapshot rows. Max age 250ms, zero additional delay, estimated taker fees, 1c minimum net per bundle, shared residual depth. Uncapped theoretical profit $3,734.84 / $57,038.80 / $3,266.51. September and November are incomplete coverage, not full calendar months; 51 corrupt members excluded. October Oct 28 17:00 incompatible grid excluded.
3. December incremental L2 first pass: 139 source ZIPs, 84 session-hour keys, 72 matched segments, 70 distinct matched UTC hours, 69.829 observed hours through Dec 10 03:00 UTC. 353,529,250 raw messages. $12,815.11 final-hour conditional profit, $12,815.28 after three wider-grid earlier windows. Clean segment sensitivity $10,927.19. All 70 covered distinct hours positive under the counterfactual complete-fill model.
4. Historical no-floor rerun: same 1,023 expirations, remove 1c threshold and allow any strictly positive after-fee net. Sep $3,994.60 (142 positive expirations), Oct $60,210.72 (720 positive), Nov $3,455.63 (73 positive); total $67,660.95. No quantity cap. 5.7% improvement. Memory failures on wider contracts resolved using disk-backed replay, with an exact reproduction check on one completed wide event. Original results and logs preserved.
5. December latency replay: original 139 ZIPs and new 29-ZIP increment, through Dec 10 21:00 UTC. 102 accounted session-hour keys, 86 matched segments, 84 distinct UTC hours, 83.828 observed hours, 427,848,980 raw messages in matched segments. 13 matched segments with gaps/truncation. Original final-hour $12,815.11 reproduced; new increment $4,249.37; combined zero-delay $17,064.48. Wider earlier windows not included in latency replay. Independent price-limited IOC, delayed arrivals, no rescue. See summary.csv for exact attempted, matched and excess quantities.
6. Execution research: batch submission is non-atomic and sequential. User proposed trimming excess (100/100/80 -> sell 20 of each excess leg) or filling the deficit. Adaptive rescue is the next research stage, not yet backtested.

## Comparable results and limitations

| Period | Conditional net, USD | Covered expirations/hours | 720-unit extrapolation |
|---|---:|---:|---:|
| Sep historical any-positive | 3994.60 | 225 expirations | 12782.72 |
| Oct historical any-positive | 60210.72 | 723 expirations | 59960.88 |
| Nov historical any-positive | 3455.63 | 75 expirations | 33174.05 |
| Dec original incremental | 12815.28 | 69.829 hours | ~132133 |
| Dec updated final-hour zero delay | 17064.48 | 83.828 hours | ~146570 |

Historical denominator counts expirations including long-lived contracts; December denominator is recorded duration. Historical snapshots and incremental feeds differ in granularity, freshness and matching rules. The extrapolations are not realized or verified full-month profits. Missing data may be nonrandom. The higher December rate cannot be attributed solely to market behavior. Historical fee overrides and actual settlements remain to be reconciled. No actual order placement, capital constraint, market impact or exchange-arrival measurements. Never interpret theoretical matched-bundle profits as actual strategy P&L or 100% observed win rate.

## Source history

Prior shared-path commits: 3c7b6a655aa36b8749226faec92f4281022db9e9 (preliminary); 4c7bef0a730739c2a6b11a823714a9330ece126e (full snapshots); 423e2dedcfb5e79b146c5648f42a6c18bcc3ca22 (daily correction); 140f47b26a0626d5276dbdafc334c984ca91e20b (December incremental); cd7c4d50f5b30d21e15aca214a6da3d1df537b23 (any-positive margin). Original files copied without modification. The full history archive preserves original run working-directory names.
