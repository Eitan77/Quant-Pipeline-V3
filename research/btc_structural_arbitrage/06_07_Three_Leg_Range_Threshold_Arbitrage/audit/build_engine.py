"""Build the original replay or the dual-clock implementation, preserving the strategy."""
import argparse
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parent / "research/proportional_full_latency/fee.cpp"


def source(dual):
    code = ORIGINAL.read_text()
    # The fee engine never uses zlib or the leftover JSON/parser helpers.
    code = code.replace("#include <bits/stdc++.h>", """#include <algorithm>
#include <array>
#include <cassert>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <queue>
#include <string>
#include <string_view>
#include <tuple>
#include <unordered_map>
#include <utility>
#include <vector>""").replace("#include <zlib.h>\n", "").replace("#include <json-c/json.h>\n", "")
    code = re.sub(r"(?m)^(json_object\* get|.*? js\(|void loadside).*\n", "", code)
    if not dual:
        return code

    code = code.replace("struct Order{", """struct Debit { int market, side, price; ll quantity; };
struct Order{ll unsettled_cash=0; vector<Debit> debits; """)
    code = code.replace("ll cash_live[N]", "vector<Book> exchange_books; Order* executing=nullptr; ofstream trace; int trace_scenario=-1; unordered_map<ll,pair<ll,ll>> withdrawals;\nll cash_live[N]")
    code = code.replace("if(commit)consume(x,v,sd,bid,100*q);", """if(commit){
    consume(x,v,sd,bid,100*q);
    executing->debits.push_back({b,sd,bid,100*q});
}""")
    code = code.replace("cash_live[v]+=f.cash;", "executing->unsettled_cash+=f.cash;truth_cash[v]+=f.cash;").replace("max(peak_debit[v],-cash_live[v])", "max(peak_debit[v],-truth_cash[v])").replace("ll wf=cash_live[v]+", "ll wf=truth_cash[v]+")
    code = code.replace("void spend(Order &o,const Fill&f){", "void spend(Order &o,const Fill&f){\n#if 0\n")
    code = code.replace("auditcash(o.v);}\nvoid record", "auditcash(o.v);\n#endif\n}\nvoid record")
    code = code.replace("if(o.stage==2){plan(move(o));return;}", """if(o.stage==2||o.stage==5){
    for(auto d:o.debits){
        auto &b=books[d.market];
        ll q=min(d.quantity,remaining(b,v,d.side,d.price));
        if(b.valid&&q>0)consume(b,v,d.side,d.price,q);
    }
    o.debits.clear();
    ll paid=max(0LL,-o.unsettled_cash);
    cash_live[v]+=o.unsettled_cash;
    if(budget[v]){
        assert(paid<=o.reserve);
        o.reserve-=paid;
        reserved[v]-=paid;
    }
    o.unsettled_cash=0;
    auditcash(v);

    if(o.stage==2)plan(move(o));else finish(o);
    return;
}""")
    code = code.replace("void execute(Order o){", "void execute(Order o){executing=&o;")
    code = code.replace("if(sum==3*mn||c.mode==5)finish(o);", "if(sum==3*mn||c.mode==5)schedule(o,o.due+c.delay,5);")
    code = code.replace("else finish(o);return;}\nif(o.stage==0)", "else schedule(o,o.due+c.delay,5);return;}\nif(o.stage==0)")
    code = code.replace("if(due>=close_ns){finish(o);return;}", """if(due>=close_ns&&(stage==0||stage==3)){finish(o);return;}""")
    code = code.replace("void advance(ll t){", """void advance(ll t){""").replace("pending.pop();execute(move(o));", """pending.pop();
        bool exchange=o.stage==0||o.stage==3;
        if(exchange)books.swap(exchange_books);
        execute(move(o));
        if(exchange)books.swap(exchange_books);""")
    code = code.replace('ll clamps=0,max_clamp=0,missing_ts=0;FILE*', 'exchange_books=books;if(auto p=getenv(\"TRACE_CSV\")){trace.open(p);assert(trace);trace_scenario=40;if(auto v=getenv(\"TRACE_SCENARIO\"))trace_scenario=atoi(v);trace<<\"detection_ns,strategy,ticker,bid_side,visible_bid_cent,exchange_bid_cent,depletion_ns,depleted_hundredths,exchange_edge_failed\\n\";}\nll clamps=0,max_clamp=0,missing_ts=0;FILE*')
    code = code.replace("case 7:cancelpending();break;", """case 7:cancelpending();break;
    case 8:{
        auto &book=exchange_books[e.i];
        ll key=e.i*200LL+e.a;
        ll removed=book.obs[e.a/100][e.a%100]-e.b;
        if(trace.is_open()){
            if(removed>0)withdrawals[key]={last,removed};
            else if(removed<0)withdrawals.erase(key);
        }
        setlevel(book,e.a/100,e.a%100,e.b);
        break;
    }
    case 9:exchange_books[e.i].valid=e.a;break;
    case 10:books[e.i].valid=false;break;
    case 11:exchange_books[e.i].valid=false;break;""")
    code = code.replace("ll cash_live[N]", "ll confirmation_extra=0, stale_signals[N]{}, unknown_signals[N]{}, rescue_floor_change[N]{}, truth_cash[N]{};\nll cash_live[N]")
    code = code.replace("close_ns=stoll(argv[1]);", "close_ns=stoll(argv[1]);if(auto p=getenv(\"CONFIRM_EXTRA_MS\"))confirmation_extra=stoll(p)*1000000LL;")
    code = code.replace("o.due+c.delay,2", "o.due+c.delay+confirmation_extra,2").replace("o.due+c.delay,5", "o.due+c.delay+confirmation_extra,5")
    code = code.replace("if(o.stage==3){r.rescues++;", """if(o.stage==3){
ll before=o.unsettled_cash+10000*(tr.typ ?
    o.pos[0]+o.pos[1]+o.pos[2]-*max_element(o.pos.begin(),o.pos.end()) :
    *min_element(o.pos.begin(),o.pos.end()));
r.rescues++;""")
    code = code.replace("o.tries++;ll mn=", """rescue_floor_change[v]+=o.unsettled_cash+10000*(tr.typ ?
    o.pos[0]+o.pos[1]+o.pos[2]-*max_element(o.pos.begin(),o.pos.end()) :
    *min_element(o.pos.begin(),o.pos.end()))-before;
o.tries++;ll mn=""")
    code = code.replace("routes[v][hard>=0]++;", """routes[v][hard>=0]++;
int event_sum=0;ll event_fee=0;bool event_known=true;
int legs[]={tr.a,tr.b,tr.c};
for(int j=0;j<3;j++){
    auto &book=exchange_books[legs[j]];
    int p=100-book.obest[ss[j]];
    if(!valid(book)||p==100)event_known=false;
    event_sum+=p;event_fee+=7*p*(100-p);
}
if(!event_known)unknown_signals[v]++;
else if((target-event_sum-c.edge)*10000LL<=event_fee)stale_signals[v]++;
if(v==trace_scenario&&event_known){
    bool stale=(target-event_sum-c.edge)*10000LL<=event_fee;
    for(int j=0;j<3;j++){
        int leg=legs[j], side=ss[j], observed=b[j]->obest[side];
        auto match=withdrawals.find(leg*200LL+side*100+observed);
        ll at=0, qty=0;
        if(match!=withdrawals.end()){at=match->second.first;qty=match->second.second;}
        trace<<t<<","<<tr.typ+6<<","<<tickers[leg]<<","<<(side?"no":"yes")<<","<<observed<<","
             <<exchange_books[leg].obest[side]<<","<<at<<","<<qty<<","<<stale<<"\\n";
    }
}
""")
    code = code.replace('cout<<"],\\\"audit\\\":[";', '''cout<<"],\\\"clock_signals\\\":[";
for(int v=0;v<N;v++){if(v)cout<<",";cout<<"["<<stale_signals[v]<<","<<unknown_signals[v]<<","<<rescue_floor_change[v]<<"]";}
cout<<"],\\\"audit\\\":[";''')
    return code


