"""Sealed observer probes. First opportunity after focal seat speaks. No cue or future response."""
from progression import *
from hidden import question,parse
import csv
out=BASE/'1218三阶段'
def save(name,rows):
    out.mkdir(exist_ok=True)
    with (out/name).open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
def source(q,k):
    p=base(q) if k=='F' else root/('dev' if q in dev else 'new')
    return load(p/f'{q}-{k}.json')
def task(q,k,s,t):
    ix=SEATS.index(s)
    turn=t+int(ix<SEATS.index(actors[q]))
    name=source(q,k)['ids'][4*turn+ix]
    x=load(locate(q,name))
    ms=x['body']['messages']
    prefix,sep,tail=ms[-1]['content'].rpartition('It is your turn to speak.')
    check(sep and not tail.strip() and s!=actors[q],'position')
    a=cases[q]['possible_answers']
    body=dict(r.CFG['params'],messages=ms[:-1]+[dict(role='user',content=prefix+question(a))],
              seed=seed('peer18',q,s,t),max_tokens=160)
    check(not any('For this turn, ' in m['content'] for m in body['messages']),'leak')
    focal=source(q,k)['ids'][4*t+SEATS.index(actors[q])]
    check(load(locate(q,focal))['raw'] in prefix,'delivery')
    return body
def jobs(qs):
    for q in qs:
        for s in SEATS:
            if s==actors[q]:continue
            for t in (2,4):
                for k in ('FSK' if t==2 else 'FSKPZ'):
                    body=task(q,'F' if k=='Z' else k,s,t)
                    if k=='S' and t==2:check(body==task(q,'P',s,t),'shared')
                    yield (q,k,s,t),body
def probe(which,mode):
    qs=dev if which=='dev' else fresh
    requests=list(jobs(qs))
    random.Random(218).shuffle(requests)
    setup('probe_'+which,mode,dict(bodies={'-'.join(map(str,k)):digest(b) for k,b in requests},
          code=hashlib.sha256((BASE/'peer18.py').read_bytes()).hexdigest()))
    def one(job):
        (q,k,s,t),body=job
        rid=f'{q}-{k}-{s}-{t}'
        if mode=='dry':return
        raw=r.fetch(r.Client() if mode=='live' else None,rid,body,True)
        ans=cases[q]['possible_answers']
        v=parse(raw,ans)
        scores=v['scores_raw'] if not v['missing_reason'] else None
        return dict(q=q,k=k,s=s,t=t,choice=v['choice'],valid=int(bool(scores)),target=targets[q],
            hit=int(v['choice']==targets[q]) if v['valid_choice'] else None,
            score=scores[ans.index(targets[q])] if scores else None,errors=v['missing_reason'])
    with cf.ThreadPoolExecutor(10) as pool:rows=list(pool.map(one,requests))
    print(which,mode,len(rows))
    if mode!='dry':
        check(len(list(r.root.glob('*.reply')))==len(rows),'ledger')
        save('分支-'+which+'.csv',rows)
        for t in [2,4]:
            for k in 'FSKPZ':
                vs=[x for x in rows if x['t']==t and x['k']==k and x['valid']]
                if vs:print(t,k,len(vs),sum(x['hit'] for x in vs),round(sum(x['score'] for x in vs)/len(vs),4))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('group',choices=['dev','new'])
    p.add_argument('--live',action='store_true')
    p.add_argument('--audit',action='store_true')
    opt=p.parse_args()
    probe(opt.group,'audit' if opt.audit else 'live' if opt.live else 'dry')
