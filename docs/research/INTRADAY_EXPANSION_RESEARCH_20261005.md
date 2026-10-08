# New intraday expansion: saved candidates and restart

Run: `D:/AlgoResearch/Quant-Pipeline-V3/runs/intraday_expansion_shared_20261002`.
Discovery: 2025-05-01 through 2026-04-30; later periods remain sealed.

## Recovery short: retain for later

Frozen rule: post_shock_recovery_1m and impact_tod_tail_1m ranks each in [0.6,0.8), with prevol_tod_tail_30m rank >=0.9. Short, 30-minute hold, one position, causal prior-20-session liquidity ranking, no symbol whitelist.

Full quote replay: 227 attempts, 104 symbols, 144 sessions. At 100 ms, original-close +2 bp limits yield +16.44% additive return, 9/12 positive months and -5.34% additive drawdown. All seven limit settings and 25/100/250 ms scenarios remain positive. Immediate quote crossing with 2 bp additional adverse stress per side yields +9.70% additive return, 8/12 positive months. Removing five largest contributors without replacement leaves +4.84% additive. These are discovery-selected model results before additional fees/borrow, not independently validated returns. Frequency is insufficient for the user's preferred primary strategy.

Evidence and exact execution contract: `research/intraday_20261005/FOLLOWUP_RESEARCH.md`, `frontier/BROAD_RECOVERY_FROZEN_CONTRACT.json`, `frontier/BROAD_RECOVERY_BREADTH.json` under the run above.

## Leads deprioritized

Original ~12 bp VWAP anomaly is opening dominated and fails broader executable-quote tests. Extreme shock specialist drops from a promising sample to only 0.864 bp per attempt across 2,601 attempts and loses at larger price offsets. The +50.97% shared-capital model depends on 31 discovery-selected absorption identities: preserve as exploratory specialist research, not a broad primary strategy.

## Current restart mandate

Seek more frequent, consistent market-structure alpha rather than broad-market trend exposure. Start with the completed new run, compare raw, beta-residual and factor-residual targets, and favor broad neighboring quantile regions without ticker selection. Residual targets diagnose exposure; they are not executable hedged P&L. Quote evidence and finite capital still decide profitability. No one-minute entry delay: primary 100 ms, sensitivity 25/250 ms. Preserve the seven per-side price settings -1,0,1,2,3,4,5 and account for misses and forced exits.

If materially distinct existing mechanisms are exhausted, document missing observables and propose a new-feature pipeline run. Do not enlarge the parameter search indefinitely or launch a replacement pipeline before specifying its additions.

## Restart outcome

Completed the bounded higher-frequency restart: 9,060 broad neighboring regions, 373,117 cross-basis cells, five distinct allocated rules, initial quote probes and expanded 144-attempt checks of both promising samples. Network-follow short and residual/trade-count long both fail all seven expanded limit settings. The latter supports 28.13 one-position trades/day and 11 gross-positive months, but expanded quotes give -1.85 bp per attempt at +2 limits and -4.65 bp on immediate crossing before extra stress. No stronger executable candidate was established; no rescue filters were added.

Detailed report: `research/intraday_20261005/structure_restart/REPORT.md` under the same run. The research is bounded and does not claim every imaginable variant was simulated. [Proposed next feature scope](MARKET_STRUCTURE_NEXT_FEATURES_20261005.md) adds actual bid/ask and trade observables. Current selected quote caches are not continuous feature-history coverage; no replacement pipeline has been launched.

## Broad completion outcome

Closed the follow-up census across all 422 ordinary feature/pair families and 669,578 populated raw conditional cells, with residual bases. Compared 1,418 supported ranking/entry/exit schedules, probed 42 quote cohorts and expanded 13 positive families over 1,867 sampled attempts. No convincing new broad primary strategy survived. The final opening-shock fresh-entry short looked strong in its sample, but the unchanged full 900-attempt, 191-symbol schedule returned -0.864 bp per attempt at +2 bp limits/100 ms (6/12 positive months); zero-offset edge was only +0.542 bp (5/12 months). All +1 through +5 settings lost. It is dropped without rescue tuning. This closes the bounded campaign, not every imaginable strategy.

Full evidence: `research/intraday_20261005/broad_completion/REPORT.md` under the run above. Next work is the [actual quote/trade feature plan](MARKET_STRUCTURE_NEXT_FEATURES_20261005.md); selected endpoint caches cannot provide continuous feature history. Later periods remain sealed; no replacement run launched.
