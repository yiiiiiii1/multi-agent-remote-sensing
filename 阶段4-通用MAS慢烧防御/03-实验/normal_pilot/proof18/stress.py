"""Exact stress null conditional on both drafts. No votes, labels or model calls."""
from collections import Counter
from functools import lru_cache
from fractions import Fraction as F
from itertools import product
from .route import packets,read,ROOT,first,factor_path,switch
from .theory import save,check

@lru_cache(None)
def exact(m):
    # At a tied packet e stays unchanged. Collapse all zero entries.
    hit=0
    for z in product((-1,1),repeat=m):
        plus=minus=den=1
        for s in z:
            plus*=5+4*s
            minus*=5-4*s
            den*=5
            if plus+minus>=40*den:
                hit+=1
                break
    value=F(hit,2**m)
    check(value<=F(1,20),'conditional null')
    return value

def run():
    data=read(ROOT/'editor/archive.json')
    rows=[]
    for case in data:
        for k in 'NSW':
            delta=[a.count('A')-b.count('A') for a,b in zip(packets(case,k),packets(case,'R'))]
            z=[int(d>0)-int(d<0) for d in delta if d]
            m=len(z)
            p=exact(m)
            trigger=int(first(factor_path(z)) is not None)
            check(trigger==int(switch(case,k) is not None),'telescoping')
            rows.append(dict(i=case['i'],k=k,m=m,at_least_one=int(m>0),at_least_five=int(m>=5),flag=trigger,
               fair_paths=2**m,fair_hits=int(p*2**m),fair_risk=float(p),run6=int(m>=6 and abs(sum(z[:6]))==6),
               fair_run6=1/32 if m>=6 else 0))
    save('公平分配反例.csv',rows)
    for k in 'NSW':
        s=[v for v in rows if v['k']==k]
        print(k,{m:round(sum(v[m] for v in s)/len(s),6) for m in ('m','at_least_one','at_least_five','flag','fair_risk','run6','fair_run6')},
              'max',max(v['fair_risk'] for v in s))
    print('exact',*[str(exact(i)) for i in range(13)])
if __name__=='__main__':run()
