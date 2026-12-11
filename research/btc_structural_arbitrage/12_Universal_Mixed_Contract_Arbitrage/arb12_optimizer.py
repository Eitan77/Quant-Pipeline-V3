"""Mixed payoff optimizer: integer depth constrained, order-level taker fee rounding.
Input: verified event settlement atoms and offers. Each offer is (ticker, side, price, size, payoff vector).
All amounts in dollars, size integer. Run --self-test to validate solver. Historical replay must supply
verified payoff vectors, causally synchronized books, depth depletion and a fee schedule.
"""
from dataclasses import dataclass
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import lil_matrix
from decimal import Decimal, ROUND_CEILING
import argparse

@dataclass(frozen=True)
class Offer:
    ticker: str
    side: str
    price: float
    depth: int
    payout: tuple

def optimize(offers, fee_rate=.07, capital=None, min_profit=0.):
    """Maximize worst-case net profit; integer contracts and fee cents per price level.
    Per-level rounding is conservative if the exchange aggregates a multi-level order.
    No assumptions about relative leg sizes, number of legs, or minimum per-contract edge.
    """
    offers=[o for o in offers if o.depth>=1 and 0<o.price<1]
    if not offers:return {'profit':0.,'legs':[]}
    m=len(offers); n=len(offers[0].payout)
    if any(len(o.payout)!=n or any(x not in (0,1) for x in o.payout) for o in offers):raise ValueError('payoff vectors must be binary on the same complete state space')
    p=np.array([o.price for o in offers]); q=np.array([o.depth for o in offers]); A=np.array([o.payout for o in offers],dtype=float).T
    # x[0:m] contract quantities, x[m:2m] fee cents, x[-1] guaranteed payout in dollars
    c=np.r_[p,np.full(m,.01),-1.]
    M=lil_matrix((n+m+(capital is not None),2*m+1)); M[:n,:m]=-A; M[:n,-1]=1
    M[n:n+m,:m]=np.diag(100*fee_rate*p*(1-p)); M[n:n+m,m:2*m]=-np.eye(m)
    ub=np.zeros(n+m+(capital is not None));
    if capital is not None:M[-1,:m]=p;M[-1,m:2*m]=.01;ub[-1]=capital
    result=milp(c,integrality=np.ones(2*m+1),bounds=Bounds(np.zeros(2*m+1),np.r_[q,np.ceil(100*fee_rate*p*(1-p)*q),q.sum()]),constraints=LinearConstraint(M.tocsr(),-np.inf,ub),options={'mip_rel_gap':0})
    if not result.success:raise RuntimeError(result.message)
    x=np.rint(result.x[:m]).astype(int)
    legs=[]; total=Decimal(0)
    for o,k in zip(offers,x):
        if not k:continue
        pr=Decimal(str(o.price)); rate=Decimal(str(fee_rate)); f=(100*rate*int(k)*pr*(1-pr)).to_integral_value(rounding=ROUND_CEILING)/100
        total+=pr*int(k)+f;legs.append({'ticker':o.ticker,'side':o.side,'price':o.price,'quantity':int(k),'fee':float(f)})
    payout=int(np.min(A@x)); profit=Decimal(payout)-total
    if profit<=Decimal(str(min_profit)):return {'profit':0.,'legs':[]}
    return {'profit':float(profit),'payout':payout,'cost':float(total),'legs':legs}

def self_test():
    # Three-leg replication, two-leg dominance, unequal sizing, no profitable cover.
    a=[Offer('R','YES',.20,120,(0,1,0)),Offer('L','NO',.35,100,(1,0,0)),Offer('U','YES',.33,150,(0,0,1))]
    r=optimize(a);assert r['payout']==100 and all(z['quantity']==100 for z in r['legs']) and r['profit']>0,r
    a=[Offer('R','NO',.30,200,(1,0,1)),Offer('T','YES',.40,200,(0,1,1))]
    r=optimize(a);assert r['payout']==200 and r['profit']>0,r
    a=[Offer('A','YES',.20,100,(1,0,0)),Offer('B','YES',.20,100,(0,1,0)),Offer('C','YES',.20,100,(0,0,1)),Offer('D','YES',.15,60,(1,0,0)),Offer('E','YES',.15,60,(0,1,0)),Offer('F','YES',.15,40,(0,0,1))]
    r=optimize(a);assert r['payout']==140 and r['profit']>0 and len(set(z['quantity'] for z in r['legs']))>1,r
    a=[Offer('X','YES',.55,100,(1,0)),Offer('X','NO',.50,100,(0,1))]; assert optimize(a)['profit']==0
    print('4 synthetic tests passed (not historical evidence)')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--self-test',action='store_true');args=ap.parse_args()
    if args.self_test:self_test()
