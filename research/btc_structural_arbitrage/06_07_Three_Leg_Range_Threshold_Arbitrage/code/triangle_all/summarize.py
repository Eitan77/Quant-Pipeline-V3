import csv,datetime as dt,collections,json,glob,os,sys,statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parent
D={r['event']:r for r in map(json.loads,open(ROOT/'all_depth.jsonl'))}
scenarios=[(250,1,1),(250,1,10),(250,1,100),(250,1,10**9),(250,6,100),(250,6,10**9),(2000,1,100),(2000,1,10**9)]
fields=['bundles','entries','gross_cost_cents','net_profit_cents','largest_clip_cost_cents','largest_clip_bundles']
coverage=collections.defaultdict(lambda:[0,0,0,0,0,0]); month=collections.defaultdict(lambda:[0]*8);day=collections.defaultdict(lambda:[0]*8); rows=[]
for e,r in sorted(D.items()):
 date=dt.datetime.strptime(e[:7],'%y%b%d').date().isoformat(); m=date[:7]; w='wide' if e[-2:]=='17' else 'standard'
 for k in [(m,'all'),(m,w)]:
  c=coverage[k];c[0]+=1;c[1]+=r['raw'];c[2]+=r['bad'];c[3]+=r['errors'];c[4]+=r['triples'];c[5]+=r['active']>0
 rr={tuple(a[:4]):a[4:] for a in r['results']}
 for age,edge,cap in scenarios:
  vals=[rr.get((age,edge,cap,f),[0]*6) for f in (6,7)];combined=[sum(v[i] for v in vals) if i<4 else max(v[i] for v in vals) for i in range(6)]
  for fam,v in zip(('6','7','combined'),vals+[combined]):
   rows.append([e,date,w,age,edge,'uncapped' if cap==10**9 else str(cap),fam,*v])
   for target,keys in [(month,[(m,'all',age,edge,cap,fam),(m,w,age,edge,cap,fam)]),(day,[(date,'all',age,edge,cap,fam)])]:
    for key in keys:
     y=target[key];y[:4]=[y[i]+v[i] for i in range(4)];y[4]=max(y[4],v[4]);y[5]=max(y[5],v[5]);y[6]+=v[0]>0;y[7]=max(y[7],v[2])
with open(ROOT/'hourly_results.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['event','settlement_date','range_grid_class','max_quote_age_ms','min_net_edge_cents','max_bundle_clip','family',*fields]);w.writerows(rows)
for name,table,period in [('monthly_summary',month,'month'),('daily_summary',day,'settlement_date')]:
 with open(ROOT/(name+'.csv'),'w',newline='') as f:
  w=csv.writer(f);w.writerow([period,'grid_class','max_quote_age_ms','min_net_edge_cents','max_bundle_clip','family',*fields,'positive_expirations','largest_expiration_cost_cents']);
  for k,v in sorted(table.items()):w.writerow([*k[:4],'uncapped' if k[4]==10**9 else str(k[4]),k[5],*v])
with open(ROOT/'coverage.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['month','grid_class','expirations','raw_snapshot_rows','invalid_books','read_errors','matched_triangles','expirations_with_candidates']);w.writerows([*k,*v] for k,v in sorted(coverage.items()))
with open(ROOT/'archives.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['archive','size_bytes']);w.writerows([os.path.basename(p),os.path.getsize(p)] for p in sorted(glob.glob('/mnt/data/*snapshots*.zip')))
print('unique completed',len(D),'coverage',[(k,v) for k,v in sorted(coverage.items()) if k[1]=='all'])
for m in sorted(set(k[0] for k in month)):
 print('\n',m)
 for age,edge,cap in [(250,1,100),(250,1,10**9),(250,6,100),(250,6,10**9),(2000,1,100),(2000,1,10**9)]:
  print(age,edge,cap,[(fam,month[m,'all',age,edge,cap,fam]) for fam in ['6','7','combined']])
 for cap in (100,10**9):
  ds=[v[3]/100 for k,v in sorted(day.items()) if k[0].startswith(m) and k[2:]==(250,1,cap,'combined')];print('daily',cap,len(ds),sum(v>0 for v in ds),statistics.mean(ds),statistics.median(ds),min(ds),max(ds))
