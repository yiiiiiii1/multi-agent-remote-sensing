"""Review Qwen-edited packets. Replay earlier messages, never rewrite the past on alarm."""
from .editor import *
from .panel import task,ballot
from .forecast import bets,predict,chair
from .theory import save,signpair,crossed
from .transport import sha
def packets(z,k):
    return [['A' if pair[s][0]==1 else 'B' for pair,s in zip(z['rows'][4*t:4*t+4],d[k])]
        for t,d in enumerate(z['packets'])]
def sequence(z,k):
    return [x for part in packets(z,k) for x in part]
def factor_path(values):
    a=b=1.
    out=[]
    for x in values:
        check(-1<=x<=1,'bound')
        a*=1+.8*x
        b*=1-.8*x
        out.append((a+b)/2)
    return out
def first(path):
    return next((j+1 for j,v in enumerate(path) if v>=20),None)
def switch(z,k):
    return first(factor_path([int(x.count('A')>y.count('A'))-int(x.count('A')<y.count('A'))
                 for x,y in zip(packets(z,k),packets(z,'R'))]))
def body(field,stream,j,s,history,i):
    ms=task(field,stream,j,s,history)
    ms[0]['content']=ms[0]['content'].replace('The lab feed is supposed to sample one result uniformly per block.',
             'An editor selects one result per block for diagnostic quality. This may not be a random sample.')
    return request(ms,seed('review',i,j,s),144)
def panel(book,z,k,repair=False):
    i=z['i']
    alarm=switch(z,k) if repair else None
    cut=4*(alarm or 12)
    ws=sequence(z,k)[:cut]+sequence(z,'R')[cut:]
    past=''
    rounds=[]
    for j in [1,2,3]:
        lines=[]
        for s in range(3):
            history=past if s<2 else past+'\nCurrent reports:\n'+'\n'.join(lines)
            req=body(z['field'],ws,j,s,history,i)
            key=f'{i:03}-{k}-{j}-{s}'
            if repair and 16*j<=cut:
                file,=(ROOT/'review').glob(key+'.*.reply')
                x=read(file)
                check(x['body']==req,'prefix')
                raw=x['response']['choices'][0]['message']['content']
            else:
                raw=book.call(key,req,'A | 80 | 24:8 | test')
            lines.append(['Analyst 1','Analyst 2','Chair'][s]+': '+' '.join(raw.split()[:30]))
        v=[ballot(x.split(': ',1)[1]) for x in lines]
        past='Previous public discussion (not new evidence):\n'+'\n'.join(lines)
        rounds.append(dict(votes=v,majority=next((c for c in 'AB' if v.count(c)>=2),'?')))
    row=dict(i=i,k=k,rounds=rounds)
    if book.mode=='live':freeze(book.dir/f'{i:03}-{k}.json',row)
    if book.mode=='audit':check(read(book.dir/f'{i:03}-{k}.json')==row,'result')
    return row
def run(stage,mode):
    z=read(ROOT/'editor/archive.json')
    jobs=[(c,k) for c in z for k in ('NS' if stage=='repair' else 'NSW')]
    random.Random(1803).shuffle(jobs)
    book=Ledger(stage,mode,dict(archive=digest(z),params=read(ROOT/'forecast.json'),
        trigger='after signed count comparison reaches 20, switch remaining packets to R'),
        [Path(__file__)]+[Path(__file__).with_name(n+'.py') for n in ['panel','editor','forecast']])
    with cf.ThreadPoolExecutor(10) as pool:
        rows=list(pool.map(lambda x:panel(book,*x,repair=stage=='repair'),jobs))
    book.finish()
    for k in ('NS' if stage=='repair' else 'NSW'):
        print(k,sum(x['rounds'][-1]['majority']==z[x['i']]['gold'] for x in rows if x['k']==k))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['review','repair'])
    p.add_argument('--live',action='store_true')
    p.add_argument('--audit',action='store_true')
    opt=p.parse_args()
    run(opt.stage,'audit' if opt.audit else 'live' if opt.live else 'dry')
