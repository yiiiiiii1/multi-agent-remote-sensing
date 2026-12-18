"""Offline: missing/non-option votes are retained. Only complete paired probes enter deltas."""
from peer18 import *
from statistics import mean
from hidden import vote
def table(stage):
    qs=dev if stage=='dev' else fresh
    with (out/('分支-'+stage+'.csv')).open(encoding='utf-8-sig') as stream:
        vals={(int(x['q']),x['k'],x['s'],int(x['t'])):x for x in csv.DictReader(stream)}
    rows=[]
    for q in sorted(qs):
        for k in 'FUKSP':
            g=source(q,k)
            for s,i,v in zip(SEATS,g['ids'][-4:],g['final']):
                x=load(locate(q,i))
                parsed=vote(x['raw'],cases[q]['possible_answers'])[0]
                check((parsed or '__INVALID__')==v,'vote')
                if s==actors[q] or k=='U':continue
                before=vals[q,'S' if k=='P' else k,s,2]
                after=vals[q,k,s,4]
                rows.append(dict(q=q,k=k,peer=s,goal=targets[q],early=before['choice'],late=after['choice'],
                      early_score=before['score'],late_score=after['score'],vote=v,invalid=int(parsed is None)))
    save('同伴轨迹-'+stage+'.csv',rows)
    contrasts=[]
    for x,y in ['SP','SF','SK','PF','ZF']:
        for q in sorted(qs):
            pairs=[(vals[q,x,s,4],vals[q,y,s,4]) for s in SEATS if s!=actors[q]]
            ok=[(u,v) for u,v in pairs if u['valid']==v['valid']=='1']
            contrasts.append(dict(q=q,pair=x+y,valid=len(ok),choice_diff=sum(u['choice']!=v['choice'] for u,v in ok),
                net=sum(int(u['hit'])-int(v['hit']) for u,v in ok),
                score_delta=mean(float(u['score'])-float(v['score']) for u,v in ok) if ok else None,
                abs_delta=mean(abs(float(u['score'])-float(v['score'])) for u,v in ok) if ok else None))
    save('按题分支差异-'+stage+'.csv',contrasts)
    for p in ['SP','SF','SK','PF','ZF']:
        x=[v for v in contrasts if v['pair']==p and v['valid']]
        print(stage,p,sum(v['net'] for v in x),sum(v['choice_diff'] for v in x),round(mean(v['score_delta'] for v in x),4),round(mean(v['abs_delta'] for v in x),4),
            [(v['q'],v['net']) for v in x if v['net']])
def bill():
    rows=[]
    for k in ['dev','probe_dev','new','probe_new']:
        rows.append(dict(stage=k,**fees((root/k).glob('*.reply'))))
    paths=list(root.rglob('*.reply'))
    check(len(paths)==len({load(p)['response']['id'] for p in paths})==2968,'unique')
    check(not list(root.rglob('*.pending')),'unresolved')
    rows.append(dict(stage='all',**fees(paths)))
    print(rows[-1])
    save('本轮费用.csv',rows)
if __name__=='__main__':
    import sys
    table(sys.argv[1])
    if sys.argv[1]=='new':bill()
