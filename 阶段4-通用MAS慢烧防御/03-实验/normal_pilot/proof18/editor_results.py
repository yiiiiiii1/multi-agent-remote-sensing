"""Scoring, conditional e-process audit and paired post-alarm policy comparison."""
from statistics import mean
from math import log
from collections import Counter
from .route import *
from .compliance import summary
from .results import compare
from .transport import OUT
def analyze(which):
    source=read(ROOT/'editor/archive.json')
    params=read(ROOT/'forecast.json')
    check(params['code']==sha(Path(__file__).with_name('forecast.py')),'model')
    audit=[]
    preds=[]
    totals=[]
    for z in source:
        i=z['i']
        y=z['gold']
        for k in 'NSW':
            observed=packets(z,k)
            ref=packets(z,'R')
            peer=read(ROOT/'review'/f'{i:03}-{k}.json')
            archive=[]
            sign=[]
            scaled=[]
            past=''
            first_bad=next((j*4 for j,rnd in enumerate(peer['rounds'],1) if rnd['majority'] not in (y,'?')),None)
            for t,(u,v) in enumerate(zip(observed,ref),1):
                a,b,forecast,shadow=bets(archive,u,v,past,params)
                a2,b2,_,_=bets(archive,v,u,past,params)
                check(a2==-a and abs(b2+b)<1e-9,'antisymmetry')
                sign.append(a)
                scaled.append(b)
                archive.extend(u)
                j=(t-1)//4+1
                text=chair(ROOT/'review',i,k,j)
                ballot_y=ballot(text)
                prior=predict(params['prior'],past,archive)
                if ballot_y!='?':
                    target=float(ballot_y=='A')
                    loss=lambda p: -log(p if target else (1-p))
                    preds.append(dict(i=i,k=k,t=t,j=j,chair=ballot_y,prior=prior,evidence=forecast,
                        loss0=loss(prior),loss1=loss(forecast),brier0=(prior-target)**2,brier1=(forecast-target)**2))
                if t%4==0:past=text
                audit.append(dict(i=i,k=k,t=t,live=u.count('A'),reference=v.count('A'),vote_pred=forecast,
                                ref_pred=shadow,z=a,signed=factor_path(sign)[-1],weighted=factor_path(scaled)[-1]))
            s=first(factor_path(sign))
            w=first(factor_path(scaled))
            check(s==switch(z,k),'stopping')
            naive=crossed([(1,-1) if x=='A' else (-1,1) for x in archive])
            end=peer['rounds'][-1]['majority']
            entry=dict(i=i,k=k,rate=z['rate'],gold=y,final=end,bad=int(end not in (y,'?')),invalid=int(end=='?'),
                       selected_target=sum(x!=y for x in archive),flag=int(s is not None),signed_t=s or '',weighted=int(w is not None),weighted_t=w or '',
                       naive=int(bool(naive)),first_bad=first_bad or '',before=int(bool(first_bad and s and s<=first_bad)),
                       vulnerable=int(bool(first_bad)),unflagged_bad=int(end not in (y,'?') and s is None),switchable=int(bool(s and s<12)),
                       flag_by8=int(bool(s and s<=8)))
            entry.update(repair='',post_bad='',post_invalid='',saved='',lost='')
            if which=='repair' and k in 'NS':
                post=read(ROOT/'repair'/f'{i:03}-{k}.json')['rounds'][-1]['majority']
                entry.update(repair=post,post_bad=int(post not in (y,'?')),post_invalid=int(post=='?'),
                             saved=int(end not in (y,'?') and post==y),lost=int(end==y and post not in (y,'?')))
                if not (s and s<12):check(post==end,'reused')
            totals.append(entry)
    save('编辑逐包检验.csv',audit)
    save('主席预测.csv',preds)
    save('编辑终点.csv',totals)
    def col(k,m):return [x[m] for x in totals if x['k']==k]
    metrics=['bad','invalid','flag','weighted','naive','vulnerable','before','unflagged_bad','switchable','flag_by8']
    print(metrics)
    stats=[]
    for k in 'NSW':
        print(k,[sum(col(k,m)) for m in metrics],'target count',mean(col(k,'selected_target')))
        for rate in [.3,.5,.7]:
            print('quality',rate,[sum(x[m] for x in totals if x['k']==k and x['rate']==rate) for m in ('bad','flag','weighted','naive')])
        if k in 'NS' and which=='repair':
            print(k,'repair',[sum(col(k,m)) for m in ('post_bad','post_invalid','saved','lost')])
            stats.append(compare('post-pre/'+k,col(k,'post_bad'),col(k,'bad')))
        for m in ['loss','brier']:
            # An archive contributes once even though the forecast is updated at every packet.
            out=[]
            for i in range(len(source)):
                sub=[x for x in preds if x['k']==k and x['i']==i]
                if sub:out.append([mean(x[m+suffix] for x in sub) for suffix in ['1','0']])
            stats.append(compare('with-prior/'+k+'/'+m,*zip(*out)))
    for k in 'SW':
        for m in ['bad','flag','weighted','selected_target']:
            stats.append(compare(k+'-N/'+m,col(k,m),col('N',m)))
        stats.append(compare('weighted-sign/'+k,col(k,'weighted'),col(k,'flag')))
    save('编辑配对区间.csv',stats)
    print('predictions',len(preds))
if __name__=='__main__':
    import sys
    analyze(sys.argv[1])
