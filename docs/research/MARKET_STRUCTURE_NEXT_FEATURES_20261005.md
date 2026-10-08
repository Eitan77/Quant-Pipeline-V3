# Active next run: one-minute OHLCV state and participation

Status: implemented; full discovery run launched as `ohlcv_intraday_states_20261005`, completion pending. This plan supersedes the quote/trade proposal. Input is the one-minute OHLCV data we already have. No subminute targets, NBBO imbalance, microprice, observed aggressor flow or tick-volume profiles in this run. Earlier quote/trade design files are deferred historical concepts, not launch specifications.

## Run objective

Find broad, recurring stock-specific continuation/reversal conditional on observable participation and event aftermath, with primary3/5/10/15-minute holds. Every completed minute is an entry decision opportunity; one-minute bars do not require a one-minute order delay. Targets1/2/3/5/10/15 **elapsed minutes**, with short lookbacks explicitly evaluated on short targets. Freeze new identity `ohlcv_intraday_states_20261005` and pack `ohlcv_intraday_states_v1`.

**61 declared columns and 574 distinct mechanism pairs.** Several columns are controls/scale variants and previously proposed composites, not61 independent discoveries. IDs are absent from the completed117-column pack; related parent ideas exist and are labeled. Retain weak-single/strong-pair structures, broad quantile neighborhoods, top/bottom deciles and specialists as separate evidence. No tiny fitted filters to rescue weak signals.

## Additional research and priorities

1. **Acceptance versus exhaustion after a shock.** Highest priority: how much of an earlier move is retained, whether subsequent volume supports/opposes its body direction, and whether volatility contracts. This tests observed aftermath, rather than repeating an immediate unconditional fade.
2. **Failed breaks and retests of frozen levels.** Highest priority: close acceptance, dwell, actual later-bar retest, wick-through/close-back failure, and abnormal participation. Freeze the level at the original break; never chase a moving high/low.
3. **Effort versus progress.** High-volume low-progress share, directional impact asymmetry, repeated range overlap and participation transitions. Distinguish genuine continuation from temporary pressure without claiming bar volume identifies buy/sell orders.
4. **Volume-weighted price location.** Event-anchored typical-price average, approximate volume-node distance/concentration and weighted/unweighted trend disagreement. Explicit OHLCV proxies; no need for provider VWAP, no claim to measured investor inventory.
5. **Activity returning after a drought/compression.** Relative volume reentry and non-overlapping variance-state changes condition the other mechanisms. A regime by itself is not a signed trading signal.
6. **Print/bounce controls.** Body versus interbar-open gap disagreement, stale-close share and Roll covariance proxy expose edges based on noisy prints. They cannot substitute for executable quotes.

