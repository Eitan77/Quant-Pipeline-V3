from itertools import product
from pathlib import Path

POLICIES = (
    ("baseline", 3, 0, -1, 0),
    ("no_rescue", 5, 0, -1, 0),
    ("guarded", 10, 0, -1, 0),
    ("guarded_cap_5", 10, 5, -1, 0),
    ("guarded_cap_20", 10, 20, -1, 0),
    ("guarded_cap_50", 10, 50, -1, 0),
    ("guarded_6", 10, 0, 0, 0),
    ("guarded_7", 10, 0, 1, 0),
    ("guarded_serial", 11, 0, -1, 0),
    ("portfolio_serial", 12, 0, -1, 0),
    ("persistent_3ms", 10, 0, -1, 3),
    ("persistent_8ms", 10, 0, -1, 8),
)


EARLY_POLICIES = (
    ("baseline", 3, 0, -1, 0),
    ("guarded_serial", 11, 0, -1, 0),
    ("maker_6", 13, 1, 0, 0),
    ("maker_7", 13, 1, 1, 0),
    ("anticipatory_6", 14, 1, 0, 0),
    ("anticipatory_7", 14, 1, 1, 0),
)


def scenarios(early=False, combined=False):
    policies = POLICIES + EARLY_POLICIES[2:] if combined else EARLY_POLICIES if early else POLICIES
    return [
        dict(name=name, mode=mode, cap=cap, strategy=strategy, stability=stable,
             delay_ms=delay, capital_usd=capital)
        for delay, capital, (name, mode, cap, strategy, stable)
        in product((5, 8, 12), (1000, 10000), policies)
    ]


def add_policies(code, early=False):
    code = code.replace("int mode,frac,edge,stable,payup,route,retries;",
                        "int mode,frac,edge,stable,payup,route,retries,size_cap,strategy;")
    code = code.replace("auto c=cfg[v];if(busy[k][v]",
                        "auto c=cfg[v];if(c.strategy>=0&&c.strategy!=tr.typ)continue;"
                        "if(busy[k][v]")
    code = code.replace("while(count<cap){array<int,3>p;ll q=cap-count;",
                        "ll scan_cap=c.size_cap ? min(cap,2LL*c.size_cap) : cap;"
                        "while(count<scan_cap){array<int,3>p;ll q=scan_cap-count;")
    code = code.replace("if(budget[v] && budget[v]<150000000LL)",
                        "if(!c.size_cap && budget[v] && budget[v]<150000000LL)")
    guard = """
ll basket_floor(int strategy, const array<ll,3>& pos){
    if(strategy==0)return *min_element(pos.begin(),pos.end());
    return pos[0]+pos[1]+pos[2]-*max_element(pos.begin(),pos.end());
}

bool safe_rescue(int strategy, const array<ll,3>& before,
                 const array<ll,3>& after, const array<int,3>& limits){
    // The floor is concave in fill quantities. Check the corners of the
    // independent partial-fill box at the submitted limits.
    ll floor=10000*basket_floor(strategy,before);
    for(int mask=1;mask<8;mask++){
        array<ll,3> filled=before;
        ll cash=0;
        for(int j=0;j<3;j++){
            if(!(mask&(1<<j))||after[j]==before[j])continue;
            ll change=after[j]-before[j];
            filled[j]=after[j];
            cash-=100*change*limits[j]+abs(change)*175;
        }
        if(cash+10000*basket_floor(strategy,filled)<floor)return false;
    }
    return true;
}
"""
    portfolio = Path(__file__).with_name("portfolio_rescue.inc").read_text()
    code = code.replace("void plan(Order o){", guard + portfolio + "\nvoid plan(Order o){")
    code = code.replace("if(mn==mx){finish(o);return;}if(c.mode==5)",
                        "if(c.mode==12){"
                        "if((mn!=mx||o.tries)&&plan_portfolio_rescue(o)>0)"
                        "schedule(o,o.due+c.delay,4);else finish(o);return;}"
                        "if(mn==mx){finish(o);return;}if(c.mode==5)")
    code = code.replace("cfg[o.v].mode==7", "(cfg[o.v].mode==7||cfg[o.v].mode==11||cfg[o.v].mode==12)")
    code = code.replace("c.mode==7&&globalbusy[v]", "(c.mode==7||c.mode==11||c.mode==12)&&globalbusy[v]")
    code = code.replace("if(c.mode==7)globalbusy[v]=true", "if(c.mode==7||c.mode==11||c.mode==12)globalbusy[v]=true")
    code = code.replace("(stage==0||stage==3)", "(stage==0||stage==3||stage==4)")
    code = code.replace("o.stage==0||o.stage==3;", "o.stage==0||o.stage==3||o.stage==4;")
    code = code.replace("if(o.stage==4){r.rescues++;",
                        "if(o.stage==4&&c.mode==12){"
                        "ll before=10000*floorpay(v);"
                        "auto f=trade(v,o.gb,o.gs,o.gbuy,o.gq,o.glim,true);"
                        "ll change=10000*floorpay(v)+f.cash-before;"
                        "assert(change>=0);rescue_floor_change[v]+=change;"
                        "r.rescues++;record(r,f,o.gbuy,true);"
                        "o.tries++;schedule(o,o.due+c.delay+confirmation_extra,"
                        "o.tries<c.retries&&f.q?2:5);return;}"
                        "if(o.stage==4){r.rescues++;")
    code = code.replace("if(global)best=initial;", "if(global)best=initial;\n"
                        "if(c.mode==10||c.mode==11)best=10000*basket_floor(tr.typ,o.pos);")
    code = code.replace("if(score>best){best=score;bt=p;",
                        "if(score>best&&((c.mode!=10&&c.mode!=11)||safe_rescue(tr.typ,o.pos,p,lim)))"
                        "{best=score;bt=p;")
    code = add_hedge_intervals(code)
    return add_early_entry(code) if early else code


