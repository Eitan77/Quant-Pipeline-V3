"""Record the bounded higher-frequency restart without annualizing quote samples."""
import json
import pandas as pd
from intraday_structure_restart import D
from new_intraday_research import OUT
from new_intraday_report import table

def main():
    bar=pd.read_parquet(D/'bar_bps_grid.parquet')
    lines=['# Higher-frequency market-structure restart — 2026-10-05',
      'No convincing replacement was established. Recovery remains saved for later; no candidate was rescued with new ticker exclusions or extra optimized thresholds. A focused quote/trade feature scope is prepared in the project docs, but no replacement pipeline has been launched.',
      '## Evidence scope',
      'The earlier full evidence census covers all 6,210 new-run surfaces and all 31 targets. This restart adds 9,060 broad ordinary r5 neighboring regions over 1/2/3/5/10-minute horizons, followed by 373,117 populated same-cell cross-basis comparisons across all 117 features. Raw, beta-residual and factor-residual direction must agree; residual labels diagnose exposure, not executable hedged returns. Broad neighboring regions avoid tiny corner selection, while supported single-cell plateaus provide a check that broad averaging did not discard the only useful mechanisms.',
      'The broad-region screen found four supported cross-basis regions and one with at least ten positive months in every basis. At N>=20,000, >=100 securities and positive neighbor support, 92 all-feature cells exceed 1 bp in all bases; correlated tails/horizons were collapsed to distinct mechanisms. Lowering support to N>=5,000 while requiring >2 bp in every basis leaves 21 cells, all in the already investigated VWAP family. These are transparent screening thresholds, not a claim that smaller signals cannot be useful. There is no exhaustive simulation of every possible combination.',
      '## Frozen allocation replay',
      'Five distinct mechanisms were replayed with 1/5/10 slots, causal prior-session liquidity ranking and security conflicts. No symbol whitelist or extra one-minute entry delay was used. The table below uses completed-bar references and the exact per-side price grid. It is a diagnostic, not verified account profit.',
      table(bar[(bar.slots==1)&bar.bps_per_side.isin([0,2])],['candidate','bps_per_side','trades','trades_per_session','mean_trade_bps','positive_months'])]
    summaries=[]
    for folder in ['quote_probe','quote_other','quote_expanded']:
        p=D/folder;proof=json.loads((p/'coverage.json').read_text());q=pd.read_parquet(p/'quote_detail.parquet')
        assert not proof['errors'] and q.covered.all()
        assert proof['sample_attempts']==q.trade_id.nunique()
        s=pd.read_parquet(p/'quote_grid.parquet');summaries.append(s.assign(cohort=folder))
        lines += [f'## {folder}: frozen quote attempts',
          f'{proof["sample_attempts"]} fully covered attempts, {proof["windows"]} endpoint windows, zero unresolved retrieval errors. Initial probes use three chronological attempts per discovery month. Expansion uses twelve per month and preserves the same rule; no trades are chosen by their returns. Cohorts overlap and must not be added as independent evidence.',
          table(s[(s.latency_ms==100)&s.bps_per_side.isin([0,2,5])],['candidate','bps_per_side','attempts','entries','forced_exits','mean_bps_per_attempt','median_arrival_spread_bps'])]
    s=pd.concat(summaries,ignore_index=True);s.to_csv(D/'ALL_QUOTE_COHORTS.csv',index=False)
    immediate=pd.read_csv(D/'immediate_quote_summary.csv')
    lines += ['## Immediate crossing control',
      table(immediate[(immediate.latency_ms==100)&(immediate.extra_adverse_bps_per_side==0)],['source','candidate','attempts','covered','mean_bps_per_attempt']),
      'Network-follow short: +7.825 bp at +2 limits in 36 attempts became -6.046 bp in 144; every expanded limit setting is negative. Immediate crossing is -3.841 bp before extra stress. Drop this lead.',
      'Residual/trade-count long: 7,061 accepted one-position bar trades, 28.13/day, 282 symbols, gross +1.251 bp/trade and 11 positive months. The +5.764 bp +2-limit result in 36 quotes became -1.848 bp in 144; all expanded limit settings are negative. Immediate crossing is -4.650 bp before extra stress. Frequency and gross consistency alone did not produce executable profit. Drop this lead.',
      'Shock/range short is marginal in its 36-attempt primary limit sample (+1.322 bp), loses on immediate crossing (-0.241 bp), and fails +3/+4/+5 offsets. Upper-VWAP short and shock/market-volatility short lose throughout their 36-attempt limit grids. These weak or negative outcomes do not justify enlarging the filter search.',
      '## Execution boundaries and next step',
      'Primary latency 100 ms, sensitivities 25/250 ms; limit settings -1/0/1/2/3/4/5 bp per side. Both limit references are frozen completed closes. Pending orders expire after 60 seconds; missed entries are retained at zero, and attained positions with missed limit exits incur forced quote unwind proxies. No extra fees/borrow are included. Quote-cross attainability does not model incoming-aggressor passive fills, queue priority or full-size capacity. Real signal publication latency is still assumed, not measured.',
      'The useful bounded broad short-hold restart is complete without a promotable winner. This does not prove every possible maker strategy fails or every conceivable rule has been tried. Prefer materially new observables over increasingly specific bar-proxy combinations. The existing canonical quote lake has 924,429 discovery windows over 106 symbols and 251 sessions; median window is 10 seconds and maximum 40 seconds. Selected execution windows do not establish continuous feature coverage. No trades directory is present in the inspected canonical raw stocks root; other roots have not been exhaustively searched. A full quote/trade feature run needs input readiness first.',
      'All work stays within discovery 2025-05-01 through 2026-04-30. Later replication and holdout remain sealed; no live orders were placed. Artifacts: SEARCH_CONTRACT.json, broad_region_screen.parquet, broad_region_monthly.csv, all_feature_basis_agreement.parquet, moderate_support_basis_agreement.parquet, frozen_candidates.json, bar_trade_ledgers.parquet, quote cohort detail/coverage, immediate_quote_summary.csv and NEXT_FEATURE_DATA_READINESS.json.']
    (D/'REPORT.md').write_text('\n\n'.join(lines),encoding='utf-8')
    status={'status':'bounded broad higher-frequency restart complete; no promotable replacement','cross_basis_cells_reviewed':373117,'broad_regions':9060,'distinct_rules_replayed':5,'dropped':[x['name'] for x in json.loads((D/'frozen_candidates.json').read_text())],'execution_replay_exhaustive':False,'new_feature_scope_prepared':True,'new_pipeline_launched':False,'continuous_microstructure_input_ready':False,'sealed_access':False}
    (D/'RESEARCH_STATUS.json').write_text(json.dumps(status,indent=2))
    policy=json.loads((OUT/'RESEARCH_POLICY.json').read_text());policy['status']=status['status'];policy['higher_frequency_restart_report']='structure_restart/REPORT.md';(OUT/'RESEARCH_POLICY.json').write_text(json.dumps(policy,indent=2))
    print(D/'REPORT.md')

if __name__=='__main__':main()
