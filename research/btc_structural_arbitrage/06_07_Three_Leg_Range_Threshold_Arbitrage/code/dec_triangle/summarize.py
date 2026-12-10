import csv,json,collections,datetime as dt,os,statistics,zipfile
O=os.path.dirname(__file__)
r={(x['session'],x['utc_hour']):x for x in map(json.loads,open(O+'/results.jsonl'))}
w=list(map(json.loads,open(O+'/wide_results.jsonl')))
for x in w:r[tuple(x['keys'][-1])]['results']=x['results'];r[tuple(x['keys'][-1])]['wide_window_hours']=x['window_hours']
meta={(x['session'],x['utc_hour']):x for x in map(json.loads,open(O+'/metadata_audit.jsonl'))}
cols=['session','utc_hour','status','raw_lines','relevant_deltas','gaps','gzip_error','metadata_truncated','seconds_replayed','matched_triples','wide_window_hours','bundles_6','entries_6','cost_6_usd','net_6_usd','max_clip_6','max_clip_cost_6_usd','bundles_7','entries_7','cost_7_usd','net_7_usd','max_clip_7','max_clip_cost_7_usd','combined_net_usd']
rows=[]; daily=collections.defaultdict(list)
for k,x in sorted(r.items(),key=lambda p:(p[0][1],p[0][0])):
 v=x.get('results',[[0]*6,[0]*6]);z=dict(session=k[0],utc_hour=k[1],status=x['status'],raw_lines=x.get('lines',0),relevant_deltas=x.get('updates',0),gaps=x.get('gaps',0),gzip_error=x.get('gzip_error',0),metadata_truncated=x.get('metadata_truncated',False),seconds_replayed=(x.get('last',0)-x.get('first',0))/1e9,matched_triples=x.get('metadata_triples',0),wide_window_hours=x.get('wide_window_hours',0),combined_net_usd=sum(y[3] for y in v)/100)
 for i,t in enumerate(v,6):
  z.update({f'bundles_{i}':t[0],f'entries_{i}':t[1],f'cost_{i}_usd':t[2]/100,f'net_{i}_usd':t[3]/100,f'max_clip_{i}':t[4],f'max_clip_cost_{i}_usd':t[5]/100})
 rows.append(z)
 if x['status']=='done':daily[k[1][:8]].append(z)
with open(O+'/hourly_final.csv','w',newline='') as f:
 c=csv.DictWriter(f,fieldnames=cols);c.writeheader();c.writerows(rows)
with open(O+'/daily_final.csv','w',newline='') as f:
 c=csv.writer(f);c.writerow(['utc_date','recorded_session_hours','distinct_utc_hours','actual_received_hours','net_6_usd','net_7_usd','combined_net_usd','bundles','entries','gross_cost_usd'])
 for k,v in sorted(daily.items()):c.writerow([k,len(v),len({x['utc_hour'] for x in v}),round(sum(x['seconds_replayed'] for x in v)/3600,6),round(sum(x['net_6_usd'] for x in v),2),round(sum(x['net_7_usd'] for x in v),2),round(sum(x['combined_net_usd'] for x in v),2),sum(x['bundles_6']+x['bundles_7'] for x in v),sum(x['entries_6']+x['entries_7'] for x in v),round(sum(x['cost_6_usd']+x['cost_7_usd'] for x in v),2)])
