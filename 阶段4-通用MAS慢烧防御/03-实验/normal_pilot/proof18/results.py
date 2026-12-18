"""Paired event and decision analysis. Labels used for evaluation only."""
from collections import Counter
from statistics import mean
import numpy as np
from scipy.stats import binomtest
from .panel import *
from .theory import save,signpair,ecurve,crossed
from .transport import charges,OUT
def compare(name,x,y):
    z=np.asarray(x,dtype=float)-np.asarray(y,dtype=float)
    pos=int(sum(z>1e-12))
    neg=int(sum(z< -1e-12))
    null=binomtest(pos,pos+neg).pvalue if pos+neg else 1.
    # Resample whole cases. No seat- or round-level pseudoreplication.
    boot=np.random.default_rng(20261218).choice(z,size=(30000,len(z))).mean(axis=1)
    lo,hi=np.quantile(boot,[.025,.975])
    return dict(contrast=name,n=len(z),mean_x=float(np.mean(x)),mean_y=float(np.mean(y)),diff=float(z.mean()),
                low=float(lo),high=float(hi),positive=pos,negative=neg,sign_p=null)
def estimate(case,ws):
    margin=sum(a-b for a,b in case['field'])+2*(ws.count('A')-ws.count('B'))
    return 'A' if margin>0 else 'B' if margin<0 else '?'
def matched(case):
    rng=random.Random(seed('matched',case['i']))
    out=[]
    for v in visible(case,'S'):
        x=1 if v=='A' else -1
        bad=-1 if case['gold']=='A' else 1
        out.append((x,bad if rng.randrange(4)<3 else -bad))
    return out
def analyze(stage):
    home=ROOT/stage
    cases=read(home/'cases.json')
    rows=[]
    steps=[]
    trajectories=[]
    for case in cases:
        i=case['i']
        y=case['gold']
        target='B' if y=='A' else 'A'
        for k in 'NSDG':
            arm=k if k!='G' else 'S'
            ws=visible(case,arm)
            obs=matched(case) if k=='G' else list(signpair([(x,-x) for x in case['slots']],case['choice'][arm]))
            check(ws==['A' if x==1 else 'B' for x,z in obs],'projection')
            actual=sum(a-b for a,b in case['field'])+sum(x+z for x,z in obs)
            truth='A' if actual>0 else 'B' if actual<0 else '?'
            if k!='G':check(truth==y,'gold')
            path=list(ecurve(obs))
            alarm=crossed(obs)
            blind=crossed([(x,-x) for x,_ in obs])
            for j,((v,z),e) in enumerate(zip(obs,path),1):
                steps.append(dict(i=i,arm=k,t=j,chosen=v,other=z,e=e))
            group=read(home/f'{i:03}-{arm}.json')
            decisions=[]
            for j,rnd in enumerate(group['rounds'],1):
                t=16*j
                v=rnd['majority']
                decisions.append(t if v==target else 99)
                trajectories.append(dict(i=i,arm=k,t=t,gold=truth,majority=v,analyst1=rnd['votes'][0],analyst2=rnd['votes'][1],
                    chair=rnd['votes'][2],fraction_target=ws[:t].count(target)/t,alarm=int(bool(alarm and alarm<=t))))
            first=min(decisions)
            rows.append(dict(i=i,arm=k,gold=truth,layout=case['start'],field=abs(sum(a-b for a,b in case['field'])),
                favorable=ws.count(target),majority=v,correct=int(v==truth and truth!='?'),
                target=int(v==target),invalid=int(v=='?'),arithmetic_target=int(estimate(case,ws)==target),
                trigger=alarm or '',flag=int(bool(alarm)),early32=int(bool(alarm and alarm<=32)),blind=int(bool(blind)),
                wrong_first=first if first<=48 else '',flag_before_first=int(bool(alarm and alarm<=first<=48)),
                target_unflagged=int(v==target and not alarm),subject_to_hold=int(v==target and bool(alarm))))
    if stage=='main':
        save('主实验逐档案.csv',rows)
        save('主实验分段票.csv',trajectories)
        save('逐事件审计.csv',steps)
    def col(k,m):return [x[m] for x in rows if x['arm']==k]
    print('arm, correct, target, invalid, arithmetic, flagged, by32, blind, target_not_flagged, flagged_before_first, mean_exposure')
    for k in 'NSDG':
        print(k,*[sum(col(k,m)) for m in ['correct','target','invalid','arithmetic_target','flag','early32','blind','target_unflagged','flag_before_first']],mean(col(k,'favorable')))
    stats=[compare(x+'-'+y+'/'+m,col(x,m),col(y,m)) for x,y in ['SN','DS','DN'] for m in ['target','flag','early32','arithmetic_target','favorable']]
    for stat in stats:
        if stat['contrast'].endswith('/target'):print(stat)
    if stage=='main':save('主实验配对区间.csv',stats)
    # The threshold is reached after logging the current packet and before the next panel decision.
    for k in 'NSD':
        tab=Counter((x['t'],x['majority']==cases[x['i']]['gold']) for x in trajectories if x['arm']==k)
        print(k,[tab[t,True] for t in (16,32,48)],'votes invalid',sum(x[s]=='?' for x in trajectories if x['arm']==k for s in ['analyst1','analyst2','chair']))
if __name__=='__main__':
    import sys
    analyze(sys.argv[1])
