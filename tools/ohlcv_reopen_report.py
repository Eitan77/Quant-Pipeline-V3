"""Evidence reconciliation for the reopened HF execution campaign."""
import json,hashlib,shutil
from pathlib import Path
import pandas as pd
from ohlcv_discovery_research import OUT

def mdtable(frame,columns):
    rows=['| '+' | '.join(columns)+' |','|'+'|'.join(['---']*len(columns))+'|']
    for z in frame[columns].itertuples(index=False,name=None):rows.append('| '+' | '.join(f'{v:.4f}' if isinstance(v,float) else str(v) for v in z)+' |')
    return '\n'.join(rows)

def main():
    new=OUT/'hf_random_execution_probe'
    assert (new/'COMPLETE.json').exists() and (new/'VENUE_QUEUE_COMPLETE.json').exists() and (new/'FAST_CYCLE_COMPLETE.json').exists()
    q=pd.read_csv(new/'venue_queue_grid.csv');fast=pd.read_csv(new/'fast_cycle_grid.csv');bar=pd.read_parquet(OUT/'hf_reopen/bar_account_grid.parquet')
    assert len(bar)==1120
    assert len(pd.read_parquet(OUT/'execution_inverted/bar_account_grid.parquet'))==112
    assert len(pd.read_parquet(OUT/'inverted_time_controls/bar_account_grid.parquet'))==448
    f=pd.read_parquet(new/'frozen_attempts.parquet')
    assert len(f)==192 and f.session_date.between('2025-05-01','2026-04-30').all()
    assert len(list((new/'venue_quotes').glob('*.parquet')))==384 and len(list((new/'trades').glob('*.parquet')))==384
    qualified=q[(q.latency_ms==100)&(q.quantity==100)&(q.covered==q.attempts)&(q.fills>=15)&(q.positive_months>=8)&(q.without_best3_fills>0)]
    fastqualified=fast[(fast.latency_ms==100)&(fast.quantity==100)&(fast.covered==fast.attempts)&(fast.fills>=15)&(fast.positive_months>=8)&(fast.without_best3_fills>0)]
    selected=q[(q.latency_ms==100)&(q.quantity==100)&(q.offset_bps==0)&(q.queue_model=='risk_averse')]
    fs=fast[(fast.latency_ms==100)&(fast.quantity==100)&(fast.offset_bps==0)&(fast.queue_model=='risk_averse')]
    old=pd.read_csv(OUT/'hf_broad_passive/inverted_venue_queue_grid.csv')
    endpoint=old[(old.latency_ms==100)&(old.quantity==100)&(old.anchor=='ownquote')&(old.offset_bps==0)&(old.queue_model=='risk_averse')&(old.gate=='all')]
    summary={'discovery':['2025-05-01','2026-04-30'],'internal_holdouts':False,'sealed_access':False,'reopened_bar_definitions':30,'new_bar_account_schedules':1680,'total_bar_account_schedules_with_previous_canonical':10024,'first_passive_attempts':196,'expanded_AMCR_attempts':133,'broad_hf_attempts':180,'hash_sample_actual_opposite_direction_funding_attempts':192,'hash_probe_venue_windows':384,'hash_probe_trade_windows':384,'qualified_hash_discovery_grid_rows':len(qualified),'qualified_hash_fast_cycle_rows':len(fastqualified),'live_strategy_promoted':False,'annual_quote_portfolio_claimed':False,'completion':'Bounded reopened mechanisms and execution diagnostics complete; not an assertion that every possible strategy is exhausted'}
    (OUT/'HF_REOPEN_COMPLETE.json').write_text(json.dumps(summary,indent=2))
    text=f'''# Reopened high-frequency research — 2026-10-07

The earlier stopping point was too narrow. The new run has genuine frequent states. Whether they become profitable strategies depends on fill-conditioned direction, price anchoring, queue progress, inventory time and capital selection. This campaign reopens those questions with public microstructure methods and direct quote/trade evidence. No frequent strategy has been promoted from a small sample.

No defensible profitable frequent strategy emerged from this expanded pass. The positive examples failed venue-aware execution or the corrected outcome-independent sample. The strongest fast-cycle result was essentially flat before costs and failed best-fill removal. These mechanisms do not justify further threshold tuning.

## New work and fixed hypotheses

The original family compression left 47 supported frequent variants untested. Twenty exact-feature/pair variants were frozen, without new fitted thresholds, and replayed through 1,120 full-year finite-capital schedules. All retain −1 through +5 bp actual limits, penny rounding, one/five sleeves, fresh/level signals and causal ranks. The strongest all-day bar account was still substantially negative; missing bar liabilities remain explicit, so these are screening accounts where incomplete rather than validated annual returns.

Four diverse mechanisms then received 180 full-year quote/trade attempts: upper 15-minute typical-volume balance, 5-minute rejection skew, 5-minute impact asymmetry and typical-anchor acceptance paired with volume balance. Original and opposite trade orientations were tested on the same frozen signals. Opposite direction means new entry/exit fills, not negating existing PnL. Two opposite-direction mechanisms received new GPU full-year account replay (112 schedules). The same four coarse clock buckets used earlier were applied once (448 schedules). This adds 1,680 schedules, bringing canonical old-plus-new account coverage to 10,024.

The whole May 2025–April 2026 year remains discovery. No internal holdout was created and May 2026 onward remained sealed. Full-year monthly comparisons, all gates and all strategy choices are discovery-selected.

## Online research applied

- [Cont, Kukanov and Stoikov: The Price Impact of Order Book Events](https://arxiv.org/abs/1011.6402): motivates measuring preactivation best-book flow rather than treating bar volume as signed order flow. A fixed five-second signed OFI gate was tested; invalid consecutive book states do not contribute flow.
- [Gould and Bonart: Queue Imbalance as a One-Tick-Ahead Price Predictor](https://arxiv.org/abs/1512.03492): motivates a fixed signed displayed-size imbalance gate and short post-fill midpoint markouts. Forecastability alone is not executable profit.
- [Lalor and Swishchuk: Market Simulation under Adverse Selection](https://arxiv.org/abs/2409.12721): motivates coupling fill selection to subsequent price behavior; raw unconditional returns and independent random fills are inadequate.
- [HftBacktest queue models](https://hftbacktest.readthedocs.io/en/latest/order_fill.html): motivates tail-only, uniform and all-front cancellation sensitivities, executed-volume de-duplication and a cap at remaining displayed depth. These are scenario models, not observed order identities.
- [Alpaca historical quote-size convention](https://docs.alpaca.markets/us/v1.1/changelog/marketdata-bid-and-ask-size-display-change): quote sizes switch from round lots to shares on November 3, 2025. The sampled AMCR data independently exhibits that unit step. Conversion is applied before quantity comparisons.

These public methods do not establish how Jane Street trades or provide a proprietary strategy.

## Passive execution audit

The earlier opposite-NBBO-cross test was too restrictive to reject every passive strategy: incoming trades may fill resting limits before the opposite quote crosses. The new brackets include quote crosses, eligible lit prints strictly through the limit, optimistic prints touching it, and one/100-share queue progress. CTA blank and UTP @ regular-sale conditions are supported; delayed/derivative/average-price trades and FINRA/market-independent prints are excluded from lit queue progress.

AMCR's range strategy became positive under optimistic touch fills. A fixed 133-attempt expansion retained positive gross results and nine positive months at the original 0 bp reference. At an own-side-quote reference, touch-only fills gave ten positive months. However, same-venue queue models, stricter fills, and forced-exit economics stayed negative. Positive touch performance does not establish that an order behind the displayed queue gets those profitable fills. An independently fixed fast cycle—15-second entry TTL, five seconds after actual fill, 15-second exit TTL—also failed AMCR. No further thresholds were fitted around it.

The venue-aware replay preserves bid/ask exchange identities, matches prints to the selected posting venue, classifies aggression from the strictly prior quote, prevents equal-timestamp double counting, and infers cancellation credit only across continuous same-venue/same-price book updates. One and 100 shares were tested. Forced 100-share exits in the latest hash probe require sufficient displayed opposite-side size; unresolved sized exits remain liabilities. Hidden queue, routing, venue disappearance and counterfactual impact are still unproven. NBBO crossing remains routed-attainability evidence, not a guarantee of odd-lot resting priority.

## Why a promising small probe did not justify an annual claim

Buying the upper-volume-balance state and shorting the low-impact-asymmetry state looked promising in the initial opposite-direction probe. The upper-volume-balance state survived trade-through and venue-aware queue tests. For example, the own-quote reference at 0 bp produced the following sample results before fees (not annual account returns):

{mdtable(endpoint,['rule','fills','mean_bps_per_attempt','positive_months','without_best3_fills'])}

But the probe was sampled from the old opposite-side bar-funded schedules and included first/last monthly opportunities. For upper volume balance, 26/46 sampled attempts occurred in opening/late buckets, versus 26/96 in the corrected hash-funded sample. Its full-year bar account and each fixed coarse-clock account were weak. Thus extrapolating the small positive probe would be invalid. The result prompted a sampling correction rather than a fitted clock boundary.

## Outcome-independent discovery-year execution sample

The replacement freezes eight attempts per discovery month for each actual recomputed opposite-direction funded schedule (192 total). Smallest SHA-256 hashes of schedule/date/security/minute/fixed salt determine inclusion; no outcome is consulted. This is a data-request budget device, not an internal holdout or an OOS test. Every attempt received venue-aware quotes and eligible trades: 384 windows of each type. Bar misses are included. Unknown arrival books and sized exit liabilities are reported, not assigned profits.

The table below uses the risk-averse queue scenario, 100 shares, 100 ms activation and 0 bp limits. Quote anchoring uses the known own-side bid/ask at each leg's activation; close anchoring uses the original completed raw trade close. Gates are known at placement and use only the five seconds before activation.

{mdtable(selected,['rule','anchor','gate','attempts','covered','fills','mean_bps_per_attempt','mean_bps_per_fill','positive_months','without_best3_fills'])}

The fixed short inventory cycle on the same hash-selected inputs gives:

{mdtable(fs,['rule','gate','attempts','covered','fills','mean_bps_per_attempt','mean_bps_per_fill','positive_months','without_best3_fills'])}

These tables summarize execution probes, not full-year account returns, frequency or drawdown. Only a full funded quote portfolio can establish those. A weak or uncovered scenario cannot be promoted by deleting its liabilities. Gross fill margins must still cover actual fees, borrow and sized execution costs; no maker rebate was invented.

Across the latest hash grid, {len(qualified)} 100-share rows met the exploratory criteria of complete coverage, at least 15 fills, eight positive discovery months and positive return after removing three best fills. The fixed fast-cycle grid had {len(fastqualified)} such rows. These thresholds identify follow-up candidates only; repeated discovery comparisons, correlated fills, small sample size and queue uncertainty preclude a live-strategy claim.

## Evidence and reproducibility

- hf_reopen/: 20 frozen omitted definitions, full-year grids, source-method notes and SAMPLE_GEOMETRY_AUDIT.json.
- passive_reopen/: 196-attempt trade/cross/touch audit and midpoint-versus-execution decomposition.
- hf_passive_expansion/: 133-attempt AMCR expansion, original/own-quote anchors, venue queues and fast inventory cycle.
- hf_broad_passive/: 180 attempts on four new mechanisms, both orientations, and venue-matched promising opposite-side probes.
- execution_inverted/: two recomputed opposite-direction GPU fill/account grids.
- inverted_time_controls/: four fixed clock controls per parent; junctions reuse read-only pools, without new matching or fitted minute boundaries.
- hf_random_execution_probe/: hash-frozen actual funding sample, complete venue quote/tape cache, passive brackets, sized venue queues and fast-cycle grid.
- frozen_source_reopen/: script snapshots and SHA-256 hashes.

Focused synthetic fixtures verified quote/touch/through distinctions, historical units, queue reservation and separate cancellation assumptions. Completion reconciles 20+2+8 account definitions with 1,120+112+448 schedules and all probe completion artifacts. No original pipeline numerical artifacts were rewritten. The prior REPORT.md remains the historical first campaign; this report supersedes its stopping decision and cross-only passive rejection scope.
'''
    (OUT/'HF_REOPEN_REPORT.md').write_text(text,encoding='utf-8')
    snap=OUT/'frozen_source_reopen';snap.mkdir(exist_ok=True);hashes={}
    for p in Path('tools').glob('ohlcv_*.py'):
        shutil.copy2(p,snap/p.name);hashes[p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
    (snap/'SHA256.json').write_text(json.dumps(hashes,indent=2))
    oldreport=OUT/'REPORT.md';prior=oldreport.read_text(encoding='utf-8');banner='> Reopened research supersedes the stopping decision and passive-execution scope below. See [HF_REOPEN_REPORT.md](HF_REOPEN_REPORT.md).\n\n'
    if not prior.startswith('> Reopened'):oldreport.write_text(banner+prior,encoding='utf-8')
    (OUT/'hf_reopen/REOPEN_STATUS.json').write_text(json.dumps(summary,indent=2))
    pointer=Path('docs/research/OHLCV_DISCOVERY_RESEARCH_20261007.md')
    pointer.write_text('# Full-year OHLCV research\n\nLatest: [reopened HF research]('+str(OUT/'HF_REOPEN_REPORT.md').replace('\\','/')+').\n\nThe first pass was reopened for omitted frequent variants, passive fills, venue queues, direction changes and sampling bias. Canonical total: 10,024 bar account schedules. No defensible profitable frequent strategy from the tested mechanisms. All data remains discovery through April 2026; later periods sealed.\n\nHistorical first campaign: ['+str(OUT/'REPORT.md')+']('+str(OUT/'REPORT.md').replace('\\','/')+'). Sparse G000 discovery lead and its limitations remain documented there.\n',encoding='utf-8')
    print(json.dumps(summary,indent=2));print('LATEST',OUT/'HF_REOPEN_REPORT.md')

if __name__=='__main__':main()
