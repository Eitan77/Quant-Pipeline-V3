# Batch execution and adaptive rescue — research and proposed next experiment

## Evidence already measured

The December latency replay models parallel independent IOC limit orders, not actual exchange batch processing, with each order arriving after a fixed receive-time delay. All results below are matched-bundle profit only, except the last column, which sums each order's individual minimum outcome P&L (not the portfolio's realized loss or exact worst case).

| Delay ms | Matched profit USD | Complete attempts | Requested bundles matched | Sum per-order minimum P&L USD |
|---:|---:|---:|---:|---:|
| 0 | 17064.48 | 100% | 100% | 17064.48 |
| 10 | 12583.07 | 30.07% | 54.26% | -271090.58 |
| 25 | 7368.35 | 16.01% | 36.24% | -333609.91 |
| 50 | 4432.68 | 9.75% | 24.98% | -333385.90 |
| 100 | 2569.05 | 6.58% | 17.81% | -299502.96 |
| 250 | 623.77 | 2.26% | 6.51% | -249088.15 |

10ms: 1,083,086 unmatched contracts; $12,583.07 matched profit; 1.16c average incremental net loss per excess contract would erase that profit. This is a break-even sensitivity, not a measured rescue cost. The original December baseline mean edge was ~1.09c/bundle.

## API and industry practice (2026-12-10)

Kalshi [Batch Create Orders V2](https://docs.kalshi.com/api-reference/orders/batch-create-orders-v2.md) processes individual orders in request order; the batch is explicitly non-atomic. A successful HTTP response does not establish three-leg execution. See [Create Order V2](https://docs.kalshi.com/api-reference/orders/create-order-v2.md), [official documentation index](https://docs.kalshi.com/llms.txt), [rate limits](https://docs.kalshi.com/getting_started/rate_limits.md), [fee rounding](https://docs.kalshi.com/getting_started/fee_rounding.md), and [order direction](https://docs.kalshi.com/getting_started/order_direction.md). Confirm current IOC/FOK, reduce-only, per-leg fill reporting, private fill notifications, FIX access and rate-limit semantics before implementation. Individual FOK does not imply cross-market atomicity. Batch may reduce transport overhead but serial exchange processing still matters. Reserve write capacity for rescue. Use authoritative fill events with unique client IDs and idempotent reconciliation rather than infer fills from public depth.

Trading Technologies [Autospreader execution](https://library.tradingtechnologies.com/trade/spread-trading/autospreader/description-autospreader/spread-configuration-order-execution/) and [reference](https://library.tradingtechnologies.com/trade/spread-trading/autospreader/reference-autospreader/autospreader-reference/) document automated hedge orders, adjustments for partial fills and configurable pay-up ticks. These are industry analogues, not evidence Kalshi supports an atomic spread order.

## Proposed rescue algorithm (not yet backtested)

For confirmed fills f1,f2,f3, retain or target equal quantities q. Example 100/100/80: sell 20 from first two legs, buy 20 of the third, or mix. Optimize over feasible integer target quantities using executable bid/ask depth plus all incremental fees. For each q evaluate cash from sales minus cash from buys, plus fixed payout S*q, minus already incurred entry costs. Maximize conditional terminal value subject to equalized exposures; if depth unavailable, explicitly record residual state/payoff risk. Include all original costs, bid/ask spread, adverse price movement, entry/exit fee rounding, rescue order failures and time until next attempt. Never assume rescue sells are filled or use future book state in decision making. Confirm reduce-only behavior and portfolio netting; account for already held opposing positions. Avoid unbounded retry or accidental overfill.

Compare: batch IOC with serialized intra-batch arrival; parallel IOC; least-liquid leg first; individual FOK; liquidity-aware sizing; mixed rescue buy/sell; immediate unwind fallback. No arbitrary size or margin restriction in ideal capacity baseline. In real execution, test a pre-trade expected rescue cost/risk budget and adaptive quantity; do not assume a zero edge buffer is optimal.

Replay all available December L2 with independent entry, confirmation and rescue delay; use price-limited IOC against causal observed and residual depth; reserve depth across all active portfolios. Model gaps, resync, confirmation ordering, stale book and rate-limit effects. Recompute positions after every fill, not merely order acknowledgement. Use actual settlements or a portfolio-level minimum payout over feasible states for residual exposure, not sum incompatible independent worst cases. Report total net P&L after entry and rescue fees, realized/settlement P&L, drawdown, profit by date/hour, exposure duration and magnitude, rescue success, worst residual loss, turnover, collateral, and sensitivity to latency/size. Separate ideal hedged profit from real simulated P&L. Verify exact settlement identity and market-specific fees before live or demo execution. No live trading or infrastructure changes authorized by the archival task.
