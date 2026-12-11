import csv, json, collections, pathlib, math
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
root=Path(__file__).parent
cfg=json.loads((root/'fee_config.json').read_text()); rows=[json.loads(l) for l in (root/'fee_results.jsonl').read_text().splitlines()]; rows.sort(key=lambda r:(r['utc_hour'],r['first'],r['session']))
old=[json.loads(l) for l in (root.parent/'capdiag'/'fee_results.jsonl').read_text().splitlines()] if (root.parent/'capdiag'/'fee_results.jsonl').exists() else []
controls=0
for a,b in zip(rows,old):
 assert (a['session'],a['utc_hour'])==(b['session'],b['utc_hour'])
 for j,oi in enumerate([11,12,13,14,15,16,17,18,8,9,10]):
  assert a['scenarios'][33+j][1:]==b['scenarios'][oi][1:],(a['utc_hour'],j)
  assert a['audit'][33+j]==b['audit'][oi],(a['utc_hour'],j)
  controls+=1
hours=len(set(r['utc_hour'] for r in rows));dates=sorted(set(r['utc_hour'][:8] for r in rows)); raw=sum(r['lines'] for r in rows); recorded=sum(r['last']-r['first'] for r in rows)/3.6e12
print(f'{len(rows)} segments, {hours} UTC hours, {recorded:.8f} recorded hours, {raw:,} messages, {controls} exact 8ms controls')
result=[]
for i,c in enumerate(cfg):
 ss=[r['scenarios'][i] for r in rows]; aa=[r['audit'][i] for r in rows]; cap=c['capital_usd']; tot=sum(s[2] for s in ss)/10000
 ds=collections.defaultdict(int); hs=collections.defaultdict(int)
 for r,s in zip(rows,ss):ds[r['utc_hour'][:8]]+=s[2];hs[r['utc_hour']]+=s[2]
 cur=hi=dd=0
 for t,p in sorted(hs.items()):cur+=p;hi=max(cur,hi);dd=max(dd,hi-cur)
 def st(j):return sum(s[4][j]+s[5][j] for s in ss)
 minfloor=min(a[1] for a in aa)/10000; peak=max(a[3] for a in aa)/10000
 if cap:assert peak<=cap and min(a[5] for a in aa)>=0
 assert sum(s[2] for s in ss)==rows[-1]['account_cum'][i]
 result.append(dict(capital_usd=cap,latency_ms=c['delay_ms'],variant=c['variant'],segments=len(rows),recorded_hours=recorded,net_settlement_floor_usd=tot,return_pct=100*tot/cap if cap else '',positive_dates=sum(v>0 for v in ds.values()),positive_hours=sum(v>0 for v in hs.values()),negative_hours=sum(v<0 for v in hs.values()),hourly_floor_drawdown_usd=dd/10000,min_intrasegment_floor_usd=minfloor,worst_intrasegment_exposure_pct=-100*minfloor/cap if cap else '',max_intrasegment_floor_decline_usd=max(a[2] for a in aa)/10000,peak_committed_usd=peak,attempts=st(0),full=st(1),partial=st(2),none=st(3),unknown=st(4),requested=st(5),matched=st(6),fees_usd=st(10)/10000,rescues=st(13),unresolved=st(14),capital_blocks=sum(a[4] for a in aa),**{d:ds[d]/10000 for d in dates}))
with (root/'summary.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(result[0]));w.writeheader();w.writerows(result)
caps=[50,100,250,500,1000,2500,5000,10000,15000,20000,0]; delays=[1,3,5,8,10,12,15,20,25]; lookup={(r['capital_usd'],r['latency_ms']):r for r in result}
for typ,key,title in [('profit','net_settlement_floor_usd','Net simulated profit ($)'),('return','return_pct','Return on allocated capital (%)'),('exposure','worst_intrasegment_exposure_pct','Worst conditional intrasegment exposure (% of capital)')]:
 cc=caps if typ=='profit' else caps[:-1]; arr=np.array([[lookup[(c,d)][key] for d in delays] for c in cc],float)
 fig,ax=plt.subplots(figsize=(13,8.1));fig.patch.set_facecolor('#ffffff');ax.set_facecolor('#ffffff')
 if typ=='exposure': im=ax.imshow(arr,cmap='YlOrRd',aspect='auto',vmin=0,vmax=max(10,np.max(arr)));norm=im.norm
 else:
  # Symmetric log compression of large P&L cells to make small values visibly distinguishable. Tick labels remain in original units.
  from matplotlib.colors import SymLogNorm
  linthresh=10 if typ=='profit' else 2
  norm=SymLogNorm(linthresh=linthresh,vmin=-max(abs(arr.min()),linthresh),vmax=max(arr.max(),linthresh),base=10)
  # Use a zero-centered diverging scale with symmetric limits; contrast of small-account cells preserved by log scaling.
  mx=max(abs(arr.min()),abs(arr.max()),linthresh);norm=SymLogNorm(linthresh=linthresh,vmin=-mx,vmax=mx,base=10)
  im=ax.imshow(arr,cmap='RdYlGn',aspect='auto',norm=norm)
 for i in range(len(cc)):
  for j in range(len(delays)):
   v=arr[i,j];rgba=im.cmap(norm(v)); lum=.2126*rgba[0]+.7152*rgba[1]+.0722*rgba[2]
   label=(('−' if v<0 else '')+'$'+f'{abs(v):,.0f}') if typ=='profit' else (('−' if v<0 else '')+f'{abs(v):.1f}%')
   ax.text(j,i,label,ha='center',va='center',fontsize=11,color='white' if lum<.47 else '#1b2330',fontweight='medium')
 ax.set_xticks(range(len(delays)),[f'{d} ms' for d in delays]);ax.set_yticks(range(len(cc)),['Unlimited' if not c else f'${c:,}' for c in cc]);ax.tick_params(length=0,labelsize=11);ax.set_xlabel('Fixed latency per modeled hop',labelpad=13);ax.set_ylabel('Fixed trading capital cap',labelpad=13)
 ax.set_xticks(np.arange(-.5,len(delays),1),minor=True);ax.set_yticks(np.arange(-.5,len(cc),1),minor=True);ax.grid(which='minor',color='white',linewidth=1.3);ax.tick_params(which='minor',bottom=False,left=False)
 for s in ax.spines.values():s.set_visible(False)
 fig.suptitle(title,fontsize=20,fontweight='bold',x=.13,ha='left',y=.967);fig.text(.13,.918,f'BTC #6/#7 proportional allocation | {len(rows)} L2 segments · {recorded:.2f} recorded hours · {len(dates)} UTC dates',fontsize=11,color='#49556a');fig.text(.13,.04,'After modeled fees and rescue costs. Fixed $15k proportional reference, 15-min settlement release. In-sample simulation; no live fills.',fontsize=9,color='#49556a')
 cb=fig.colorbar(im,ax=ax,pad=.025,shrink=.83);cb.ax.tick_params(labelsize=9);fig.subplots_adjust(left=.13,right=.96,top=.86,bottom=.115);fig.savefig(root/f'{typ}_heatmap.png',dpi=170,bbox_inches='tight');plt.close(fig)
 print(typ);print('capital,'+','.join(map(str,delays)))
 for c,v in zip(cc,arr):print(str(c)+','+','.join(f'{x:.2f}' for x in v))
