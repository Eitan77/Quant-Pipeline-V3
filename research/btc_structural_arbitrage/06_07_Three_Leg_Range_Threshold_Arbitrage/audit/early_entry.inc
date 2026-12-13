struct Passive {
    Order order;
    ll posted=0, expires=0;
    int price=0;
};
array<Passive,N> passive;
vector<int> passive_watch;
vector<int> prior_thresholds;
ll early_entries[N]{}, confirmed_hedges[N]{};

void detect_early(int k,int changed,ll t,int observed_cost,ll observed_fee){
    const auto tr=tris[k];
    auto& range=books[tr.a];
    int side=tr.typ;
    int range_ask=100-range.obest[1-side];
    int synthetic=observed_cost-range_ask;
    int old=prior_thresholds[k];
    prior_thresholds[k]=synthetic;
    int payout=100*(side+1);
    ll edge=(payout-observed_cost)*10000LL-observed_fee;
    for(int v:passive_watch){
        const auto c=cfg[v];
        if(c.strategy>=0&&c.strategy!=side)continue;
        if(globalbusy[v]||!range_ask||range_ask>=100||t+c.delay>=close_ns-9000000000LL)continue;
        int price=c.mode==13?range.obest[side]:range_ask;
        if(!price||price>=100)continue;
        if(c.mode==13){
            ll cost=buybound(1,price)+buybound(1,100-books[tr.b].obest[side])
                    +buybound(1,100-books[tr.c].obest[1-side]);
            if(price>=range_ask||cost>=payout*100)continue;
        }else{
            // Threshold repricing is visible now; the full basket still lacks an edge.
            if(changed==tr.a||old<=synthetic||edge>0||edge<=-10000)continue;
        }
        release_until(v,t);
        ll debit=buybound(1,price);
        if(budget[v]&&available(v)<debit)continue;
        Order o;
        o.k=k;o.v=v;o.req=1;o.glim=price;
        setreserve(o,debit);
        globalbusy[v]=busy[k][v]=true;
        schedule(o,t+c.delay,6);
    }
}

void attempt_hedge(Order& o){
    int bb[3],ss[3];locate(o,bb,ss);
    int v=o.v;
    ll need=0;
    auto skip = [&]{
        auto& r=stats[v][tris[o.k].typ];
        r.partial++;r.excess++;
        schedule(o,o.due,2);
    };
    for(int j=1;j<3;j++){
        auto& book=books[bb[j]];
        int bid=bestbid(book,v,1-ss[j]);
        if(!valid(book)||!bid){skip();return;}
        o.lim[j]=100-bid;
        need+=buybound(1,o.lim[j]);
    }
    if(need+o.gq>=10000*(tris[o.k].typ+1)
       ||(budget[v]&&need>o.reserve+available(v))){
        skip();return;
    }
    setreserve(o,need);
    confirmed_hedges[v]++;
    schedule(o,o.due+cfg[v].delay,8);
}

void initial_early_order(Order& o){
    int v=o.v;
    const auto tr=tris[o.k];
    auto& book=books[tr.a];
    if(!valid(book)){finish(o);return;}
    if(cfg[v].mode==13){
        if(o.glim>=100-book.obest[1-tr.typ]){finish(o);return;}
        auto& slot=passive[v];
        slot={o,o.due,o.due+100000000LL,o.glim};
        schedule(o,slot.expires,9);
        return;
    }
    auto fill=trade(v,tr.a,tr.typ,true,1,o.glim,true);
    if(!fill.q){finish(o);return;}
    o.pos[0]=fill.q;
    o.gq=-fill.cash;
    auto& r=stats[v][tr.typ];
    r.attempts++;r.requested++;early_entries[v]++;
    record(r,fill,true,false);
    schedule(o,o.due+cfg[v].delay+confirmation_extra,7);
}

void on_trade_print(int market,int side,int price,ll quantity,ll t){
    for(int v:passive_watch){
        auto& slot=passive[v];
        if(!slot.expires||t<=slot.posted||t>=slot.expires||quantity<100)continue;
        auto o=slot.order;
        const auto tr=tris[o.k];
        if(tr.a!=market||tr.typ!=side||price>=slot.price||!valid(exchange_books[market]))continue;
        slot.expires=0;
        ll cost=buybound(1,slot.price);  // Charge the taker fee as a conservative bound.
        addpos(v,market,side,1);
        o.pos[0]=1;o.gq=cost;o.unsettled_cash=-cost;
        truth_cash[v]-=cost;
        peak_debit[v]=max(peak_debit[v],-truth_cash[v]);
        ll floor=truth_cash[v]+10000*floorpay(v);
        min_floor[v]=min(min_floor[v],floor);
        peak_floor_dd[v]=max(peak_floor_dd[v],max_floor[v]-floor);
        auto& r=stats[v][side];
        r.attempts++;r.requested++;early_entries[v]++;
        record(r,Fill{1,-cost,fee(1,slot.price),slot.price},true,false);
        schedule(o,t+cfg[v].delay+confirmation_extra,7);
    }
}