def add_hedge_intervals(code):
    code = code.replace("void initpay(){vector<ll> levels;",
                        "vector<tuple<int,ll,ll>> extra_intervals;\n"
                        "void initpay(){vector<ll> levels;"
                        "for(auto [b,lower,upper]:extra_intervals){"
                        "levels.push_back(lower);if(upper!=LLONG_MAX)levels.push_back(upper);}")
    code = code.replace("since.assign(tris.size(),0);", """
    for(auto [b,lower,upper]:extra_intervals){
        books[b].lo=1+lower_bound(levels.begin(),levels.end(),lower)-levels.begin();
        books[b].hi=upper==LLONG_MAX?states:1+lower_bound(levels.begin(),levels.end(),upper)-levels.begin();
    }
    since.assign(tris.size(),0);""")
    code = code.replace("busy.resize(tris.size());initpay();", """
    ifstream extra(string(argv[4])+".hedges");
    ll lower;
    string ticker,upper;
    while(extra>>ticker>>lower>>upper)
        extra_intervals.emplace_back(id(ticker),lower,upper=="-"?LLONG_MAX:stoll(upper));
    busy.resize(tris.size());initpay();""")
    return code


def add_early_entry(code):
    cpp = Path(__file__).with_name("early_entry.inc").read_text()
    code = code.replace("void execute(Order o){", cpp + "\nvoid execute(Order o){")
    passive_at = code.index("struct Passive")
    handler_at = code.index("void detect_early", passive_at)
    state = code[passive_at:handler_at]
    code = code[:passive_at] + code[handler_at:]
    code = code.replace("void cancelpending(){", state + "void cancelpending(){")
    code = code.replace("pending.pop();if(o.stage==0)",
                        "pending.pop();if(o.stage==9){"
                        "if(passive[o.v].expires!=o.due)continue;"
                        "passive[o.v].expires=0;}if(o.stage==0)")
    code = code.replace("cfg[o.v].mode==12)", "cfg[o.v].mode>=12)")
    code = code.replace("(stage==0||stage==3||stage==4)",
                        "(stage==0||stage==3||stage==4||stage==6||stage==8)")
    code = code.replace("o.stage==0||o.stage==3||o.stage==4;",
                        "o.stage==0||o.stage==3||o.stage==4||o.stage==6||o.stage==8;")
    code = code.replace("if(o.stage==2||o.stage==5){", """if(o.stage==6){initial_early_order(o);return;}
if(o.stage==8){
    for(int j=1;j<3;j++){
        auto f=trade(v,bb[j],ss[j],true,1,o.lim[j],true);
        record(r,f,true,false);
        o.pos[j]=f.q;
    }
    if(o.pos[1]&&o.pos[2]){r.matched++;r.full++;schedule(o,o.due+c.delay+confirmation_extra,5);}
    else{r.partial++;r.excess+=1+o.pos[1]+o.pos[2];schedule(o,o.due+c.delay+confirmation_extra,2);}
    return;
}
if(o.stage==9){
    if(passive[v].expires==o.due){passive[v].expires=0;finish(o);}
    return;
}
if(o.stage==2||o.stage==5||o.stage==7){""")
    code = code.replace("if(o.stage==2)plan(move(o));else finish(o);",
                        "if(o.stage==2)plan(move(o));else if(o.stage==7)attempt_hedge(o);else finish(o);")
    code = code.replace("if(c.mode==10||c.mode==11)best", "if(c.mode==10||c.mode==11||c.mode>=13)best")
    code = code.replace("(c.mode!=10&&c.mode!=11)", "(c.mode!=10&&c.mode!=11&&c.mode<13)")
    code = code.replace("if(!ok||(target-obs_sum)", "if(ok)detect_early(k,i,t,obs_sum,fr0);if(!ok||(target-obs_sum)")
    code = code.replace("if(c.strategy>=0&&c.strategy!=tr.typ)continue;",
                        "if(c.mode>=13||(c.strategy>=0&&c.strategy!=tr.typ))continue;")
    code = code.replace("busy.resize(tris.size());initpay();",
                        "busy.resize(tris.size());prior_thresholds.resize(tris.size());"
                        "for(int v=0;v<N;v++)if(cfg[v].mode>=13)passive_watch.push_back(v);initpay();")
    code = code.replace('cout<<"],\\\"audit\\\":[";', """cout<<"],\\\"early_entry\\\":[";
for(int v=0;v<N;v++){
    if(v)cout<<",";
    cout<<"["<<early_entries[v]<<","<<confirmed_hedges[v]<<"]";
}
cout<<"],\\\"audit\\\":[";""")
    code = code.replace("case 11:exchange_books[e.i].valid=false;break;\n    default:abort();",
                        "case 11:exchange_books[e.i].valid=false;break;\n"
                        "    case 12:on_trade_print(e.i,e.a/100,e.a%100,e.b,time);break;\n    default:abort();")
    return code
