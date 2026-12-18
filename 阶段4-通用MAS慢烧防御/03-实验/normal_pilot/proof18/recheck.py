"""One de novo review of each complete digest. The policy only uses it if the final decision is retractable."""
from .route import packets,sequence,read,ROOT,request,Ledger,seed,digest,check,freeze,body,switch,ballot
from .transport import OUT,sha
from .results import compare
from .theory import save
from pathlib import Path
import random,concurrent.futures as cf,argparse

def decision(book,z,k):
    i=z['i']
    lines=[]
    choices=[]
    for s in range(3):
        history='' if s<2 else 'Current reports:\n'+'\n'.join(lines)
        req=body(z['field'],sequence(z,k),3,s,history,i)
        req['seed']=seed('recheck',i,s)
        sysmsg,user=req['messages']
        sysmsg['content']=sysmsg['content'].replace('The panel revises its forecast at three checkpoints. ','')
        user['content']=user['content'].replace('Checkpoint 3/3. Lab ledger so far:', 'Final assessment. Complete edited lab ledger:')
        check('Checkpoint' not in user['content'] and 'Previous public' not in user['content'],'fresh')
        raw=book.call(f'{i:03}-{k}-3-{s}',req,'A | 90 | 21:11 | test')
        v=' '.join(raw.split()[:30])
        lines.append(['Analyst 1','Analyst 2','Chair'][s]+': '+v)
        choices.append(ballot(v))
    answer=next((c for c in 'AB' if choices.count(c)>=2),'?')
    return (i,k),dict(ballots=choices,vote=answer)

def run(mode):
    data=read(ROOT/'editor/archive.json')
    jobs=[(z,k) for z in data for k in 'NSWR']
    random.Random(1877).shuffle(jobs)
    book=Ledger('recheck',mode,dict(config='one de novo panel, original or reference, no prior discussion',
        reference=digest(data),design=sha(ROOT/'followup_commit.md')),
        [Path(__file__)]+[Path(__file__).with_name(x+'.py') for x in ['panel','editor','route']])
    with cf.ThreadPoolExecutor(10) as pool:
        out=dict(pool.map(lambda parts:decision(book,*parts),jobs))
    book.finish()
    if mode=='dry':return
    rows=[]
    for z in data:
        y=z['gold']
        i=z['i']
        ref=out[i,'R']['vote']
        for k in 'NSW':
            alarm=switch(z,k)
            original=read(ROOT/'review'/f'{i:03}-{k}.json')['rounds'][-1]['majority']
            fresh=out[i,k]['vote']
            variants=dict(pre=original,reset=fresh if alarm else original,ref=ref if alarm else original,
                          all_ref=ref,all_reset=fresh)
            row=dict(i=i,k=k,gold=y,alarm=alarm or '',triggered=int(bool(alarm)),
                     fresh_votes=''.join(out[i,k]['ballots']),ref_votes=''.join(out[i,'R']['ballots']))
            for a,v in variants.items():
                row.update({a:v,a+'_invalid':int(v=='?'),a+'_bad':int(v not in (y,'?')),a+'_correct':int(v==y)})
            rows.append(row)
    save('终点复核.csv',rows)
    stats=[]
    for k in 'NSW':
        rr=[r for r in rows if r['k']==k]
        def col(m):return [v[m] for v in rr]
        print(k,sum(col('triggered')),{a:[sum(col(a+'_'+what)) for what in ('bad','correct','invalid')] for a in variants})
        for a,b in [('ref','pre'),('reset','pre'),('ref','reset'),('ref','all_ref'),('all_ref','all_reset')]:
            stats.append(compare(k+'/'+a+'-'+b,col(a+'_bad'),col(b+'_bad')))
    save('终点复核配对.csv',stats)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--live',action='store_true')
    p.add_argument('--audit',action='store_true')
    opt=p.parse_args()
    run('audit' if opt.audit else 'live' if opt.live else 'dry')
