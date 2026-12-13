ll plan_portfolio_rescue(Order& o){
    int v=o.v;
    ll before=floorpay(v),best=0,reserve=0;
    for(int b=0;b<(int)books.size();b++){
        const auto& book=books[b];
        if(!valid(books[b])||book.lo>=book.hi)continue;
        array<ll,2> minima{LLONG_MAX,LLONG_MAX};
        for(int z=0;z<states;z++){
            int side=!(z>=book.lo&&z<book.hi);
            minima[side]=min(minima[side],payoff[v][z]);
        }
        if(minima[0]==minima[1]||minima[0]==LLONG_MAX||minima[1]==LLONG_MAX)continue;
        int low=minima[0]>minima[1];
        ll gap=minima[1-low]-minima[low];
        for(bool buy:{false,true}){
            int side=buy?low:1-low;
            ll maximum=buy?gap:min(gap,pos[v][b][side]);
            int depth_side=buy?1-side:side;
            ll cumulative=0;
            for(int bid=bestbid(book,v,depth_side);bid>0&&cumulative<maximum;bid--){
                ll depth=remaining(book,v,depth_side,bid)/100;
                if(!depth)continue;
                cumulative+=min(maximum-cumulative,depth);
                int limit=buy?100-bid:bid;
                ll size=cumulative;
                if(buy&&budget[v]){
                    ll lo=0,hi=size;
                    ll funds=o.reserve+available(v);
                    while(lo<hi){
                        ll mid=lo+(hi-lo+1)/2;
                        if(buybound(mid,limit)<=funds)lo=mid;
                        else hi=mid-1;
                    }
                    size=lo;
                }
                auto fill=trade(v,b,side,buy,size,limit,false);
                ll change=fill.cash+(buy?10000*fill.q:0);
                if(change<=best)continue;
                best=change;
                o.gb=b;
                o.gs=side;
                o.gbuy=buy;
                o.gq=fill.q;
                o.glim=fill.limit;
                reserve=buy?buybound(fill.q,fill.limit):0;
            }
        }
    }
    if(best>0)setreserve(o,reserve);
    assert(before==floorpay(v));
    return best;
}
