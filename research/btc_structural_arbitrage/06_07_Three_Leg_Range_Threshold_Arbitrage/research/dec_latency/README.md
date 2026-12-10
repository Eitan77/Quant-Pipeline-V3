# December three-leg arbitrage latency replay (#6/#7)

Full original 139-ZIP Drive inventory plus new 29-ZIP Dec 10 increment, final-hour trading windows. 102 session-hour keys accounted for, 86 matched segments / 84 distinct matched UTC hours / 83.828 observed hours; 16 without matching metadata. 427,848,980 raw messages in matched segments. 13 matched segments with gaps or gzip errors. Original final-hour zero-delay $12,815.11 exactly reproduced; new increment $4,249.37; combined $17,064.48. Original wider-grid earlier trading windows (previously added $0.17 at zero delay) not included in this latency run. Cutoff Dec 10 21:00 UTC. No intentional sampling.

| Delay ms | Matched profit USD | Complete attempts | Matched requested bundles | Sum per-order minimum P&L USD |
|---:|---:|---:|---:|---:|
| 0 | 17064.48 | 100% | 100% | 17064.48 |
| 10 | 12583.07 | 30.07% | 54.26% | -271090.58 |
| 25 | 7368.35 | 16.01% | 36.24% | -333609.91 |
| 50 | 4432.68 | 9.75% | 24.98% | -333385.90 |
| 100 | 2569.05 | 6.58% | 17.81% | -299502.96 |
| 250 | 623.77 | 2.26% | 6.51% | -249088.15 |

Method: parallel independent IOC price-limited clips, fixed delay from local recorded detection, arrival on reconstructed book, distinct residual ledgers for each delay, one outstanding order per triangle/delay, no arbitrary size cap or margin beyond positive after fees. Whole contracts and fee rounding per leg/slice. Matched profit estimates proportional cost allocation to minimum filled leg quantity, not actual realized P&L. Excess legs remain open, no rescue or liquidation tested, actual settlement not reconciled. Sum of independent per-order worst-case payouts minus cost is a conservative lower bound, not realized loss or portfolio-level exact worst case; states may be mutually incompatible. No capital constraints, market impact, actual exchange acknowledgement or measured network latency. Receive-time simulated delay does not establish true exchange-arrival time. Reconnect/gap resync may reset consumed depth. Conditional results, not a live trading forecast. Original final-hour results and new increment are separated in summary.csv. All input bytes from Drive; files not bundled. Compile replay.cpp with g++ -O3 -std=c++17 replay.cpp -lz -ljson-c -o replay; scan.py expects original member manifests and ZIP files in /mnt/data; new increment member list derived from ZIP central directories.
