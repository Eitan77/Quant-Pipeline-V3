#include <bits/stdc++.h>
#include <zlib.h>
#include <json-c/json.h>
using namespace std;using ll=long long;
#pragma pack(push,1)
struct E{ll event,send;int id,kind,side,p;double q;};
#pragma pack(pop)
ll num(const string&s,const string&k){auto p=s.find(k);return p==string::npos?0:atoll(s.c_str()+p+k.size());}
string str(const string&s,const string&k){auto p=s.find(k);if(p==string::npos)return "";p+=k.size();return s.substr(p,s.find('"',p)-p);}
string esc(const string&s,const string&k){auto p=s.find(k);if(p==string::npos)return "";p+=k.size();return s.substr(p,s.find('\\',p)-p);}
double dec(const string&s,const string&k){auto p=s.find(k);return p==string::npos?0:atof(s.c_str()+p+k.size());}
json_object* get(json_object*j,const char*k){json_object*x=nullptr;if(j)json_object_object_get_ex(j,k,&x);return x;}
struct Reader{gzFile f=nullptr;string l,conn;ll seq=0,recv=0;bool valid=false;ll n=0;Reader(string path){if(path!="-"){f=gzopen(path.c_str(),"rb");if(!f)throw runtime_error("open "+path);gzbuffer(f,1<<20);}}~Reader(){if(f)gzclose(f);}bool read(){if(!f)return false;static thread_local char buf[1<<16];while(true){l.clear();do{if(!gzgets(f,buf,sizeof buf)){valid=false;return false;}l+=buf;}while(l.back()!='\n');n++;if(num(l,"\\\"sid\\\":")!=1)continue;seq=num(l,"\\\"seq\\\":");if(!seq)continue;conn=str(l,"\"connection_id\":\"");recv=num(l,"\"recv_ns\":");valid=true;return true;}}};
int main(int argc,char**argv){ // targets, cp seed, raw A, raw B, output, filtered
 ios::sync_with_stdio(false);ifstream tf(argv[1]);unordered_map<string,int>ids;string l;int idx=0;while(getline(tf,l))ids[l.substr(0,l.find('\t'))]=idx++;
 ifstream sf(argv[2]);string cpconn;ll cpseq=0,cprecv=0;sf>>cpconn>>cpseq>>cprecv;vector<E>seed;int id,s,p;double q;while(sf>>id>>s>>p>>q)seed.push_back({0,0,id,2,s,p,q});
 FILE*out=fopen(argv[5],"ab");if(!out)return 2;setvbuf(out,nullptr,_IOFBF,1<<20);bool filtered=atoi(argv[6]);ll lastsend=0,lastevent=0,seq=0,count=0,gaps=0,omitted=0,kept=0,clamps=0,dups=0,seeded=0,back=0;string prev;bool started=false;auto emit=[&](ll t,ll se,int id,int type,int side,int p,double q){E e{t,se,id,type,side,p,q};fwrite(&e,sizeof e,1,out);kept++;};
 Reader a(argv[3]),b(argv[4]);a.read();b.read();while(a.valid||b.valid){if(a.valid&&b.valid&&a.conn==b.conn&&a.seq==b.seq){if(a.l!=b.l)cerr<<"duplicate differing "<<a.seq<<'\n';b.read();dups++;}bool use=a.valid&&(!b.valid||(a.conn==b.conn?a.seq<b.seq:a.recv<=b.recv));auto&r=use?a:b;const string&line=r.l;ll sq=r.seq;string conn=r.conn;ll recv=r.recv;ll se=num(line,"\\\"sending_ts_ms\\\":");ll t=num(line,"\\\"ts_ms\\\":");if(!t)t=se;
 // Recorder time only locates checkpoint cursor, never sets replay clock.
 if(!started&&cpseq&&recv<=cprecv&&(conn!=cpconn||sq<=cpseq)){r.read();continue;}
 if(!started&&cpseq&&conn==cpconn&&sq<=cpseq){r.read();continue;}
 if(!se){r.read();continue;}count++;if(t<lastevent){t=lastevent;clamps++;}if(se<lastsend)se=lastsend;lastevent=t;lastsend=se;
 if(!started){started=true;emit(t,se,-1,0,0,0,0);gaps++;prev=conn;seq=0;if(cpseq&&conn==cpconn&&sq>cpseq&&(filtered||sq==cpseq+1)){int prev_id=-1;for(auto e:seed){if(e.id!=prev_id){if(prev_id>=0)emit(t,se,prev_id,5,0,0,0);emit(t,se,e.id,1,0,0,0);prev_id=e.id;seeded++;}if(e.q>0)emit(t,se,e.id,2,e.side,e.p,e.q);}if(prev_id>=0)emit(t,se,prev_id,5,0,0,0);seq=cpseq;}}
 if(conn!=prev){emit(t,se,-1,0,0,0,0);prev=conn;seq=0;gaps++;}if(seq&&sq!=seq+1){if(filtered&&sq>seq+1){omitted+=sq-seq-1;}else{emit(t,se,-1,0,0,0,0);gaps++;if(sq<=seq)back++;}}seq=sq;
 auto pos=line.find("\\\"market_ticker\\\":\\\"");if(pos==string::npos){r.read();continue;}pos+=strlen("\\\"market_ticker\\\":\\\"");auto end=line.find('\\',pos);auto it=ids.find(line.substr(pos,end-pos));if(it==ids.end()){r.read();continue;}id=it->second;
 if(line.find("\\\"type\\\":\\\"orderbook_delta\\\"")!=string::npos){auto px=line.find("\\\"price_dollars\\\":\\\"");auto d=line.find("\\\"delta_fp\\\":\\\"");auto side=line.find("\\\"side\\\":\\\"");if(px!=string::npos&&d!=string::npos&&side!=string::npos){p=llround(atof(line.c_str()+px+strlen("\\\"price_dollars\\\":\\\""))*10000);q=atof(line.c_str()+d+strlen("\\\"delta_fp\\\":\\\""));s=line[side+strlen("\\\"side\\\":\\\"")]=='n';emit(t,se,id,3,s,p,q);}}
 else if(line.find("\\\"type\\\":\\\"orderbook_snapshot\\\"")!=string::npos){auto outer=json_tokener_parse(line.c_str());auto rr=get(outer,"raw");auto inner=rr?json_tokener_parse(json_object_get_string(rr)):nullptr;if(inner){auto msg=get(inner,"msg");emit(t,se,id,1,0,0,0);for(s=0;s<2;s++){auto ar=get(msg,s?"no_dollars_fp":"yes_dollars_fp");if(!ar)continue;for(int i=0;i<(int)json_object_array_length(ar);i++){auto v=json_object_array_get_idx(ar,i);p=llround(json_object_get_double(json_object_array_get_idx(v,0))*10000);q=json_object_get_double(json_object_array_get_idx(v,1));emit(t,se,id,2,s,p,q);}}emit(t,se,id,4,0,0,0);json_object_put(inner);}if(outer)json_object_put(outer);}
 r.read();}
 fclose(out);cerr<<"processed="<<count<<" raw_lines="<<a.n+b.n<<" records="<<kept<<" seeded="<<seeded<<" resets="<<gaps<<" omitted_seq="<<omitted<<" backwards="<<back<<" clamps="<<clamps<<" dup="<<dups<<endl;}
