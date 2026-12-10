from pathlib import Path
s=Path('/mnt/data/dec_triangle/replay.cpp').read_text()
s=s.replace('struct Book{array<ll,101> obs[2]{},rem[2]{};int best[2]={0,0},obest[2]={0,0};bool valid=false;vector<int> adj;};','''constexpr int N=6; const ll delay[N]={0,10000000,25000000,50000000,100000000,250000000};
struct Book{array<ll,101> obs[2]{},rem[N][2]{};int best[N][2]{},obest[2]={0,0};bool valid=false;vector<int> adj;};''')
s=s.replace('Tot totals[2];','''Tot totals[N][2];struct Clip{ll q;array<int,3> p;};struct Order{ll due;int k,v;vector<Clip> clips;};struct Cmp{bool operator()(const Order&a,const Order&b)const{return a.due>b.due;}};priority_queue<Order,vector<Order>,Cmp> pending;vector<array<bool,N>> busy;
struct Risk{ll attempts=0,full=0,partial=0,none=0,unknown=0,requested=0,matched=0,unmatched=0,spend=0,floor=0,matchedpnl=0;}; Risk risk[N][2];''')
a=s.index('void rebest(');b=s.index('int id(',a)
s=s[:a]+'''void rebest(Book& b,int v,int s){int p=b.best[v][s];while(p&&b.rem[v][s][p]<100)p--;b.best[v][s]=p;}
void setlevel(Book&b,int s,int p,ll q){if(p<1||p>99)return;ll diff=q-b.obs[s][p];b.obs[s][p]=q;if(q>0&&p>b.obest[s])b.obest[s]=p;else if(p==b.obest[s]&&q==0){while(b.obest[s]&&b.obs[s][b.obest[s]]==0)b.obest[s]--;}
for(int v=0;v<N;v++){b.rem[v][s][p]=max(0LL,b.rem[v][s][p]+diff);if(b.rem[v][s][p]>=100&&p>b.best[v][s])b.best[v][s]=p;else if(p==b.best[v][s]&&b.rem[v][s][p]<100)rebest(b,v,s);}}
'''+s[b:]
s=s.replace('b.rem[s].fill(0);b.best[s]=0;', 'for(int v=0;v<N;v++){b.rem[v][s].fill(0);b.best[v][s]=0;}')
s=s.replace('void clearall(){','''void cancelpending(){while(!pending.empty()){auto &o=pending.top();risk[o.v][tris[o.k].typ].unknown++;busy[o.k][o.v]=false;pending.pop();}}
void clearall(){cancelpending();''')
a=s.index('void evaluate(');b=s.index('void touch(',a)
s=s[:a]+'''ll fee(ll q,int p){return (q*7*p*(100-p)+9999)/10000;}
bool valid(Book**b){for(int j=0;j<3;j++)if(!b[j]->valid||b[j]->obest[0]+b[j]->obest[1]>=100)return false;return true;}
void execute(Order o){auto tr=tris[o.k];int v=o.v;busy[o.k][v]=false;Book*b[3]={&books[tr.a],&books[tr.b],&books[tr.c]};int ss[3]={1-tr.typ,tr.typ,1-tr.typ};auto&r=risk[v][tr.typ];if(!valid(b)){r.unknown++;return;}r.attempts++;ll qs[3]={},cost[3]={},req=0;for(auto &cl:o.clips){req+=cl.q;for(int j=0;j<3;j++){ll left=cl.q;auto &x=*b[j];int sd=ss[j];while(left&&x.best[v][sd]&&100-x.best[v][sd]<=cl.p[j]){int bid=x.best[v][sd],p=100-bid;ll q=min(left,x.rem[v][sd][bid]/100);if(q<=0)break;qs[j]+=q;cost[j]+=q*p+fee(q,p);left-=q;x.rem[v][sd][bid]-=q*100;if(x.rem[v][sd][bid]<100)rebest(x,v,sd);}}}ll m=min({qs[0],qs[1],qs[2]}),sum=qs[0]+qs[1]+qs[2],c=cost[0]+cost[1]+cost[2];r.requested+=req;r.matched+=m;r.unmatched+=sum-3*m;r.spend+=c;if(sum==0)r.none++;else if(qs[0]==req&&qs[1]==req&&qs[2]==req)r.full++;else r.partial++;ll pay=(tr.typ?sum-max({qs[0],qs[1],qs[2]}):m)*100;r.floor+=pay-c;ll mc=0;for(int j=0;j<3;j++)if(qs[j])mc+=(cost[j]*m+qs[j]-1)/qs[j];r.matchedpnl+=m*100*(tr.typ+1)-mc;}
void advance(ll t){while(!pending.empty()&&pending.top().due<t){Order o=pending.top();pending.pop();execute(move(o));}}
void evaluate(int i,ll t){if(t>=close_ns-9000000000LL||t<close_ns-window_ns)return; for(int k:books[i].adj){auto tr=tris[k];Book *b[3]={&books[tr.a],&books[tr.b],&books[tr.c]};int ss[3]={1-tr.typ,tr.typ,1-tr.typ};if(!valid(b))continue;int target=100*(tr.typ+1);int obs_sum=0;ll fr0=0;bool avail=true;for(int j=0;j<3;j++){int p=100-b[j]->obest[ss[j]];if(p==100){avail=false;break;}obs_sum+=p;fr0+=7*p*(100-p);}if(!avail||(target-obs_sum)*10000LL<=fr0)continue;
for(int v=0;v<N;v++){if(busy[k][v]||t+delay[v]>=close_ns-9000000000LL)continue;ll count=0,cost=0,pnl=0;int bid[3];ll remaining[3];for(int j=0;j<3;j++){bid[j]=b[j]->best[v][ss[j]];remaining[j]=bid[j]?b[j]->rem[v][ss[j]][bid[j]]/100:0;}vector<Clip> clips;
while(count<cap){array<int,3>p;ll q=cap-count;for(int j=0;j<3;j++){if(!bid[j]){q=0;break;}p[j]=100-bid[j];q=min(q,remaining[j]);}if(q<=0)break;int sum=p[0]+p[1]+p[2];ll fr=0,f=0;for(int j=0;j<3;j++){fr+=7*p[j]*(100-p[j]);f+=fee(q,p[j]);}if((target-sum-edge)*10000LL<=fr)break;ll net=q*(target-sum)-f;if(net<=0||net<q*edge)break;
if(v)clips.push_back({q,p});for(int j=0;j<3;j++){auto&x=*b[j];int sd=ss[j];if(!v){x.rem[v][sd][bid[j]]-=q*100;if(x.rem[v][sd][bid[j]]<100)rebest(x,v,sd);}remaining[j]-=q;if(remaining[j]==0){while(--bid[j]>0&&x.rem[v][sd][bid[j]]<100){}remaining[j]=bid[j]?x.rem[v][sd][bid[j]]/100:0;}}count+=q;cost+=q*sum+f;pnl+=net;}
if(count){if(v){busy[k][v]=true;pending.push({t+delay[v],k,v,move(clips)});}else{auto &a=totals[v][tr.typ];a.bundles+=count;a.entries++;a.cost+=cost;a.pnl+=pnl;a.maxclip=max(a.maxclip,count);a.maxcost=max(a.maxcost,cost);}}}}}
void flushgroup(){for(int i:changed)evaluate(i,group_t);changed.clear();}
'''+s[b:]
s=s.replace('if(argc>5&&','busy.resize(tris.size());if(argc>5&&')
s=s.replace('flushgroup();current_clock=-1;if(!conn.empty())','flushgroup();advance(t);current_clock=-1;if(!conn.empty())').replace('flushgroup();current_clock=-1;gaps++','flushgroup();advance(t);current_clock=-1;gaps++').replace('if(control){flushgroup();current_clock=-1;','if(control){flushgroup();advance(t);current_clock=-1;').replace('flushgroup();current_clock=clock;','flushgroup();advance(t);current_clock=clock;')
s=s.replace('flushgroup();cout<<','flushgroup();advance(last);cancelpending();cout<<')
a=s.index('for(int k=0;k<2;k++){if(k)cout<<",";auto a=totals[k]');s=s[:a]+'''for(int k=0;k<2;k++){if(k)cout<<",";auto a=totals[0][k];cout<<"["<<a.bundles<<","<<a.entries<<","<<a.cost<<","<<a.pnl<<","<<a.maxclip<<","<<a.maxcost<<"]";}cout<<"],\\"latency\\":[";for(int v=1;v<N;v++){if(v>1)cout<<",";cout<<"["<<delay[v]/1000000;for(int k=0;k<2;k++){auto r=risk[v][k];cout<<",["<<r.attempts<<","<<r.full<<","<<r.partial<<","<<r.none<<","<<r.unknown<<","<<r.requested<<","<<r.matched<<","<<r.unmatched<<","<<r.spend<<","<<r.floor<<","<<r.matchedpnl<<"]";}cout<<"]";}cout<<"]}\\n";
}
'''
Path('/mnt/data/dec_latency/replay.cpp').write_text(s)
