import csv,json,datetime as dt,collections,statistics
from pathlib import Path
root=Path(__file__).resolve().parent
old={r['event']:r for r in map(json.loads,open(root.parent/'triangle_all/all_depth.jsonl'))}
new={r['event']:r for r in map(json.loads,open(root/'any.jsonl'))}
months=collections.defaultdict(lambda: [0]*13); days=collections.defaultdict(lambda:[0]*5);rows=[]
for e,r in sorted(new.items()):
 d=dt.datetime.strptime(e[:7],'%y%b%d').date().isoformat(); m=d[:7]
 n={a[3]:a[4:] for a in r['results']}; o={a[3]:a[4:] for a in old[e]['results'] if a[:3]==[250,1,10**9]}
 a,b=[n.get(k,[0]*6) for k in (6,7)]; oa,ob=[o.get(k,[0]*6) for k in (6,7)]
 p=a[3]+b[3]; op=oa[3]+ob[3]; q=a[0]+b[0]; oq=oa[0]+ob[0]
 rows.append([e,d,r['raw'],r['bad'],r['errors'],a[0],b[0],a[1],b[1],a[2]+b[2],a[3],b[3],p,op,oq,max(a[4],b[4]),max(a[5],b[5])])
 v=months[m]; vals=[1,r['raw'],r['bad'],r['errors'],a[0],b[0],a[1]+b[1],a[2]+b[2],a[3],b[3],op,oq,int(p>0)]
 for i,x in enumerate(vals):v[i]+=x
 v=days[d]; v[0]+=1;v[1]+=p;v[2]+=op;v[3]+=q;v[4]+=oq
with open(root/'hourly.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['event','settlement_date','raw_rows','invalid_books','read_errors','bundles_6','bundles_7','entries_6','entries_7','gross_cost_cents','profit_6_cents','profit_7_cents','profit_combined_cents','old_profit_combined_cents','old_bundles','max_clip_cost_cents','max_clip_bundles']);w.writerows(rows)
with open(root/'daily.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['date','expirations','profit_cents','old_profit_cents','bundles','old_bundles']);w.writerows([d,*v] for d,v in sorted(days.items()))
with open(root/'monthly.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['month','expirations','raw_rows','invalid_books','read_errors','bundles_6','bundles_7','entries','gross_cost_cents','profit_6_cents','profit_7_cents','old_profit_cents','old_bundles','positive_expirations','profit_combined_usd','profit_per_expiration_usd','normalized_720_usd']);
 for m,v in sorted(months.items()):
  p=(v[8]+v[9])/100; op=v[10]/100; nd=sum(k.startswith(m) for k in days); pd=sum(k.startswith(m) and x[1]>0 for k,x in days.items());print(m,'n',v[0],'old',op,'new',p,'6',v[8]/100,'7',v[9]/100,'perhour',p/v[0],'normalized',720*p/v[0],'bundles',v[4]+v[5],'positive',v[-1],'days',pd,nd,'rows',v[1],'bad/errors',v[2:4]);w.writerow([m,*v,p,p/v[0],720*p/v[0]])
print('TOTAL',len(new),'expected',len(old),'missing',len(set(old)-set(new)))
