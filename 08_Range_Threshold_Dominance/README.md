# Strategy 08 — Range/threshold dominance

Research status: retain for execution validation; not production ready. This is the independent strategy #8 from the BTC structural-arbitrage master list.

## Trade
Buy hourly range NO plus an hourly threshold YES when the range lies wholly above the threshold, or range NO plus threshold NO when the range lies wholly below it. With identical settlement rules the pair pays at least $1 and sometimes $2. Take only positive after-fee minimum payouts; scan all compatible strikes, all profitable depth and repeated independent liquidity without arbitrary sizing or frequency caps.

## Latest uncapped snapshot replay (Dec 10 2026)
| Month | Overlap hours | Signals | 0ms profit | 10ms completed profit | 50ms completed profit | 100ms completed profit |
|---|---:|---:|---:|---:|---:|---:|
| Sep | 225 | 366 | 934.73 | 895.48 | 647.89 | 526.64 |
| Oct | 724 | 3122 | 29878.52 | 28322.05 | 20321.18 | 13802.81 |
| Nov | 75 | 194 | 1988.29 | 1719.19 | 1161.46 | 534.67 |

199,648,981 raw snapshots; 59 source archives; 3,682 positive signals; 26,721 simulated attempts. October peak gross unsettled cost $59,460.30, maximum order 29,806 bundles. Conditional profits exclude incomplete-hedge losses. At 50ms the conservative worst-case floors are -$3,560.12, -$107,931.32, -$7,161.57 respectively. These are modeled floors with no recovery, not expected or realized P&L. September/November coverage is incomplete. 52 malformed members, inferred strike boundaries, 250ms quote-freshness rule, greedy depth allocation, snapshot gaps and liquidity-consumption approximation limit interpretation. See monthly CSV for all eight latency settings.

## Next validation
Submit both legs concurrently; retain matched quantities; immediately sell unmatched quantities into actual available bids after acknowledgement, including depth, fees, slippage and liquidation latency. No atomic multi-leg fill assumed. Test every historical signal and December incremental L2 when threshold data is available. The hourly threshold December folder was empty when checked. Verify settlement metadata and fee overrides before any live trading. No live orders authorized.

## Source data
[Market Data Archive](https://drive.google.com/drive/folders/17GTc83kOgqdUay6F-brCZsFgnjVIt8AD). Raw multi-GB archives are external, not committed. The earlier capped sample report is historical context, superseded for opportunity sizing by the uncapped replay.
