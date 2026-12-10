# Kalshi BTC Structural Arbitrage

Research specification and initial findings — December 10, 2026

Repository: `Eitan77/Quant-Pipeline-V3`  
Research branch: `research/btc-structural-arbitrage`

## 1. Objective

Discover non-directional, structurally justified BTC trading opportunities with near-100% completed-portfolio win rates, meaningful frequency, strong profit-to-drawdown ratios, and realistic scalability. Prioritize payoff guarantees, overlooked contract combinations, and execution techniques that do not require winning every speed race. Avoid conventional market making and blind directional bets.

A mathematical arbitrage is not an execution guarantee. A trade is locked only after all required legs have filled at acceptable prices, with compatible settlement rules and fees accounted for.

## 2. Market universe and data

| Series | Market |
|---|---|
| KXBTC15M | 15-minute Up/Down |
| KXBTC | Hourly price ranges |
| KXBTCD | Hourly threshold binaries |

Historical data is in the [Market Data Archive](https://drive.google.com/drive/folders/17GTc83kOgqdUay6F-brCZsFgnjVIt8AD).

Reported data coverage (not independently audited in full):

| Series / data | September | October | November |
|---|---:|---:|---:|
| KXBTC15M trades | 100% | 100% | 100% |
| KXBTC15M Predexon L2 | 99.8% | 100% | 100% |
| KXBTC trades | 100% | 100% | 100% |
| KXBTC Predexon L2 | 100% | 100% | 42.8% |
| KXBTCD trades | 100% | 100% | 100% |
| KXBTCD Predexon L2 | 41.4% | 100% | 19.1% |

Use October for discovery, September and November for frozen-parameter validation, and December incremental L2 for execution validation. Do not tune on the holdout months. Record missing coverage explicitly, especially when comparing strategies across months.

## 3. Payoff notation and settlement prerequisites

Let `S` be the contract's official settlement value. Let `Y(E)` pay $1 if event `E` occurs and $0 otherwise; `N(E) = 1 - Y(E)`. Define `T(K)` as the threshold event at strike `K`, and `R(L,U)` as a bounded range event.

The examples below use `T(K) = {S >= K}` and `R(L,U) = {L <= S < U}` for clarity. Actual historical rules may use strict inequalities, rounding or different boundary definitions. Verify exact benchmark, observation window, expiration, threshold, tie treatment, rounding, and exceptional settlement rules for every instrument before forming a hedge. Shared BTC exposure alone is insufficient. Crypto contracts can use a 60-second CF Benchmarks average, but equivalence must be verified per market, particularly the 15-minute contract versus hourly contracts.

Let `C` be total acquisition cost including fees and any execution buffer. For a portfolio with minimum settlement payout `G`, the guaranteed net payoff after full execution is `G - C`. Require `C < G`.

## 4. Twelve structural arbitrage families

These are candidate families, not twelve independently proven profitable strategies. Several are special cases of the same payoff-covering optimization.

| # | Family | Legs | Guaranteed minimum payout (unit quantities) | Priority |
|---|---|---:|---:|---|
| 1 | Same-contract YES + NO | 2 | $1 | Low |
| 2 | Nested hourly thresholds | 2 | $1 | High |
| 3 | Mutually exclusive range NOs | 2 | $1 | High |
| 4 | Complete range basket | n | $1 | Medium |
| 5 | Reverse range basket | n | n−1 dollars | Medium |
| 6 | Range/threshold replication | 3 | $1 | Very high |
| 7 | Reverse range/threshold replication | 3 | $2 | Very high |
| 8 | Range/threshold dominance | 2 | $1 | Very high |
| 9 | Multi-range synthetic replication | 4+ | Depends on portfolio | High |
| 10 | 15-minute/hourly threshold dominance | 2 | $1 | Very high |
| 11 | 15-minute/hourly range dominance/cover | 2+ | Depends on portfolio | Very high |
| 12 | Mixed-contract payoff optimization | Variable | Computed | Very high |

### 4.1 Same-contract YES + NO

Buy YES and NO on the same event for a total less than $1 after fees. Settlement pays exactly $1 for one matched pair. A normal uncrossed Kalshi book prevents simultaneous taker acquisition below $1; a sequentially acquired pair is exposed to price movement until completed. Low priority.

### 4.2 Nested hourly thresholds

For `L < U`, buy YES on `T(L)` and NO on `T(U)`.

| Settlement | YES lower | NO upper | Total |
|---|---:|---:|---:|
| S < L | 0 | 1 | 1 |
| L <= S < U | 1 | 1 | 2 |
| S >= U | 1 | 0 | 1 |

If combined cost is below $1, the minimum payout guarantees profit. The middle region provides extra upside. Reverse nesting is not a guaranteed cover: it can pay zero in the middle region.

### 4.3 Mutually exclusive range NOs

Buy NO on two disjoint ranges. At most one range can win; at least one NO pays $1. Both NOs pay $2 if BTC settles outside both ranges. Require combined cost below $1.

Generalization: buy NO on `n` ranges with at most `k` simultaneous YES outcomes. Minimum payout is `n-k`.

### 4.4 Complete range basket

Buy YES on every range in an exhaustive partition of the settlement space. Exactly one pays $1 if ranges are mutually exclusive and collectively exhaustive. Include both tail contracts and verify boundary treatment; a basket of only listed central ranges is not necessarily exhaustive.

### 4.5 Reverse range basket

Buy NO on all `n` mutually exclusive and exhaustive ranges. Exactly `n-1` pay $1. Require total net acquisition cost below `n-1` dollars. Mutual exclusivity alone also establishes the same minimum, even if the ranges do not exhaust all outcomes.

### 4.6 Range/threshold replication (Portfolio A)

For aligned settlement boundaries:

`Y(R(L,U)) = Y(T(L)) - Y(T(U))`

Buy range YES, lower threshold NO, and upper threshold YES.

| Settlement | Range YES | Lower NO | Upper YES | Total |
|---|---:|---:|---:|---:|
| Below L | 0 | 1 | 0 | 1 |
| Inside | 1 | 0 | 0 | 1 |
| At/above U | 0 | 0 | 1 | 1 |

Cost below $1 after fees locks in a profit, conditional on full execution and compatible rules.

Illustrative prices: 20¢ + 35¢ + 33¢ = 88¢; with a conservative 6¢ total fee allowance, net profit is 6¢ per bundle. These are example prices, not historical fills.

### 4.7 Reverse range/threshold replication (Portfolio B)

Buy range NO, lower threshold YES, and upper threshold NO. This is the complement of Portfolio A across three instruments and pays exactly $2 in every ordinary settlement state when the payoff identity holds. Require net cost below $2.

### 4.8 Two-leg range/threshold dominance

If a range lies entirely within a threshold event, buy range NO and threshold YES. Example: range $80,000–$80,250 and threshold above $79,750. At least one leg pays $1. Require combined cost below $1.

Also test range NO plus a lower-tail NO threshold when the range lies entirely below that threshold. In general, for `A ⊆ B`, `N(A) + Y(B) >= 1`. This is the universal two-leg implication rule.

### 4.9 Multi-range synthetic replication

A contiguous union of disjoint ranges can replicate a wider interval. Buy YES on all constituent ranges plus NO on the lower boundary threshold and YES on the upper boundary threshold, or buy all complementary legs. The first portfolio pays exactly $1 and the complementary portfolio with `n+2` legs pays `n+1` dollars, provided the union and boundaries exactly match.

Consider noncontiguous unions and unequal contract quantities through payoff optimization. Larger leg counts raise execution and fee risk.

### 4.10 15-minute/hourly threshold dominance

The final 15-minute contract of an hour may be comparable to the hourly threshold contract if it references precisely the same final settlement observation. Its opening reference price acts as a variable strike.

Example: 15-minute target $80,125, hourly threshold $80,000. Buy hourly threshold YES and 15-minute DOWN. If the payoff definitions match, the two events cover the entire settlement space, with double payout between strikes. At a combined cost of 94¢, minimum gross profit is 6¢ before fees.

If the 15-minute strike is lower than the hourly strike, reverse the orientation: buy UP on the lower 15-minute strike and NO on the higher hourly strike. Verify equality treatment in both cases. Up to 24 common hourly expirations per day are candidates, not guaranteed opportunities.

### 4.11 15-minute/hourly range dominance and replication

Treat UP/DOWN as a variable threshold only after confirming equivalent final settlement rules. If the entire hourly range implies UP, buy range NO and UP. If it implies DOWN, buy range NO and DOWN. A range crossing the opening strike can instead be covered using additional thresholds or ranges. Run the payoff matrix to verify each construction, rather than assuming correlation establishes a guarantee.

### 4.12 Mixed-contract payoff optimization

Combine all compatible thresholds, ranges, UP/DOWN contracts, and YES/NO sides to search for the cheapest guaranteed settlement payout. This subsumes the preceding families and can discover overlooked multi-leg and unequal-quantity hedges.

## 5. Universal arbitrage engine

### 5.1 Payoff matrix

Build settlement states from all relevant contract boundaries, including the boundaries themselves where tie rules matter, and both tails. Construct `A[s,j]` as the $0/$1 payout of contract side `j` in settlement state `s`.

The simplest linear program is:

```text
minimize    cᵀx
subject to  Ax >= 1
            x >= 0
```

where `c` contains per-unit acquisition costs and `x` is the vector of quantities. A solution costing less than $1 is a theoretical cover. The continuous LP is a relaxation, not an executable integer order plan.

A more realistic formulation is:

```text
maximize    g - total_cost(x) - risk_buffer(x)
subject to  Ax >= g · 1
            0 <= x <= displayed_depth
            x conforms to allowed quantity increments
            total_cost(x) <= available_collateral
            leg_count(x) <= configured maximum
```

Use price-level variables for depth, piecewise fees or exact order-level fee calculations, and a minimum economically meaningful profit. Enforce capital and exposure limits. Use a small-leg search or precomputed payoff covers on the critical path; reserve a general solver for slower discovery and complex hedges. Recompute worst-case payoff from actual fills.

For 20 nested thresholds alone, there are 190 strike pairs. Add ranges and 15-minute strikes to expand the candidate universe.

### 5.2 Adaptive hedge substitution

If a partial portfolio has already filled, optimize only the missing payoff coverage:

```text
minimize    cost_of_additional_legs
subject to  existing_payoff + A · new_positions >= target_payout
```

Permit alternative ranges, thresholds and different quantities if they deliver the same guarantee at an acceptable cost. A completed portfolio may be locked; an incomplete portfolio is not. If no safe completion exists, reduce exposure subject to predefined loss limits.

### 5.3 Useful implementation optimization

For same-settlement intervals and thresholds, payoff vectors are structured; precompute valid two-leg covers and exact replicas, index contracts by strike and expiry, and update only combinations affected by a changed quote. Avoid solving a large global LP for every tick if a cached candidate list suffices.

## 6. Execution and competitive advantage

### 6.1 Aggressive three-leg execution

Maintain synchronized WebSocket books, verify sequence continuity, precompute candidate bundles, use persistent authenticated connections, and concurrently send price-limited marketable orders. Use supported immediate-or-cancel or fill-or-kill semantics as appropriate; verify current API support. Individual fill-or-kill does not make a multi-leg bundle atomic. Batch orders can fill independently.

Target latency scenarios: 0, 10, 25, 50, 100, 250, 500 and 1,000 ms. Zero latency measures the theoretical opportunity envelope, not achievable P&L. Benchmark actual end-to-end network and exchange latency from candidate server regions before choosing infrastructure. C++ or Rust may be useful if local processing is a bottleneck; network and exchange processing must be measured rather than guessed.

### 6.2 Anticipatory passive entry

Instead of racing after an arbitrage appears, rest a post-only bid on the scarce leg before the opportunity exists. On fill, acquire the other legs immediately using marketable limit orders.

For a $1 cover with hedge legs B and C:

`maximum_passive_bid = 1 - executable_cost(B) - executable_cost(C) - total_fees - desired_margin - risk_buffer`

Fees may depend on the passive price itself, so solve the allowable bid using the actual price grid and fee formula. Recompute the hedge price and depth dynamically. Round bids down to a valid tick. For a $2 cover replace $1 with $2.

Illustration:

| Contract | Best bid | Best ask |
|---|---:|---:|
| Range YES | 20¢ | 28¢ |
| Lower threshold NO | 34¢ | 35¢ |
| Upper threshold YES | 39¢ | 40¢ |

Current three-leg cost: 103¢. A resting range YES bid at 21¢ plus the other legs at 35¢ and 40¢ costs 96¢ gross, leaving 4¢ before fees. At standard taker rates, the two aggressive legs consume approximately 3.27¢ per bundle for large orders before rounding. This leaves roughly 0.7¢ assuming no maker fees. The example is not a recommended margin; hedge repricing can easily wipe it out.

Advantages: priority over less aggressive bids, potential maker fee savings, and the cheap leg may never become visible as an ask to competing arbitrage bots.

Risks: adverse selection, order cancellations losing queue priority, stale hedge quotes, partial fills, inventory exposure, and liquidity disappearing during the hedge. Cancel or amend when the implied safe price changes. Do not assume cancellation is instantaneous.

### 6.3 Alternative execution patterns

| Pattern | Speed dependence | Main risk |
|---|---|---|
| All aggressive | Very high | Competition and non-atomic execution |
| One passive, remaining aggressive | Moderate | Adverse selection, hedge failure |
| Two passive, one aggressive | Moderate | Longer unhedged inventory |
| Prepositioned inventory with adaptive hedges | Potentially lower | Inventory and capital risk |
| Two-leg payoff dominance | Fewer required fills | Opportunity frequency and price |

To compete without always being fastest, search more payoff combinations, prioritize scarce-leg acquisition, monitor residual liquidity after competing executions, and optimize collateral usage. Avoid manipulative order placement; orders must reflect genuine willingness to trade.

## 7. Previously reported clean-room findings

These figures summarize the research already reported in this conversation; they are not a new independent audit. Exact historical settlement boundaries and fee overrides have not been fully verified. No realized or deployable P&L has been demonstrated.

### 7.1 October trade-tape discovery

- 7.12 million trade records in sampled trading windows.
- 724 hourly expirations examined; 327 had both market types loaded.
- Aggressive prints within 2 seconds, conservative taker fees, and 2¢ additional buffer per leg.

| Hypothesis | Qualifying expirations |
|---|---:|
| Nested thresholds | 0 |
| Disjoint ranges | 2 |
| Replication A | 24 |
| Replication B | 13 |

### 7.2 Systematic monthly trade-tape samples

| Metric | September OOS | October IS | November OOS |
|---|---:|---:|---:|
| Expirations | 88 | 91 | 88 |
| Trade records | 1.19M | 1.83M | 1.26M |
| Hours with positive replication signals | 65 | 53 | 53 |
| Hours with at least 6¢ net signal | 14 | 10 | 5 |
| Percentage | 15.9% | 11.0% | 5.7% |

Trade prints are not executable quotes. Full monthly replay was incomplete due to a malformed gzip member and runtime limits; these were every-eighth-expiration samples.

### 7.3 Faster October order-book replay

Reported sample: October 13–14, 22 hourly expirations, 795,781 book snapshots in the faster replay. An earlier replay processed 810,679 snapshots and identified 1,397 locked or crossed observations, excluded from the corrected analysis. The faster replay considered individual book updates instead of coarse five-second intervals, with a maximum quote age of two seconds.

| Contracts per leg | Minimum net edge | Zero-latency quote episodes |
|---:|---:|---:|
| 1 | 1¢ | 363 |
| 10 | 1¢ | 332 |
| 100 | 1¢ | 108 |
| 100 | 6¢ | 27 |

| Added latency | Surviving signals, 100 contracts, >=1¢ edge | Surviving signals, 100 contracts, >=6¢ edge |
|---:|---:|---:|
| 0 ms | 108 | 27 |
| 10 ms | 102 | 23 |
| 25 ms | 94 | 21 |
| 50 ms | 84 | 20 |
| 100 ms | 66 | 15 |
| 250 ms | 27 | 6 |
| 500 ms | 5 | 1 |
| 1,000 ms | 2 | Not reported |

At 250 ms maximum quote age (instead of 2 seconds), 13 opportunities at 100 contracts remained; seven survived an additional 50 ms. Sparse snapshots can miss intervening changes and overstate executable liquidity even under a freshness limit.

Previously reported theoretical P&L, 100 contracts per leg and minimum 6¢ net edge:

| Metric | Result |
|---|---:|
| Unrestricted signal sum, before deduplication | $296.08 |
| At most one qualifying portfolio per hourly expiry | $118.18 |
| Qualifying hours | 13/22 |
| Mean theoretical profit per selected portfolio | $9.09 |
| Maximum acquisition capital per portfolio | $193.85 |
| Conditional completed-portfolio settlement win rate | 100% |

The $296.08 signal sum may double-count liquidity. The $118.18 figure is a theoretical restricted sample sum, not proof of a causal, executable entry policy. The reported conditional settlement drawdown was zero, but actual equity/mark-to-market drawdown, legging losses, overlapping collateral and implementation costs are unmeasured. Do not extrapolate the sample to monthly returns.

### 7.4 Evidence of competing arbitrage activity

Reported trade-tape matching:

- 221 equal-size complementary trade triplets within 10 ms; 171 clusters after grouping nearby matches.
- Median first-to-last trade span: 4.94 ms.
- 26 triplets with at least 100 contracts per leg.
- Matching patterns in 17 of 22 hourly expirations.

| Date | Contracts per leg | Execution span | Implied net profit |
|---|---:|---:|---:|
| Oct 14 | 220 | 4.94 ms | $99.64 |
| Oct 13 | 250 | 1.11 ms | $49.37 |
| Oct 14 | 182 | 4.21 ms | $15.32 |
| Oct 13 | 200 | 4.15 ms | $9.42 |
| Oct 13 | 250 | 0.86 ms | $8.80 |

Anonymous public trade records do not establish common ownership, submission times, actual competitor detection latency, or net realized profit. Some triplets share trades; compare against shuffled/control matches and verify historical rule alignment before interpreting this as conclusive evidence.

## 8. Additional structural and statistical research directions

These are not automatically risk-free arbitrages. Require independent economic justification and out-of-sample evidence.

| Mechanism | Hypothesis / caveat |
|---|---|
| Settlement averaging | Known observations within the final averaging window reduce uncertainty about settlement; requires timestamped benchmark data and a model of remaining observations. |
| Volatility arbitrage | Range and threshold probabilities may misprice volatility or distribution shape. Model and tail risk remain. |
| Distribution consistency | Infer a monotone threshold survival curve and compare implied interval masses to range prices. Exact payoff discrepancies belong to the structural engine; softer deviations are statistical. |
| Liquidity shocks | Aggressive or forced order flow can temporarily distort one market; establish causality and realistic fills. |
| Anticipatory arbitrage | Rest orders in a payoff-aware manner before a full price discrepancy is visible; inventory risk remains. |
| Capital recycling | Optimize collateral allocation and settlement/release timing; an efficiency improvement, not an independent arbitrage. |
| Cross-exchange arbitrage | Compare equivalent events on other venues; basis, settlement, access, transfer and counterparty risks may invalidate guarantees. |
| Spot/futures hedging | Use BTC derivatives to hedge binary exposure; digital payoffs have nonlinear residual risk, jumps and funding costs. |
| High/low versus closing-price markets | Logical implications may exist if matching observation windows and benchmarks are verified; not yet established for this dataset. |

## 9. Fees and API references

Use historical series-specific fee schedules and actual order rounding rules. The standard taker fee baseline previously used is `0.07 * N * p * (1-p)` dollars before rounding. Do not assume maker fees are always zero; verify the applicable series overrides. The earlier research conservatively rounded fees up to whole cents per order. Current fractional quantities and balance precision may differ from historical behavior. No settlement fee was assumed in the prior research; verify applicable rules.

Official starting points:

- [Kalshi API documentation](https://docs.kalshi.com/)
- [Kalshi fee schedule](https://kalshi.com/fee-schedule)

Verify order placement, time-in-force, WebSocket order-book deltas, trade feed, queue-position endpoint, historical market metadata, settlement rules, and exchange rate limits before implementation. Recheck all rules against the relevant historical date; this document is a synthesis, not a fresh API audit.

## 10. Research and implementation roadmap

1. **Metadata gate:** Reconstruct market identifiers, strikes, opening targets, expiry, benchmark windows, boundary conventions and actual settlement results. Reject unmatched definitions. Test payout identities across boundary states.
2. **Data quality:** Stream original archives, deduplicate trades and updates, validate sequence/timestamps, reject invalid or stale books, track coverage and missing members. Align markets causally using only observations available at decision time.
3. **October discovery:** Screen all 12 families and both payoff directions. Expand beyond adjacent strikes; report all candidate observations, episodes, and independent expirations.
4. **Zero-latency envelope:** Evaluate displayed price-level depth, fees, minimum payout and capital. Deduplicate episodes; prevent reuse of consumed liquidity. Use a causal first-qualifying or explicitly defined policy, never retrospectively pick the best price in an hour.
5. **Independent OOS:** Freeze rules and repeat on September and November, recording daily P&L, negative days, opportunity frequency, trade-size capacity and regime sensitivity. Do not treat incomplete coverage as zero signals.
6. **Competition:** Match multi-leg trades with timestamps, sizes, sides and verified payoff relationships. Compare with null/control matching. Study residual profitable depth after observed executions and determine whether a second or third entrant could capture volume.
7. **December full incremental L2:** Replay aggressive and passive-first execution at measured latency distributions. Simulate queue ahead, partial fills, cancel latency, adverse selection, hedge substitution and emergency liquidation. Include failed attempts in P&L.
8. **Capacity:** Evaluate quantities such as 1, 10, 25, 50, 100, 250 and 500 contracts per leg subject to actual depth. Measure overlapping collateral, turnover, fees and marginal profit by size.
9. **Paper/shadow trading:** Compare live signal and fill estimates against real-time books, without assuming hypothetical orders affected the book. Only consider a small controlled live pilot after validation.
10. **Deployment gate:** Require positive risk-adjusted realized or conservatively simulated net P&L, repeatability over independent periods, acceptable incomplete-hedge losses, operational safeguards and sufficient capacity.

### Reporting requirements

Report per strategy and month: gross and net P&L, completed versus attempted portfolios, win rate including failed hedges, maximum drawdown including mark-to-market, profit/drawdown, daily consistency, opportunity lifetime, residual liquidity, capital usage, fee/slippage sensitivity and missing data. Report theoretical and executable results separately. A 100% completed-portfolio win rate can coexist with losses on failed attempts.

### Highest-priority next tests

- Two-leg 15-minute/hourly payoff dominance and range/threshold dominance.
- Universal payoff optimizer with adaptive hedge substitution.
- One passive scarce leg followed by aggressive hedge completion.
- Full-month replay of three-leg replication, including competition and strict quote freshness.

**Current verdict:** The range/threshold identity is mathematically compelling when settlement boundaries align. The sample shows recurring candidate discrepancies and synchronized trade patterns. Actual profitability, near-100% overall win rate, and scalable execution are not yet established. The remaining arbitrage families and passive execution methods are research hypotheses, not validated strategies.