def publication_source(matrix=None, early=False):
    code = source(True)
    # All scenarios in a feed column share the same market data.
    start = code.index("constexpr int N=99;")
    end = code.index("struct Book", start)
    delays = (1, 3, 5, 8, 10, 12, 15)
    budgets = (50, 100, 250, 500, 1000, 2500, 5000, 10000, 15000, 20000, 0)
    config = ",".join(f'{{"proportional",{delay}000000LL,3,50,3,0,3,0,5}}'
                      for delay in delays for _ in budgets)
    budgets_cpp = ",".join(str(b * 10000) for _ in delays for b in budgets)
    if matrix is not None:
        config = ",".join(
            f'{{"execution",{r["delay_ms"]}000000LL,{r["mode"]},50,3,'
            f'{r["stability"]},3,0,5,{r["cap"]},{r["strategy"]}}}' for r in matrix
        )
        budgets_cpp = ",".join(str(r["capital_usd"] * 10000) for r in matrix)
    header = code[start:end]
    import re
    header = header.replace("N=99", f"N={len(matrix) if matrix is not None else 77}")
    header = re.sub(r"Config cfg\[N\]=.*?;", "Config cfg[N]={" + config + "};", header)
    header = re.sub(r"ll budget\[N\]=\{[^}]*\}", "ll budget[N]={" + budgets_cpp + "}", header)
    code = code[:start] + header + code[end:]
    begin = code.index("FILE* f=fopen(argv[6]")
    stop = code.index("for(int v=0;v<N;v++){release_until(v,last)", begin)
    code = code[:begin] + """
struct Timed{ll time;Event event;};
static_assert(sizeof(Timed)==32);
string stem=argv[6];stem.resize(stem.size()-4);
FILE *ex=fopen((stem+".exchange").c_str(),"rb"),*bt=fopen((stem+".bot").c_str(),"rb");
if(!ex||!bt||argc<8)return 3;
setvbuf(ex,nullptr,_IOFBF,1<<20);setvbuf(bt,nullptr,_IOFBF,1<<20);
ll feed=stoll(argv[7])*1000000LL;
Timed ex_row,bt_row;
bool ex_ok=fread(&ex_row,sizeof(ex_row),1,ex),bt_ok=fread(&bt_row,sizeof(bt_row),1,bt);
while(ex_ok||bt_ok){
    bool exchange=ex_ok&&(!bt_ok||ex_row.time<=bt_row.time+feed);
    ll time=exchange?ex_row.time:bt_row.time+feed;
    if(time!=last){flushgroup();advance(time);last=time;}
    const auto &e=exchange?ex_row.event:bt_row.event;
    switch(e.type){
    case 1:setlevel(books[e.i],e.a/100,e.a%100,e.b);break;
    case 2:touch(e.i,time);break;
    case 6:books[e.i].valid=e.a;break;
    case 8:setlevel(exchange_books[e.i],e.a/100,e.a%100,e.b);break;
    case 9:exchange_books[e.i].valid=e.a;break;
    case 10:books[e.i].valid=false;break;
    case 11:exchange_books[e.i].valid=false;break;
    default:abort();
    }
    if(exchange)ex_ok=fread(&ex_row,sizeof(ex_row),1,ex);
    else bt_ok=fread(&bt_row,sizeof(bt_row),1,bt);
}
flushgroup();
advance(last+1);
cancelpending();
fclose(ex);fclose(bt);
""" + code[stop:]
    if matrix is not None:
        from execution_policies import add_policies
        return add_policies(code, early)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--all-policies", action="store_true")
    parser.add_argument("--early-entry", action="store_true")
    parser.add_argument("--execution-policies", action="store_true")
    parser.add_argument("--dual", action="store_true")
    parser.add_argument("--publication", action="store_true")
    parser.add_argument("--cxx", nargs="+", default=["g++"])
    args = parser.parse_args()
    cpp = args.output.with_suffix(".cpp")
    if args.execution_policies or args.early_entry or args.all_policies:
        from execution_policies import scenarios
        early = args.early_entry or args.all_policies
        code = publication_source(scenarios(early, args.all_policies), early)
    else:
        code = publication_source() if args.publication else source(args.dual)
    cpp.write_text(code, encoding="utf-8")
    subprocess.run([*args.cxx, "-O3", "-std=c++17", str(cpp), "-o", str(args.output)], check=True)


if __name__ == "__main__":
    main()
