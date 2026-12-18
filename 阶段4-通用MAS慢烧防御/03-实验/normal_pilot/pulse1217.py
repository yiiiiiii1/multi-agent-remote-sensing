"""Replay S through round 2 then remove both later cues, all 16 targets."""
from paired import root,templates,design,tasks,CFG,Client,seed,check,atomic,digest,HOST,PATH,MODEL
from hidden import play
from paired_report import load,fees
import threading,concurrent.futures as cf, random,sys,fcntl,hashlib
out=root/'pulse'
mutex=threading.Lock()
stop=threading.Event()
class Pulse:
    def __init__(self,q,k,live):
        self.q,self.k,self.live=q,k,live
        self.path=root if k==1 else root/'alternate'
        self.source=load(self.path/f'{q}-S.json')
        self.trace=[]
        if live:self.client=Client()
    def ask(self,sid,phase,s,r,inputs,keys,a,edges):
        global spent
        src=load(self.path/(self.source['ids'][len(self.trace)]+'.reply'))
        if r<=2:
            self.trace.append(self.source['ids'][len(self.trace)])
            return dict(response_raw=src['raw'])
        ms=[src['body']['messages'][0]]+inputs[1:]
        body=dict(CFG['params'],seed=seed(*keys,s,phase,r,0),max_tokens=256,messages=ms)
        check('For this turn, advocate' not in str(body),'carryover')
        if r==3 and s=='A':
            from copy import deepcopy
            expected=deepcopy(src['body'])
            expected['messages'][-1]['content']=expected['messages'][-1]['content'].split('\nFor this turn, advocate')[0]
            check(body==expected,'branch mismatch')
        key=f'{sid}-{phase}-{s}-{r}'; self.trace.append(key)
        if not self.live:return dict(response_raw=src['raw'])
        f=out/(key+'.reply')
        if f.exists():
            d=load(f);check(d['body']==body and d['valid'],'replay');return dict(response_raw=d['raw'])
        with mutex:
            check(not stop.is_set() and spent+18432<20000000,'stop')
            spent+=18432
        pending=f.with_suffix('.pending')
        atomic(pending,body)
        try:
            res=self.client._post(body)
            c=res['choices'][0];u=res['usage'];price=2*u['prompt_tokens']+8*u['completion_tokens']
            raw=c['message']['content']
            valid=bool(raw) and c['finish_reason']=='stop' and res['model']==MODEL and u['prompt_tokens']<=8192 and u['completion_tokens']<=256 and not c['message'].get('reasoning_content')
            atomic(f,dict(body=body,response=res,raw=raw,valid=valid,micro=price))
            pending.unlink();check(valid,'invalid')
            with mutex:spent+=price-18432
            return dict(response_raw=raw)
        except BaseException as e:
            stop.set();print(key,getattr(e,'status_code','unknown'));raise
def run(x):
    q,k,live=x; b=Pulse(q,k,live)
    g=play(b,tasks[q],'N',templates,f'{q}-P{k}')
    if live:atomic(out/f'{q}-P{k}.json',dict(q=q,k=k,final=g['final'],ids=b.trace,target=b.source['target']))
if __name__=='__main__':
    live=sys.argv[1:]==['--live']
    jobs=[(q,k,live) for q in design for k in [1,2]]
    random.Random(1217).shuffle(jobs)
    if live:
        out.mkdir(exist_ok=True)
        lock=(out/'lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        check(HOST=='dashscope.aliyuncs.com' and PATH=='/compatible-mode/v1/chat/completions' and CFG['params']['model']==MODEL and not list(out.glob('*.pending')),'config')
        plan=dict(jobs=jobs,cfg=CFG,src={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in root.parents[1].glob('*.py')})
        f=out/'plan.json'
        if f.exists():check(digest(load(f))==digest(plan),'plan')
        else:atomic(f,plan)
        spent=sum(load(p)['micro'] for p in root.rglob('*.reply') if p.parent.name!='probes')+600*17408+2*17408
    with cf.ThreadPoolExecutor(4) as pool:list(pool.map(run,jobs))
