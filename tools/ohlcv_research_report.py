"""Reconcile the completed discovery research and preserve its evidence."""
import hashlib,json,shutil
from pathlib import Path
import pandas as pd
from ohlcv_discovery_research import ROOT,OUT

def main():
    probe=OUT/'retest_all_signal_quotes';g=pd.read_csv(probe/'capital_grid.csv');risk=pd.read_csv(probe/'capital_risk.csv');ledger=pd.read_parquet(probe/'capital_ledgers.parquet')
    for key,t in ledger.groupby('portfolio_key'):
        for _,s in t.groupby('slot'):
            s=s.sort_values('activation_ns');assert (s.activation_ns.to_numpy()[1:]>=s.release_ns.to_numpy()[:-1]).all(),key
        assert t.covered.all(),key
    campaigns={}
    for folder,count in [('causal_account',104),('event_direction',42),('retest_geometry',3)]:
        z=pd.read_parquet(OUT/folder/'bar_account_grid.parquet');assert z.rule.nunique()==count and len(z)==count*56
        campaigns[folder]={'definitions':count,'account_schedules':len(z)}
    receipt={'discovery':['2025-05-01','2026-04-30'],'internal_holdouts':False,'sealed_access':False,'surface_files':9471,'nonempty_cell_targets':961334,'canonical_campaigns':campaigns,'full_retest_quote_signals':472,'quote_windows':943,'quote_portfolios':len(g),'quote_portfolios_complete':bool((g.incomplete_liabilities==0).all()),'capital_overlap_audit':'passed all sleeves and all schedules','outcome':'No defensible frequent core; sparse discovery-only retest lead retained','full_live_execution_validated':False}
    (OUT/'RESEARCH_COMPLETE.json').write_text(json.dumps(receipt,indent=2))
    selected=g[(g.latency_ms==100)&(g.ranking=='liquidity')].merge(risk,on='portfolio_key')
    table=['| Slots | Offset bp | Fills | Gross return | Minute DD | Adverse bound | Positive months | Remove best 5 days |','|---:|---:|---:|---:|---:|---:|---:|---:|']
    for z in selected.itertuples():
        table.append(f'| {z.slots} | {z.offset_bps} | {z.fills} | {z.compound_return:.2%} | {z.minute_close_drawdown:.2%} | {z.fully_held_bar_adverse_bound:.2%} | {z.positive_months}/12 | {z.return_without_best5_days:.2%} |')
    best=g.set_index('portfolio_key').loc['liquidity__n1__b0__lat100'];slow=g.set_index('portfolio_key').loc['liquidity__n1__b0__lat250'];t=ledger[(ledger.portfolio_key==best.name)&ledger.filled]
    months=pd.read_csv(probe/'capital_monthly.csv');months=months[months.portfolio_key==best.name]
    text=f'''# Full-year OHLCV discovery research — 2026-10-07

No defensible frequent core emerged. Retain one sparse breakout/retest-context interaction as a discovery lead; do not promote it as a money printer or validated strategy.

## Scope and coverage

The entire May 1, 2025–April 30, 2026 year was discovery, with 251 sessions and no internal holdouts. May 2026 onward remained sealed. Original run completion was reconciled: 750/750 tasks, 61 features, 574 pairs, 3,157 surfaces, 9,471 distribution artifacts and 45,404,726 observations. Research inspected 961,334 nonempty cell-target records (480,667 raw), including monthly/security evidence, not just a ranked headline table. An additional security census retained 2,148 nominations where pooled effects could cancel.

Canonical corrected account replay covers 104 diverse pooled/specialist definitions, 42 event-direction definitions and three fixed retest geometry controls: 8,344 schedules. Each uses the full −1, 0, 1, 2, 3, 4, 5 bp actual-limit ladder, one/five capital sleeves, level/fresh signals and causal ranking. GPU matching and bar replay reused the completed observations; numerical scans did not access sealed data.

## Retained sparse lead and economic hypothesis

G000 is long when completed-bar cross-sectional percentile ranks satisfy frozen_retest_distance_60m in [0.6,0.7) and high_activity_low_progress_5m in [0.3,0.4). Trade only a contiguous observed transition into that cell. The retest feature measures the minimum observed distance from a frozen prior-60-minute breakout level, divided by its frozen ATR; the activity feature measures volume associated with high historical-relative activity but low price progress. Both use completed bars and prior baselines. This is an interaction hypothesis about conditional price response, not proof of an order-flow mechanism. Direction-normalized features must not be confused with signed stock-return labels.

At 15 minutes the raw nomination mean was 12.246 bp across 1,135 overlapping observations, 537 recorded episodes and 266 securities; benchmark excess was 5.512 bp. Relevant parent bins averaged 3.458/1.078 bp raw and 0.901/−0.595 bp excess. Thus the interaction exceeds its parents, but market exposure contributes materially. These are discovery-selected observations, not 1,135 independent executable trades or formal corrected significance.

The frozen execution contract submits one-minute TTL entry limits after the signal closes, using raw prices and allowed tick rounding. Exit reference is the completed close at signal+15 minutes; a one-minute TTL exit follows, then cancellation acknowledgement and opposite-book forced exit. No overnight positions; exits precede the exchange close by at least five minutes. Positive offsets tolerate concession; negative offsets request price improvement. These offsets are prices, not an extra fee assumption. Precision follows [Alpaca order documentation](https://docs.alpaca.markets/us/docs/orders-at-alpaca).

All 472 fresh eligible signals received narrow SIP entry/exit paths, including bar misses, across 943 distinct windows. At placement, an unavailable/stale arrival book causes a causal quality skip: one COST signal had no known arrival book. All accepted portfolios resolve every liability. Capital is reserved through actual simulated exits, or TTL+100 ms acknowledgement for misses; proceeds are reinvested per sleeve. No simultaneous same-security position. Rank simultaneous candidates by prior-20-session raw-dollar liquidity, frozen-cell extremity, or known arrival spread. Never select future fills or favorable returns.

## Quote-driven finite-capital results

The table uses prior liquidity and 100 ms arrival. Returns are full-discovery-year compounded account returns, gross of fees/borrow and subject to quote attainability assumptions. Five sleeves allocate one fifth of capital to each position. Risk is marked at minute closes; adverse bounds use only full bars held between actual entry and exit. Partial-bar excursions are not measured. Rows with missing marks remain diagnostic; the one-slot 0 bp lead has zero missing marks.

{chr(10).join(table)}

The one-slot 0 bp reference produces **{best.compound_return:.2%} gross**, {best.fills} fills on {t.session_date.nunique()} sessions and {best.symbols} securities, {best.positive_months}/12 positive months, {best.fills_per_session:.3f} fills/session. Its daily-close DD is {best.daily_close_drawdown:.2%}; minute DD is −1.07% and the full-held-bar adverse bound −1.15%. At 250 ms it returns {slow.compound_return:.2%}. Fixed 0.5/1 bp-per-side costs produce 5.88%/5.51%. The largest symbol accounts for {best.largest_symbol_profit_share:.1%} of account profit. Removing the five best days leaves only {best.return_without_best5_days:.2%}: profit is strongly day-concentrated. This is a sparse supplement, not the requested frequent core. Offset/rank/sleeve comparisons are all discovery-selected.

Monthly returns for that fixed reference: {', '.join(str(z.month)+': '+format(z.return_value,'.2%') for z in months.itertuples())}.

## Mechanism checks and rejection ledger

- Bar-volume concentration, participation and variance families received fixed quote probes rather than rejection from fee subtraction. Participation/variance failed quote execution; pooled bar-volume profit was dominated by a few fills and became negative after removing its three best fills.
- AMCR symbol specialists showed spectacular short-horizon bar returns and low apparent drawdown. Actual NBBO spreads were about 11 bp, larger than their signal margins. Range/profile/variance failed the signal-anchored, penny-rounded replay across the offset ladder. One fixed larger volume/body probe also failed concentration/expansion checks. No further threshold fishing.
- Shock/breakout event direction was reconstructed causally and frozen explicitly to prevent pooled directional cancellation. Single-tail and fixed interaction mechanisms produced small forecast margins, weak monthly support and losing frequent capital replay. Production break parity passed 13,963 checks; future-prefix truncation changed no earlier direction states. The strongest direction account had only five positive months and a negative neighboring offset: not a stable execution lead.
- Retest geometry was broadened once using a fixed coarser parent and observed orthogonal neighbors. The best neighbor-union schedule lost 5.31% despite 1,965 fills (7.83/session). More frequency diluted the edge. The coarser parent was modest and infrequent. Further searching around this cell would risk fitting noise.
- Fixed coarse time buckets, full-year month/security diagnostics, independent transitions, one/five sleeves, raw versus benchmark-excess targets, two exit clock conventions and quote-driven capital recycling were considered. No internal temporal split was introduced.

## Corrections and verification

Initial liquidity ranking inadvertently used split-adjusted dollar prices across securities. It was replaced with prior-session dollar volume restored to raw price scale using split_factor; all 104 canonical accounts were rerun in causal_account. Earlier root/signal_anchor liquidity-ranked grids are superseded. Actual raw execution prices remained valid. A nine-case independent split/liquidity audit passed. The original 336 scalar/GPU fill comparisons and sleeve compounding/reservation checks passed; final quote portfolio audits verified no sleeve overlap and complete funded liabilities. Marked terminal equity reconciles with independently computed capital returns.

Earlier strict two-second quote freshness probes omitted plausible standing NBBO states. Separate 30-second as-of replays were preserved; the final replay carries the latest observed book state, validates noncrossed positive prices/sizes and applies that explicit bound. It does not revive an older valid book through a newer invalid update. Unknown arrival states are skipped causally. The known-book carry is a data-quality convention, not a claim of millisecond quote updates.

## Limits and stop decision

Quote replay requires an opposite-book price to reach the limit, executes at the limit without favorable price improvement and applies 100/250 ms activation plus explicit TTL/cancel/forced-exit clocks. This is stronger than bar-touch fills, but does not prove queue priority, available depth for a sized order, venue routing, cancellation races, market impact or borrowing. The gross percentages are not promised live dollars. Marked bar bounds omit excursions inside partially held bars. No short borrow model or production deployment was performed.

The bounded research campaign is complete. It covers every new distribution artifact and a broad mechanism set; it does not exhaust every conceivable strategy. There is no evidence-backed reason to keep fitting weak frequency edges from this run. Preserve the sparse G000 definition and its full ledger for separately authorized replication or order-level execution research. The highest-value next evidence is sized execution/queue behavior and genuinely new mechanisms, rather than another threshold sweep over the same cell.

## Evidence

- RESEARCH_COMPLETE.json: reconciled campaign coverage and outcome.
- causal_account/bar_account_grid.parquet: canonical 104-definition execution grids.
- event_direction/: direction contracts, audits and 42-definition replay.
- retest_geometry/: original/coarse/neighbor controls.
- retest_all_signal_quotes/: frozen signals, cached SIP windows, quote detail, capital grids/ledgers/months, marked risk and contracts.
- broad_quote_paths/, specialist_expanded/, fast_specialist_quotes/: bounded execution rejection evidence.
- frozen_source/: research script snapshots and SHA-256 manifest.

Original pipeline artifacts were not rewritten. No replication or final holdout results are included.
'''
    (OUT/'REPORT.md').write_text(text,encoding='utf-8')
    snapshot=OUT/'frozen_source';snapshot.mkdir(exist_ok=True);hashes={}
    for p in sorted(Path('tools').glob('ohlcv_*.py')):
        shutil.copy2(p,snapshot/p.name);hashes[p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
    (snapshot/'SHA256.json').write_text(json.dumps(hashes,indent=2))
    pointer=Path('docs/research/OHLCV_DISCOVERY_RESEARCH_20261007.md');pointer.parent.mkdir(parents=True,exist_ok=True)
    pointer.write_text('# OHLCV full-year research\n\nCompleted discovery research: ['+str(OUT/'REPORT.md')+']('+str(OUT/'REPORT.md').replace('\\','/')+').\n\nNo defensible frequent core. Sparse quote-attainable G000 lead: 6.25% gross discovery return, 35 fills, 1.07% minute marked drawdown; strong best-day concentration. No internal holdouts or sealed-data access. See the report for execution assumptions, rejected mechanisms and full evidence.\n',encoding='utf-8')
    print(json.dumps(receipt,indent=2));print('REPORT',OUT/'REPORT.md')

if __name__=='__main__':main()
