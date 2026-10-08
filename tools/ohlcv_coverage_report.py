"""Reconcile the completed mechanism-level research pass."""
import json,hashlib
from pathlib import Path
import pandas as pd
from ohlcv_coverage_research import BASE,OUT,ROOT

def main():
    inventory=pd.read_csv(OUT/'mechanism_inventory.csv').fillna('');spec=json.loads(Path('src/quant_pipeline/features/ohlcv_intraday_states/spec.json').read_text())
    assert set(inventory[inventory.feature_b==''].feature_a)=={z['id'] for z in spec['features']}
    assert set(zip(inventory[inventory.feature_b!=''].feature_a,inventory[inventory.feature_b!=''].feature_b))=={(z['a'],z['b']) for z in spec['pairs']}
    marker=json.loads((ROOT/'EVIDENCE_COMPLETE.json').read_text());assert marker['status']=='complete' and not marker['replication_accessed'] and not marker['final_holdout_accessed']
    raw=json.loads((OUT/'RAW_CENSUS_COMPLETE.json').read_text());oriented=json.loads((OUT/'ORIENTED_CENSUS_COMPLETE.json').read_text());parity=json.loads((OUT/'REFERENCE_PARITY.json').read_text());assert parity['rules']==24 and max(parity['errors'].values())<1e-8
    grids=[];rules=[];receipts={}
    for folder in ['coverage_exhaustion','coverage_frequency_controls','coverage_growth_control']:
        dest=BASE/folder;r=json.loads((dest/'BAR_REPLAY_COMPLETE.json').read_text());assert r['discovery_sessions']==251 and not r['sealed_access'];receipts[folder]=r
        g=pd.read_parquet(dest/'bar_account_grid.parquet');assert len(g)==r['schedules']==r['rules']*7;g['campaign']=folder;grids.append(g)
        for s in json.loads((dest/'frozen_bar_rules.json').read_text()):rules.append(dict(rule=s['name'],mechanism=s['feature_a']+'|'+(s['feature_b'] or ''),campaign=folder))
    allgrid=pd.concat(grids,ignore_index=True).merge(pd.DataFrame(rules),on=['rule','campaign'])
    grouped=allgrid.groupby('mechanism').agg(execution_schedules=('key','size'),maximum_bar_screening_return=('compound_return','max'),positive_bar_schedules=('compound_return',lambda z:int((z>0).sum())))
    coverage=inventory.merge(grouped,on='mechanism',how='left')
    assert coverage.execution_schedules.notna().all();coverage.to_csv(OUT/'MECHANISM_DISPOSITIONS.csv',index=False)
    triage=json.loads((BASE/'coverage_quote_triage/QUOTE_PROBE_COMPLETE.json').read_text());full=json.loads((BASE/'coverage_breakout_full/QUOTE_PROBE_COMPLETE.json').read_text());passive=json.loads((BASE/'coverage_passive_controls/VENUE_QUEUE_COMPLETE.json').read_text())
    assert triage['attempts']==995 and triage['windows']==1904 and not triage['errors'];assert full['attempts']==861 and full['windows']==1716 and not full['errors'];assert passive['attempts']==220 and passive['windows']==440
    funded=pd.read_csv(BASE/'coverage_breakout_full/funded_quote_accounts.csv');base=funded[(funded.latency_ms==100)&(funded.offset_bps==0)].iloc[0];assert base.missing_liabilities==0
    queue=pd.read_csv(BASE/'coverage_passive_controls/venue_queue_grid.csv');eligible=queue[(queue.covered==queue.attempts)&(queue.fills>=15)&(queue.positive_months>=8)&(queue.without_best3_fills>0)&queue.queue_model.eq('risk_averse')&(queue.quantity==100)];assert eligible.empty
    sources=['ohlcv_coverage_research.py','ohlcv_coverage_execution.py','ohlcv_coverage_price_batch.py','ohlcv_coverage_controls.py','ohlcv_coverage_growth.py','ohlcv_coverage_followup.py','ohlcv_coverage_passive.py','ohlcv_coverage_quote_account.py','ohlcv_coverage_report.py','ohlcv_bar_research.py','ohlcv_quote_research.py','ohlcv_queue_research.py','ohlcv_passive_research.py','new_intraday_quotes.py']
    meta=dict(status='complete',scope='Recorded new-run mechanisms and the fixed research controls documented in REPORT.md',run=ROOT.name,discovery=['2025-05-01','2026-04-30'],internal_holdouts=False,sealed_access=False,features=61,pairs=574,mechanisms_with_execution_controls=635,raw_cell_horizons=raw['raw_cell_horizons'],direction_definitions=oriented['definitions'],direction_cell_horizons=oriented['cell_horizons'],fixed_execution_rules=sum(r['rules'] for r in receipts.values()),fixed_execution_schedules=sum(r['schedules'] for r in receipts.values()),reference_schedules=168,quote_triage_attempts=995,quote_triage_windows=1904,full_year_new_lead_attempts=861,full_year_new_lead_windows=1716,passive_attempts=220,passive_windows=440,robust_frequent_strategy_found=False,strategy_promoted=False,intraday_risk_marks_incomplete=int(base.missing_marks),source_sha256={s:hashlib.sha256((Path('tools')/s).read_bytes()).hexdigest() for s in sources})
    (OUT/'RESEARCH_COVERAGE_COMPLETE.json').write_text(json.dumps(meta,indent=2))
    report=f'''# Complete research pass: new OHLCV intraday run

**Outcome: no robust frequent strategy.** The broader research found additional plausible candidates, including a new positive quote sample, but the full-year follow-up and concentration checks did not establish a defensible winner. The earlier sparse retest lead remains fragile; its existing full-year quote evidence is retained rather than rerun or presented as a new finding.

## Reconciled coverage

The inventory matches the run's frozen specification exactly: **61 features, 574 pairs, 635 mechanisms**, covering all 251 discovery sessions from May 2025 through April 2026. The entire year was used for discovery. No internal holdouts or later sealed data were accessed.

- Reused the immutable complete distribution census: **480,667 raw cell-horizon rows**, with corresponding benchmark-excess returns, across recorded coarse/fine grids and tails. Empty states remain represented by the original run completion evidence.
- Checked monthly support and stock breadth for **9,082 supported descriptive states**; 4,291 had broad temporal and stock support. Froze 628 representatives spanning 317 mechanisms, without a global top-N or family-compression cutoff. Weak parent singles did not disqualify interactions.
- Added causal event-direction analysis for **all 278 event-related pairs and 21 event features**: 345 direction definitions and **49,230 cell-horizon rows**. Both directions were evaluated when two different event anchors occurred in a pair. First-entry responses were measured separately from repeated observations. This produced 123 further fixed candidates.
- Ran **751 fixed candidate definitions**, each with one five-sleeve allocation, fresh entries, prior-session liquidity priority, and all actual limit offsets **−1, 0, 1, 2, 3, 4, 5 bp**. Positive offsets are price concessions and negative offsets seek improvement; they are not fee deductions.
- Ran **635 frequent controls**, one for every feature/pair, with a fixed five-minute horizon and the highest-population coarse state. These controls have **no minimum-edge or month gate**. All were negative across the requested offsets. This separately checks the concern that small gross signals could work with better execution.
- Checked one growing, direction-correct shock-retention mechanism at fixed 30- and 60-minute horizons. Both remained negative; no intermediate times were fitted.
- Total: **1,388 fixed definitions and 9,716 execution schedules**. The numerical implementation reconciles against 168 independently generated reference schedules, including a frequent negative control, tails, and oriented events; maximum return/mean discrepancy is below 1e-8.

Selection remains discovery-selected. Overlapping observations and correlated feature variants were not treated as independent significance evidence. No weak rule received iterative thresholds, fitted date exclusions, or a sequence of rescue filters.

## Execution and direct investigations

Most candidate accounts were negative throughout the execution range: 656 of the initial 751 definitions. Twenty-three candidates had sufficient positive bar evidence and tail resilience to justify direct quote triage. None of those reached five funded fills per session under the fixed account.

The triage used **995 outcome-independent hash-selected attempts across discovery months**, and **1,904 complete endpoint quote windows**, including missed bar orders. It was a request-budget sample, not a held-out period. All seven offsets and 100/250 ms arrivals were tested. The final acquisition has zero request errors; transient rate-limited downloads were resumed serially from verified caches.

Benchmark attribution was also inspected. It uses the original signal-close benchmark labels, so it is a diagnostic of market exposure rather than a hedged execution backtest. It did not supply a broad, tail-resilient rescue of a failed quote candidate. The earlier specialist census, corrected raw dollar-liquidity ranking, and prior quote/tape triage remain complementary evidence in the parent campaign's REPORT.md and HF_REOPEN_REPORT.md.

### New lead expanded to the whole year

**C0045:** buy the top 10% cross-sectional rank of `frozen_break_accept_20m` when `high_activity_low_progress_5m` is in its 60–80% rank bin; 15-minute signal-anchored exit. These are completed-minute eligible-stock ranks, not historical stock percentiles or absolute economic thresholds. Trade direction is long for this descriptive rule; no event-direction filter was fitted afterward.

Its initial quote sample looked interesting: +12.96 bp per fill at −1 bp, eight positive sample months, and a positive sum after removing the three largest fills. That justified expanding the unchanged rule to **all 861 available fresh signals** and **1,716 quote windows**, then allocating capital chronologically from actual quote fill/exit times. Four additional bar signals fail the explicit exchange-close guard including cancellation latency.

Across all signals, quote returns weakened to −0.94 bp per fill at −1 bp and −1.07 bp at 0 bp. The fixed capital priority improves the accepted subset, but the result remains small and concentrated:

| 100 ms, five sleeves | −1 bp | 0 bp |
|---|---:|---:|
| Gross compounded return | +1.41% | +1.47% |
| Funded fills | 344 | 404 |
| Fills per session | 1.37 | 1.61 |
| Positive months | 6 | 8 |
| Daily-close drawdown | −0.92% | −0.73% |
| Return excluding five best days | **−0.59%** | **−1.15%** |

The −1 and 0 bp accounts have zero unresolved quote liabilities. Minute-marked drawdowns on known marks are about −1.52% and −1.35%; three and six valuation marks are missing, so these are not complete intraday risk certifications. Higher concessions weaken the results, with unresolved liabilities explicitly retained where present. Costs are gross: fees/borrow are not deducted, and displayed crossing does not prove routing or size capacity. There is insufficient margin or concentration resilience to promote this rule.

### Passive-fill treatment

Five distinct surviving mechanism types received venue-aware quote and tape checks: core acceptance/low-progress context, dwell/retest, sparse retest, short-horizon impact, and direction-oriented participation. **220 fixed hash attempts and 440 endpoint windows** were checked with 1/100-share quantities, close/own-quote anchors, 100/250 ms arrivals, all seven offsets, and risk-averse/uniform/all-front queue assumptions. The pre-existing positive-OFI and imbalance gates were sensitivity controls, not fitted thresholds.

Queue credit requires venue-matched eligible lit prints, strictly prior quote classification, and cancellation accounting that avoids counting executions twice. Historical quote-size units are corrected. Hidden order identities, impact and routing remain unobserved.

**No 100-share risk-averse row** had full sample coverage, at least 15 fills, eight positive months and a positive sum after removing the best three fills. Some sparse retest results remain positive but have only four positive sample months. Thin positive maker samples were not extrapolated into annual profit. Existing full-year sparse-retet evidence remains in the earlier campaign; no frequent core was found.

## Completion and stopping decision

This completion covers every recorded feature and pair, every original positive-data surface, causal orientation of every event-related pair, a frequent execution control for every mechanism, the supported finite-capital candidates, quote triage, the full-year new-lead follow-up, and the bounded passive/longer-hold controls above. **MECHANISM_DISPOSITIONS.csv** records coverage for every mechanism. Earlier complete specialist, quote and queue investigations are reused with their limitations preserved.

The useful next step is a different data/feature run. Further date, symbol, bin, ranking or exit tuning of these weak implementations would spend the discovery year to fit a result rather than establish a new mechanism.

Evidence: RAW_CENSUS_COMPLETE.json, ORIENTED_CENSUS_COMPLETE.json, raw_coverage.csv, oriented_all_states.parquet, REFERENCE_PARITY.json, RESEARCH_COVERAGE_COMPLETE.json; sibling coverage_frequency_controls/, coverage_growth_control/, coverage_finalists/, coverage_quote_triage/, coverage_breakout_full/, coverage_passive_controls/. The original run artifacts remain immutable and later periods remain sealed.
'''
    (OUT/'REPORT.md').write_text(report,encoding='utf-8');print(json.dumps({k:meta[k] for k in ['status','features','pairs','fixed_execution_schedules','robust_frequent_strategy_found','sealed_access']}))

if __name__=='__main__':main()
