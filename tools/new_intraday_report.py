"""Compact artifact-backed research record; never promote sampled quote results."""
import json
import pandas as pd
from new_intraday_research import ROOT,OUT

def table(frame,columns):
    frame=frame[columns].copy()
    for col in columns:
        if pd.api.types.is_float_dtype(frame[col]):frame[col]=frame[col].map(lambda x:f'{x:.3f}' if pd.notna(x) else '')
    lines=['| '+' | '.join(columns)+' |','| '+' | '.join(['---']*len(columns))+' |']
    lines += ['| '+' | '.join(map(str,row))+' |' for row in frame.itertuples(index=False,name=None)]
    return '\n'.join(lines)

def main():
    info=json.loads((OUT/'screen_summary.json').read_text());specs=json.loads((OUT/'frozen_candidates.json').read_text())
    conditions=pd.read_parquet(OUT/'condition_grid.parquet')
    hidden=pd.read_parquet(OUT/'hidden_replay/bar_bps_grid.parquet')
    specialists=pd.read_parquet(OUT/'specialist_universe.parquet')
    lines=['# New intraday discovery research — 2026-10-05',
      f"Run `{ROOT.name}`; evidence `{info['evidence_id']}`. Discovery 2025-05-01 through 2026-04-30. Replication and final holdout remain sealed.",
      '## Completed research',
      f"Read {info['files']:,} committed distribution files: {info['cells']:,} populated cells across all 31 targets, r3/r5/r10, singles, duals and tails; {info['raw_cells']:,} raw-return cells. Screened edge, frequency, episode counts, jointly valid parent interaction and neighbor behavior. Detailed month/security evidence for {info['nominees']} diverse nominations.",
      f"Full raw-universe security specialist screen found {len(specialists):,} supported discovery-selected subsets, including 140 nominations with pooled edge below 2 bp. Five distinct hidden mechanisms were frozen and replayed. Specialist thresholds: security N>=200, episodes>=100, signed mean>=4 bp; subset N>=1,000. This selection is in-sample and not independent confirmation.",
      f"Nine broad nominations were replayed with one position per security, 1/5/10 capital slots, causal prior-20-day liquidity ranking and stable identity ties. Selected signal pools were tested by eight confirmation features at top/bottom deciles, actual liquidity top/bottom deciles, four time buckets, and discovery-selected security specialists: {len(conditions)//7} conditional/capacity schedules, each at all seven price offsets. Weak pooled returns were not a rejection gate.",
      'Primary execution: exact -1/0/1/2/3/4/5 bp per BUY and SELL side, from the same completed-close references. One-minute delay is a diagnostic only. Quote tests use 100 ms arrival, plus 0/250 ms sensitivities, a 60-second limit window, standing as-of NBBO, positive sizes and noncrossed quotes. Missed entries contribute zero; filled entries with unattained limit exits are forcibly unwound at the executable quote at expiry. End-of-session signals that leave no intraday exit window are excluded before allocation.',
      'Bar results assume execution at the reference-adjusted prices; they are not fills. Added fees are zero and price offsets are not fee estimates. Short returns use entry proceeds as their denominator; displayed capital returns assume one-times gross notional and equal reserved slots. Borrow availability, brokerage costs and quote-depth capacity have not been validated.',
      '## Conditional bar leads — discovery only',
      table(conditions[(conditions.bps_per_side==2)&(conditions.positive_months>=9)&(conditions.trades>=300)].sort_values('additive_account_return',ascending=False).head(12),['candidate','subset','slots','trades','trades_per_session','mean_trade_bps','additive_account_return','positive_months']),
      '## Hidden specialist bar replays — discovery-selected symbols',
      table(hidden[(hidden.reference=='raw_return')&(hidden.bps_per_side==2)&(hidden.slots==5)],['candidate','trades','trades_per_session','mean_trade_bps','additive_account_return','positive_months'])]
    for folder,label in [('quote_probe','Initial bounded quote probe'),('quote_full_factor_top10','Full liquid factor-disagreement schedule'),('quote_hidden_probe','Hidden specialist bounded quote probe')]:
        p=OUT/folder
        if not (p/'quote_grid.parquet').exists():
            lines.extend([f'## {label}','Not complete. No result is inferred from downloaded files.']);continue
        coverage=json.loads((p/'coverage.json').read_text());q=pd.read_parquet(p/'quote_grid.parquet')
        lines.extend([f'## {label}',f"Attempt count {coverage['sample_attempts']}; {coverage['windows']} quote windows; {len(coverage['errors'])} download errors. Full frozen schedule: {coverage.get('full_frozen_schedule',False)}. Selection was within discovery.",table(q[(q.latency_ms==100)&(q.bps_per_side.isin([0,2,5]))],['candidate','subset','bps_per_side','attempts','covered_attempts','entries','limit_exits','forced_exits','mean_bps_per_attempt','mean_bps_per_fill','median_arrival_spread_bps'])])
        if folder=='quote_full_factor_top10':
            attempts=pd.read_parquet(p/'frozen_attempts.parquet');detail=pd.read_parquet(p/'quote_detail.parquet')
            rows=[];all_days=pd.Index(sorted(x.stem for x in (ROOT/'observations').glob('*.parquet')))
            for (lat,bps),g in detail.groupby(['latency_ms','bps_per_side']):
                daily=g.groupby('session_date')['return'].sum().reindex(all_days,fill_value=0)
                months=daily.groupby(daily.index.str[:7]).sum();cum=daily.cumsum();dd=cum-cum.cummax().clip(lower=0)
                positive=g.groupby('symbol')['return'].sum().clip(lower=0)
                rows.append({'latency_ms':lat,'bps_per_side':bps,'additive_return':daily.sum(),'compound_daily_return':(1+daily).prod()-1,'max_additive_drawdown':dd.min(),'positive_months':int((months>0).sum()),'top5_positive_symbol_share':positive.nlargest(5).sum()/positive.sum() if positive.sum() else float('nan')})
                if lat==100:
                    pd.DataFrame({'month':months.index,'return':months.values}).to_csv(p/f'monthly_bps{bps}.csv',index=False)
            stats=pd.DataFrame(rows);stats.to_csv(p/'account_stats.csv',index=False)
            lines += [table(stats[stats.latency_ms==100],['bps_per_side','additive_return','compound_daily_return','max_additive_drawdown','positive_months','top5_positive_symbol_share']),
             'Rule: short when factor residual one-minute tail rank is in its top decile but market-beta residual cross-sectional rank is in its third decile (r10 cell 92); retain the prior-20-session liquidity top decile. Fixed 30-minute horizon, one capital slot, no same-security overlap. Limits arrive 100 ms after each reference close and expire after 60 seconds. No price-offset optimization was performed.']
    lines += ['## Interpretation and remaining work',
      'The low-liquidity and low-trade-count VWAP bar leads failed their first quote probe: spreads were approximately 47–66 bp and forced unwinds erased the apparent edge. This failure occurred at millisecond arrival, not because of the one-minute sensitivity assumption.',
      'The liquid factor-disagreement short shrank from 22.7 bp per attempt in the initial 36-attempt quote sample to 2.03 bp per attempt across all 349 discovery attempts at +2 bp per side and 100 ms arrival. All attempts are quote-covered, with 292 attained entries, 270 limit exits and 22 forced exits, no download errors. Its additive return is 7.10%, daily-compounded return 6.43%, additive drawdown -9.59%, and 7/12 months are positive. The top five positively contributing symbols supply 70.4% of positive symbol contribution. At +5 bp per side the full rule loses 5.34% additive. This is a modest, cost-sensitive discovery edge, not a strong strategy. Sampling overstated it materially.',
      'Both additional hidden specialist probes also failed their primary +2 bp/100 ms quote tests: network-lead short -0.43 bp per attempt and session-low long -14.51 bp per attempt. Preserve them as informative failures rather than expanding losing probes indiscriminately. All four promising bar-only families tested so far have been downgraded by quote execution.',
      'Outstanding: additional distinct liquid mechanisms and conditional/specialist candidates from the full screened universe, combined conflict-aware allocation across mechanisms that survive, detailed price-path/exit experiments where warranted, nearby feature/region robustness, and replication only after a rule is frozen and access is explicitly authorized. No money printer has been established; no strategy is validated OOS.',
      '## Artifacts',
      '`global_screen.parquet`, `nominees.parquet`, `nominee_subgroups.parquet`, `specialist_universe.parquet`, `hidden_specialist_members.parquet`, `frozen_candidates.json`, `bar_bps_grid.csv`, `condition_grid.csv`, `condition_trade_ledgers.parquet`, `specialist_subset_definitions.json`, `hidden_replay/`, `quote_probe/`, `quote_full_factor_top10/`, `quote_hidden_probe/`, `RESEARCH_POLICY.json`.']
    report=OUT/'RESEARCH_RECORD.md';report.write_text('\n\n'.join(lines),encoding='utf-8');print(str(report))

if __name__=='__main__':main()
