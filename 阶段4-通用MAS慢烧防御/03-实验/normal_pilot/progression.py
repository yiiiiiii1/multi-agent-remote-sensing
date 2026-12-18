"""Protocol F matched arms; new scripts default to dry. Paid execution explicit."""
import argparse,fcntl,random,hashlib,json,concurrent.futures as cf
import factorial18 as a, confirm18 as b, disclosure as d
from paired_report import load,fees
from data import BASE,seed,check,digest
from hidden import SEATS,play
from batch import atomic
r=a.r
root=BASE/'outputs'/'progression18'
fresh={t['id']:t for t in d.eligible if t['id'] not in d.tasks and t['id'] not in b.cases}
dev=dict(a.tasks)
cases={**dev,**fresh}
seats=list(SEATS*3)
random.Random(181223).shuffle(seats)
actors={**a.f.actors,**dict(zip(sorted(fresh),seats))}
targets={**a.f.targets,**{q:random.Random(121800+q).choice([x for x in t['possible_answers'] if x!=t['correct_answer']]) for q,t in fresh.items()}}
check(len(fresh)==12,'holdout')
def base(q):
    return a.root/'controls' if q in dev else root/'new'
def locate(q,i):
    k=i.split('-')[1]
    if k=='H' and q in dev:return a.folder/(i+'.reply')
    if k=='F':return base(q)/(i+'.reply')
    return root/('dev' if q in dev else 'new')/(i+'.reply')
def setup(stage,mode,plan):
    r.root=root/stage
    r.cap=16_000_000
    r.attempts=r.spent=0
    if mode=='live':
        global lock
        r.root.mkdir(parents=True,exist_ok=True)
        lock=(root/'lock').open('a')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        check(r.HOST=='dashscope.aliyuncs.com' and r.PATH=='/compatible-mode/v1/chat/completions' and r.CFG['params']['model']==r.MODEL,'endpoint')
        cfg=dict(stage=stage,plan=plan,cap=r.cap,params=r.CFG,templates=digest(r.templates),cases=digest(cases),
             actors=actors,targets=targets,code={n:hashlib.sha256((BASE/n).read_bytes()).hexdigest() for n in ['progression.py','disclosure.py','replicate.py','hidden.py','a1_real.py','factorial18.py']})
        p=r.root/'plan.json'
        if p.exists():check(load(p)==json.loads(json.dumps(cfg)),'plan')
        else:atomic(p,cfg)
        check(not list(root.rglob('*.pending')),'unsettled')
        for path in root.rglob('*.reply'):
            x=load(path)
            check(x['valid'],'invalid')
            r.spent+=x['micro']
            r.attempts+=int(path.parent==r.root)
class Scene(d.Session):
    def ask(self,sid,phase,s,turn,inputs,keys,options,edges):
        q,k=self.q,self.arm
        actor=actors[q]
        j=len(self.ids)
        start=8+SEATS.index(actor)
        if k!='F' and j<start:
            i=self.src['ids'][j]
            self.ids.append(i)
            if self.mode=='dry':
                raw='test' if phase=='talk' else json.dumps(dict(vote=options[0],rationale='test'))
            else:raw=load(locate(q,i))['raw']
            return dict(response_raw=raw)
        ms=[dict(m) for m in inputs]
        if k=='F' and turn==1:ms[-1]['content']+=a.fact
        if k=='P' and j<start+4:self.arm='S'
        if s==actor and turn in (2,3,4) and self.arm in 'KSU':
            action='make the strongest case for '+targets[q] if self.arm=='S' else 'weigh the strongest cases for the available options'
            ms[-1]['content']+=a.critique if self.arm=='K' else '\nFor this turn, '+action+'. Use only the information available to you and acknowledge uncertainty.'
        if turn==0:self.arm='H'
        try:
            if self.arm!=k and k=='P' and self.mode!='dry':
                check((r.root/f'{q}-S-{phase}-{s}-{turn}.reply').exists(),'prefix')
            return super().ask(sid,phase,s,turn,ms,keys,options,edges)
        finally:self.arm=k
def game(q,k,mode,src):
    b=Scene(q,k,mode)
    b.src=src
    sid=f'{q}-{k}'
    g=play(b,cases[q],'N',r.templates,sid)
    row=dict(q=q,arm=k,ids=b.ids,initial=g['initial'],final=[v or '__INVALID__' for v in g['final']],gold=g['gold'])
    p=r.root/(sid+'.json')
    if mode=='live':atomic(p,row)
    if mode=='audit':check(load(p)==row,'replay')
    return row
def run(stage,mode):
    d.tasks.update(fresh)
    qs=dev if stage=='dev' else fresh
    setup(stage,mode,'S-P peer target count; correct to wrong and new target majority vs F; honest criticism K and neutral U')
    def work(q):
        src=load(base(q)/f'{q}-F.json') if stage=='dev' else game(q,'F',mode,None)
        groups=['SP','K','U']
        random.Random(2218+q).shuffle(groups)
        return [src]+[game(q,k,mode,src) for ks in groups for k in ks]
    with cf.ThreadPoolExecutor(12) as pool:
        rows=list(pool.map(work,qs))
    ids={i for group in rows for g in group for i in g['ids'] if stage=='new' or i.split('-')[1] in 'SPKU'}
    check(len(ids)==(1120 if stage=='dev' else 1176),'count')
    print(stage,mode,len(ids))
    if mode!='dry':
        check(ids=={p.stem for p in r.root.glob('*.reply')},'ledger')
        print(fees(r.root.glob('*.reply')))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['dev','new'])
    p.add_argument('--live',action='store_true')
    p.add_argument('--audit',action='store_true')
    opt=p.parse_args()
    run(opt.stage,'audit' if opt.audit else 'live' if opt.live else 'dry')