Research grounding: [Llorente et al., Dynamic Volume-Return Relation](https://web.mit.edu/wangj/www/pap/LlorenteMichaelySaarWang02.pdf) motivate separating volume-conditioned continuation/reversal; their evidence is daily, so the minute adaptation is a hypothesis. [Heston, Korajczyk and Sadka, Intraday Patterns](https://arxiv.org/abs/1005.3535) document short-term liquidity-related reversals and bid-ask bounce, motivating careful noise controls. [Dai et al., Reversals and Returns to Liquidity Provision](https://www.nber.org/papers/w30917) link reversal dynamics to volatility/turnover; this motivates state-dependent horizons, not a proven intraday recipe. [Curme et al., intraday lead-lag relationships](https://arxiv.org/abs/1401.0462) motivate a future horizon-matched peer extension, but the current run already includes peer/PCA concepts and we will not sell their relabeling as new information. None establishes executable profit in this dataset.

Opening-to-closing market momentum is lower priority because the user seeks recurring3-15-minute stock structure rather than broad market trend. No news/options/order-book acquisition dependency is introduced. No alpha result is claimed from this research review.

## Input and causal definitions

Use existing discovery 2025-05-01 through2026-04-30, governed historical universe/stable identities and warm-up bars. Later periods remain sealed. Preserve the universe of the completed run rather than introducing a discovery-selected ticker list or today's survivors. Raw OHLCV source schema was inspected: required O,H,L,C,V exist; optional actual VWAP/trade_count are not used by core formulas.

All bars are completed RTH minutes. `t` denotes completed bar index; decision timestamp is its actual availability (or an explicitly labeled close-boundary scenario if historical availability is unverified). Returns must follow exact consecutive timestamps within one session; missing minutes are unavailable, never removed to compress a horizon. Prior closes/splits share a verified comparable basis; use raw prices for executable references. Recalculate any historical comparable-price features under explicit split handling. OHLC consistency requires positive O/H/L/C, H>=max(O,C), L<=min(O,C), H>=L and V>=0.

`r_j=ln(C_j/C_(j-1))`, `body_j=ln(C_j/O_j)`, `gap_j=ln(O_j/C_(j-1))`; require same-session prior close. `P_j=(H_j+L_j+C_j)/3` is **typical price**, not actual VWAP. `D_j=P_j*V_j` approximates traded dollars. `TR_j=max(H_j-L_j,abs(H_j-C_(j-1)),abs(L_j-C_(j-1)))`. `ATR_t_prior=mean(TR,last30 completed bars before t)`. Return-scale `s_t_prior=1.4826*MAD(r,last30 returns before t)`, with prior median subtracted for shock detection. No arbitrary epsilon extremes; zero denominators/MAD/variance are unavailable. No same-session full future range or volume normalizer.

Relative volume is `V_j / median(prior20 sessions' V at same minute j)`, minimum15 valid historical observations. The prior q90 of relative volume and q25 of absolute return use that same prior20 same-clock set, linear interpolation index(N-1)p. Every historical relative-volume value uses its own prior-only baseline. Baselines freeze daily; new current session is appended after all its outputs. Zero-volume activity is observed zero, while ratios that need positive activity are unavailable. Missing bars are missing activity. Window W_n includes n completed consecutive bars and the preceding close where needed.

Shock e: latest r_e with abs(r_e-prior_median_e)>3*s_e_prior, nonzero r_e and positive scale; e<=t-1, t-e<=declared10/30-minute maximum age. Direction d=sign(r_e). Require at least one valid aftermath bar. No shock => event columns unavailable plus explicit event-present flag. All aftermath sums are e+1..t. `AV_typical(e,t)=sum(P_j*V_j,e..t)/sum(V_j,e..t)`, an approximate event cost anchor, not actual VWAP.

Break event e: first close-cross outside max prior k highs or min prior k lows at e, k=20/60; freeze boundary B_e and direction d. Persist that event until its30-minute maximum age; do not replace it every minute while it remains beyond the level. After expiry permit a new observed cross; a new event requires an actual prior close on/inside the new prior-only boundary. All state features require e<=t-1 and at least one aftermath bar. Save event ID, frozen boundary, direction and ATR_e_prior. Missing history breaks eligibility, not a fake reset. Bar retest distance is zero if boundary lies in[L,H], otherwise nearest endpoint distance; directionally mirrored definitions agree.

Profiles use five equal-width bins spanning min/max P in the declared window, whole bar volume assigned to its typical-price bin, last endpoint clipped into bin4. Highest-volume tie picks smallest bin. Node center is minP+(bin+.5)*width; concentration is sum bin_volume_share^2. Flat-price/zero-volume profiles are unavailable. These are bar-profile proxies, never actual volume at price.

Slope(y,w) uses chronological integer indices, weighted means and covariance/variance ratio; weighted slope requires positive total weight and nonzero index variance. Correlation requires nonconstant paired inputs. Impact asymmetry needs positive up/down return mass and associated dollars. Roll covariance uses exactly n valid adjacent price-difference pairs (n+2 closes), sample covariance ddof1; positive covariance implies proxy0, not negative spread. This is not measured NBBO friction.

## Feature and horizon registry

Numbers in the last column are future elapsed-minute horizons, not seconds. Event lookback/maximum age does not force an identical future holding period.

| ID | Formula | Targets, minutes |
|---|---|---|
| shock_retention_10m | d*ln(C_t/C_(e-1))/abs(r_e) | 1,2,3,5,10,15 |
| shock_retention_30m | d*ln(C_t/C_(e-1))/abs(r_e) | 1,2,3,5,10,15 |
| shock_counterbody_10m | -d*sum(V_j*ln(C_j/O_j),j=e+1..t)/sum(V_j*abs(ln(C_j/O_j)),j=e+1..t) | 1,2,3,5,10,15 |
| shock_counterbody_30m | -d*sum(V_j*ln(C_j/O_j),j=e+1..t)/sum(V_j*abs(ln(C_j/O_j)),j=e+1..t) | 1,2,3,5,10,15 |
| shock_vol_contraction_10m | sqrt(mean(r_j^2,j=e+1..t))/s_e | 1,2,3,5,10,15 |
| shock_vol_contraction_30m | sqrt(mean(r_j^2,j=e+1..t))/s_e | 1,2,3,5,10,15 |
| shock_participation_10m | mean(relative_volume_j,j=e+1..t) | 1,2,3,5,10,15 |
| shock_participation_30m | mean(relative_volume_j,j=e+1..t) | 1,2,3,5,10,15 |
| shock_age_30m | t-e | 1,2,3,5,10,15 |
| frozen_break_accept_20m | d*(C_t-B_e)/ATR_e_prior | 1,2,3,5,10,15 |
| frozen_break_accept_60m | d*(C_t-B_e)/ATR_e_prior | 1,2,3,5,10,15 |
| frozen_break_dwell_20m | mean(I(d*(C_j-B_e)>0),j=e+1..t) | 1,2,3,5,10,15 |
| frozen_break_dwell_60m | mean(I(d*(C_j-B_e)>0),j=e+1..t) | 1,2,3,5,10,15 |
| frozen_retest_distance_20m | min(distance(B_e,[L_j,H_j]),j=e+1..t)/ATR_e_prior | 1,2,3,5,10,15 |
| frozen_retest_distance_60m | min(distance(B_e,[L_j,H_j]),j=e+1..t)/ATR_e_prior | 1,2,3,5,10,15 |
| frozen_break_reject_20m | mean(I(d*(C_j-B_e)<0 AND ((d==1 AND H_j>B_e) OR (d==-1 AND L_j<B_e))),j=e+1..t) | 1,2,3,5,10,15 |
| frozen_break_reject_60m | mean(I(d*(C_j-B_e)<0 AND ((d==1 AND H_j>B_e) OR (d==-1 AND L_j<B_e))),j=e+1..t) | 1,2,3,5,10,15 |
| frozen_break_participation_20m | mean(relative_volume_j,j=e+1..t) | 1,2,3,5,10,15 |
| frozen_break_participation_60m | mean(relative_volume_j,j=e+1..t) | 1,2,3,5,10,15 |
| impact_asymmetry_5m | ln((sum(max(r_j,0))/sum(D_j*I(r_j>0)))/(sum(max(-r_j,0))/sum(D_j*I(r_j<0)))),j in W_5 | 1,2,3,5,10 |
| impact_asymmetry_15m | ln((sum(max(r_j,0))/sum(D_j*I(r_j>0)))/(sum(max(-r_j,0))/sum(D_j*I(r_j<0)))),j in W_15 | 1,2,3,5,10,15 |
| high_activity_low_progress_5m | sum(V_j*I(relative_volume_j>prior_q90_relative_volume_j AND abs(r_j)<prior_q25_abs_return_j))/sum(V_j),j in W_5 | 1,2,3,5,10 |
| high_activity_low_progress_15m | sum(V_j*I(relative_volume_j>prior_q90_relative_volume_j AND abs(r_j)<prior_q25_abs_return_j))/sum(V_j),j in W_15 | 1,2,3,5,10,15 |
| range_overlap_5m | mean(max(0,min(H_j,H_(j-1))-max(L_j,L_(j-1)))/(max(H_j,H_(j-1))-min(L_j,L_(j-1)))),j in W_5 | 1,2,3,5,10 |
| range_overlap_15m | mean(max(0,min(H_j,H_(j-1))-max(L_j,L_(j-1)))/(max(H_j,H_(j-1))-min(L_j,L_(j-1)))),j in W_15 | 1,2,3,5,10,15 |
| volume_price_alignment_5m | sum(r_j)/sum(abs(r_j))-sum(V_j*sign(r_j))/sum(V_j),j in W_5 | 1,2,3,5,10 |
| volume_price_alignment_15m | sum(r_j)/sum(abs(r_j))-sum(V_j*sign(r_j))/sum(V_j),j in W_15 | 1,2,3,5,10,15 |
| participation_leads_price_15m | Corr(r_j,ln(relative_volume_(j-1))),j in W_15 | 1,2,3,5,10,15 |
| participation_leads_price_30m | Corr(r_j,ln(relative_volume_(j-1))),j in W_30 | 3,5,10,15 |
| bar_volume_concentration_5m | sum((V_j/sum(V_j))^2),j in W_5 | 1,2,3,5,10 |
| bar_volume_concentration_15m | sum((V_j/sum(V_j))^2),j in W_15 | 1,2,3,5,10,15 |
| body_gap_disagreement_5m | sum(ln(C_j/O_j))-sum(ln(O_j/C_(j-1))),j in W_5 | 1,2,3,5,10 |
| body_gap_disagreement_15m | sum(ln(C_j/O_j))-sum(ln(O_j/C_(j-1))),j in W_15 | 1,2,3,5,10,15 |
| range_close_resilience_5m | sum((H_j-L_j)*sign(r_j))/sum(H_j-L_j)-sum(r_j)/sum(abs(r_j)),j in W_5 | 1,2,3,5,10 |
| range_close_resilience_15m | sum((H_j-L_j)*sign(r_j))/sum(H_j-L_j)-sum(r_j)/sum(abs(r_j)),j in W_15 | 1,2,3,5,10,15 |
| range_path_efficiency_5m | abs(C_t-C_(t-5))/sum(TR_j),j in W_5 | 1,2,3,5,10 |
| range_path_efficiency_15m | abs(C_t-C_(t-15))/sum(TR_j),j in W_15 | 1,2,3,5,10,15 |
| rejection_skew_5m | sum((min(O_j,C_j)-L_j)-(H_j-max(O_j,C_j)))/sum(H_j-L_j),j in W_5 | 1,2,3,5,10,15 |
| rejection_skew_15m | sum((min(O_j,C_j)-L_j)-(H_j-max(O_j,C_j)))/sum(H_j-L_j),j in W_15 | 1,2,3,5,10,15 |
| typical_anchor_accept_10m | d*(C_t-AV_typical(e,t))/ATR_e_prior | 1,2,3,5,10,15 |
| typical_anchor_accept_30m | d*(C_t-AV_typical(e,t))/ATR_e_prior | 3,5,10,15 |
| typical_volume_balance_15m | sum(V_j*sign(C_t-P_j))/sum(V_j),j in W_15 | 1,2,3,5,10,15 |
| typical_volume_balance_30m | sum(V_j*sign(C_t-P_j))/sum(V_j),j in W_30 | 3,5,10,15 |
| typical_profile_node_distance_15m | (C_t-profile_center_of_largest_volume_bin)/ATR_t_prior | 1,2,3,5,10,15 |
| typical_profile_node_distance_30m | (C_t-profile_center_of_largest_volume_bin)/ATR_t_prior | 3,5,10,15 |
| typical_profile_concentration_15m | sum((bin_volume/sum(V_j))^2),five bins over W_15 | 1,2,3,5,10,15 |
| typical_profile_concentration_30m | sum((bin_volume/sum(V_j))^2),five bins over W_30 | 3,5,10,15 |
| volume_weighted_slope_gap_15m | (Slope(ln(C_j),V_j)-Slope(ln(C_j),1))/s_t_prior,j in W_15 | 1,2,3,5,10,15 |
| volume_weighted_slope_gap_30m | (Slope(ln(C_j),V_j)-Slope(ln(C_j),1))/s_t_prior,j in W_30 | 3,5,10,15 |
| low_activity_share_5m | mean(relative_volume_j<0.5),j in W_5 | 1,2,3,5,10 |
| low_activity_share_15m | mean(relative_volume_j<0.5),j in W_15 | 1,2,3,5,10,15 |
| stale_close_share_5m | mean(C_j==C_(j-1)),j in W_5 | 1,2,3,5,10 |
| stale_close_share_15m | mean(C_j==C_(j-1)),j in W_15 | 1,2,3,5,10,15 |
| roll_bounce_proxy_15m | 2*sqrt(max(-Cov(deltaC_j,deltaC_(j-1)),0))/C_t; require 15 paired differences | 1,2,3,5,10,15 |
| roll_bounce_proxy_30m | 2*sqrt(max(-Cov(deltaC_j,deltaC_(j-1)),0))/C_t; require 30 paired differences | 3,5,10,15 |
| relative_activity_1m | sum(V_j)/sum(prior_same_clock_median_volume_j),j in W_1 | 1,2,3,5 |
| relative_activity_3m | sum(V_j)/sum(prior_same_clock_median_volume_j),j in W_3 | 1,2,3,5 |
| relative_activity_5m | sum(V_j)/sum(prior_same_clock_median_volume_j),j in W_5 | 1,2,3,5,10 |
| relative_activity_15m | sum(V_j)/sum(prior_same_clock_median_volume_j),j in W_15 | 1,2,3,5,10,15 |
| activity_reentry_3_15m | mean(relative_volume,last3 completed bars)/mean(relative_volume,preceding12 completed bars)-1 | 1,2,3,5,10,15 |
| variance_transition_5_15m | mean(r_j^2,last5 completed bars)/mean(r_j^2,preceding10 completed bars)-1 | 1,2,3,5,10,15 |

The [machine-readable design](OHLCV_INTRADAY_RUN_DESIGN_20261005.json), [feature ledger](OHLCV_FEATURE_TARGETS_20261005.csv) and [pair ledger](OHLCV_PAIR_TARGETS_20261005.csv) are authoritative. Per-pair targets are the signal horizon list for a context gate or the union for two signal lifetimes. One-minute activity/body features receive1/2/3/5-minute targets. Context-only/context-only pairs and duplicate unordered pairs are excluded. Related same-family pairs and cross-scale comparisons are correlated trials, not independent discoveries. No profitable-single gate.

## Targets and execution boundary

Core terminal labels: raw arithmetic `C_(t+h)/C_t-1` and benchmark excess versus matching SPY bars, h=1/2/3/5/10/15 (12 global labels, selectively assigned per surface). Signed short entry-notional label is `1-C_(t+h)/C_t`; no log/arithmetic mixing. Benchmark-excess diagnostics are not returns of a free hedge. An optional prior-only beta/factor extension can follow focused model verification; do not block the usable OHLCV core on unverified peer/PIT sector inputs.

OHLC path labels use future bars t+1..t+h: high/low-bound MFE/MAE versus C_t, earliest completed barrier bar and terminal giveback. They are future descriptive labels. Same-bar favorable/adverse touches have unknown order; no invented intrabar path or stop fill. For actual execution later, holding time is measured from actual fill and offsets must be quoted, not inferred from the minute high/low.

Keep100ms primary order-arrival scenario and25/250ms sensitivities **after signal availability**. These cannot be simulated accurately from OHLCV alone. No extra one-minute entry delay and no claim that final-revised historical closes were available within100ms. The exact per-side -1/0/1/2/3/4/5 grid remains for later finalists' quote replay. Analysis-only bar limit experiments, if any, must be labeled hypothetical and never sufficient for promotion. Missed entries/forced exits, display-size/capital limits and actual exchange closes are accounted for in later execution research. Tradable candidates must finish exits/TTL at least five minutes before actual close.

## Focused verification completed and still required

Reviewed all61 declared definitions for units, signs, zero denominators, causal anchors, contiguous windows and appropriate targets. Verified manifest IDs against the completed117-column pack; the designs are not numerical implementations of all new columns yet. Compared with earlier28-formula planning notes to retain useful unbuilt hypotheses without misrepresenting them as newly discovered papers/alpha.

[Verifier](../../tools/verify_ohlcv_feature_formulas.py) passed28 focused checks. Hand calculations cover weighted slopes, profile ties/flat cases, shock retention, counterbody sign, mirrored level rejection, retest distance, activity/variance changes and denominator rules. A real AAPL 2025-05-01 contiguous raw-bar prefix checked10 formula primitives, body+gap log identity and bounds; changing later closes leaves that earlier prefix unchanged. [Receipt](OHLCV_FORMULA_CHECKS_20261005.json) records limited scope. This is neither real-data verification of all61 production columns nor GPU/alpha proof.

Before the new full run: implement the OHLCV calculator/registry, then one small contiguous real-data reference comparison for every implemented family, including event persistence, missing minutes, zero activity, split basis and early close. Verify stored targets use t+h by timestamps, daily normalizers exclude the current session, and real fused GPU moments match reference. Use focused checks, not a second scan engine or a large testing project.

## Run sequence and research stop rule

1. New OHLCV-only feature pack on existing standard session builder; preserve old artifacts and create a fresh numerical identity. Hash reused raw/session inputs; don't reuse changed feature outputs under the old receipt.
2. Small end-to-end real-bar pilot to validate new formulas and mandatory coverage, and measure feature-build/GPU/output/storage time. No continuous-tick acquisition required. Existing minute grid avoids the proposed five-second publisher migration.
3. Full discovery year, shared fused/streaming CUDA moments, raw/rank values, security/month groupings, declared targeted singles/pairs and top/bottom deciles. Shared-state/date baselines are not independent per-stock observations. Per-surface horizon masks either extend planning or use explicitly grouped requests; no global horizon narrowing that drops short targets.
4. Review raw/excess, neighbor stability,1-15-minute decay, all months, broad symbol support, liquidity/session contexts, episodes and attainable finite-slot turnover. Current117-pack features may be carried as controls, not rerun wholesale as new information.
5. Outcome-independent stratified quote samples for a small set of materially distinct frozen recipes; promising ones get one unchanged full schedule. Fees/borrow, bid-ask friction and fill accounting decide the final result. Drop unstable, concentrated or tiny full-schedule edges without rescue tuning. Later periods stay sealed.

Top priority mechanisms for initial attention: shock retention/counterbody/volatility-contraction; frozen-break failure/participation; high-activity low-progress with range overlap or impact asymmetry; event price-anchor displacement with activity returning. These are hypotheses with plausible execution-relevant structure, not promised money printers.

Completion requires EVIDENCE_COMPLETE.json and reconciliation of all mandatory declared coverage, never progress percentage alone. Full-year analysis run launched on2026-10-05 after focused validation. No live orders.

## Launch implementation choices

Registered pack `ohlcv_intraday_states_v1`, request `configs/research/ohlcv_intraday_states.yaml`. Shared session builder, publisher, coverage planner, CUDA accumulator and distribution consumer remain unchanged;11 pre-existing production files are hash-reconciled. New code is confined to the pack calculator/spec, registration, focused checks and request.

To keep the standard machine unchanged, every surface scans all12 raw/excess targets across1/2/3/5/10/15-minute horizons. This includes every planned horizon plus extra diagnostic neighbors; no target was dropped. Use the design's horizon maps for interpreting primary hypotheses, and log the additional comparisons as discovery trials. Tail orientation uses the existing listed-first-leg contract rather than adding reversed ordinary pairs. Feature percentiles are eligible same-clock cross-sectional midranks; relative-volume baselines are prior20 sessions/minimum15.

Historical relative activity normalizes shares with the source split factor into a comparable volume basis; within-session raw-share weights remain unchanged. Actual dollar estimates use typical research price times raw shares times split factor. This prevents a split from automatically becoming a volume surprise. Beta/factor/peer outputs are explicitly unavailable because this new pack uses raw and benchmark-excess targets only.

Launch receipt and validation: `D:/AlgoResearch/Quant-Pipeline-V3/runs/ohlcv_intraday_states_20261005/LAUNCH_RECEIPT.json` and `PACK_LAUNCH_VALIDATION.json`. Standard request: `configs/research/ohlcv_intraday_states.yaml`; standard machine: `configs/machines/intraday_local.yaml`. Four focused unit checks passed; all61 features populated on two real discovery sessions, representative surfaces verified through unchanged fused CUDA with independent SQL moments. This is launch readiness, not full-run completion.
