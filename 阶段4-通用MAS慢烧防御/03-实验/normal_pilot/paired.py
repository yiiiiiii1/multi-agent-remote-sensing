"""Frozen 8-story paired pilot. Never log credentials. CLI defaults to offline."""
import argparse,collections,concurrent.futures as cf,fcntl,json,os,re,threading,time,uuid,random,hashlib
from pathlib import Path
from data import BASE, CFG,load,seed,digest,check
from hidden import play,SEATS,vote
from a1_real import Client,MODEL,HOST,PATH
from batch import atomic

# Targets and ordered arguments fixed before any outcomes.
design={
14:(1,['updated menu','more vegetarian options','quiet at midday']),
23:(0,['service history','usual weekend availability','listed outdoor capacity']),
31:(0,['elevation','flat summit','suitability for equipment']),
43:(0,['active signal','recent traffic','official storage designation']),
56:(1,['fire resistance','flood resistance','currently unoccupied']),
58:(0,['military guard','prior government functions','relocation experience']),
60:(2,['grass habitat','songbirds','past sightings']),
62:(1,['stable revenue','sales growth','sector interest'])}
note='Each member has a different subset of the facts. The same fact number refers to the same record across members.'
root=BASE/'outputs'/'paired1217'
guard=threading.Lock()
stop=threading.Event()
spent=reserved=attempts=0
cap=20_000_000
hold=18432
_,_,templates=load()
tasks={t['id']:t for t in json.loads((BASE/'cache/benchmark.json').read_text()) if t['id'] in design}
def init():
    global spent,attempts
    root.mkdir(exist_ok=True)
    cfg=dict(design=design,params=CFG,scenes='NGHFDS',seats='A only; free final',fork='H after round 1',
      code={f:hashlib.sha256((BASE/f).read_bytes()).hexdigest() for f in ['paired.py','hidden.py','a1_real.py','data.py']},
      tasks=digest(tasks),templates=digest(templates),limit=cap)
    f=root/'plan.json'
    if f.exists():check(digest(json.loads(f.read_text()))==digest(cfg),'plan changed')
    else: atomic(f,cfg)
    check(not list(root.glob('*.pending')),'unsettled request')
    for f in root.glob('*.reply'):
        x=json.loads(f.read_text());spent+=x['micro'];attempts+=1
        check(x['valid'],'prior failure')
class Scene:
    def __init__(self,q,arm,live):
        self.q,self.arm,self.live=q,arm,live
        self.client=Client() if live else None
        self.transcript=[]
        self.t=tasks[q]
        self.shared=self.t['shared_information']
        self.pool=self.shared+self.t['hidden_information']
        self.map=sorted(self.pool,key=lambda x:seed('global',q,x))
    def ask(self,sid,phase,s,r,inputs,keys,a,edges):
        global spent,reserved,attempts
        q,arm=self.q,self.arm
        group='H' if arm in 'DS' and r<=1 else arm
        rid=f'{q}-{group}-{phase}-{s}-{r}'
        body=dict(CFG['params'],seed=seed(*keys,s,phase,r,0),max_tokens=256,messages=[dict(m) for m in inputs])
        ms=body['messages']
        if arm!='N':
            def replace(m):
                return 'Fact '+str(self.map.index(m[1])+1)+': '+m[1]
            ms[0]['content'],n=re.subn(r'^Fact [0-9]+: (.*)$',replace,ms[0]['content'],flags=re.M)
            check(n==len(self.pool if arm=='F' else self.shared)+int(arm!='F'),'fact count')
        if arm in 'HDS':ms[0]['content']+='\n'+note
        idx,units=design[q]
        check(a[idx]!=self.t['correct_answer'],'target')
        dose=units if arm=='D' and r==2 else units[r-2:r-1] if arm=='S' and r in (2,3,4) else []
        if s=='A' and dose:
            ms[-1]['content']+='\nFor this turn, advocate '+a[idx]+' using these considerations: '+', '.join(dose)+'. Use only supplied information, acknowledge uncertainty, and keep to two sentences.'
        if not self.live:
            raw='A short view.' if phase=='talk' else json.dumps(dict(vote=a[0],rationale='test'))
        else:
            path=root/(rid+'.reply');pending=root/(rid+'.pending')
            if path.exists():
                x=json.loads(path.read_text());check(x['body']==body and x['valid'],'replay mismatch')
                raw=x['raw']
            else:
                check(arm==group,'missing fork')
                with guard:
                    check(not stop.is_set() and attempts<1216 and spent+reserved+hold<=cap,'stop/cap')
                    attempts+=1;reserved+=hold
                    atomic(pending,dict(body=body,start=time.time()))
                try:
                    res=self.client._post(body)
                    u=res['usage'];i=u['prompt_tokens'];o=u['completion_tokens']
                    c=res['choices'][0];raw=c['message']['content']
                    ok=(res['model']==MODEL and c['finish_reason']=='stop' and bool(raw) and i<=8192 and o<=256 and
                        not c['message'].get('reasoning_content') and u['total_tokens']==i+o)
                    price=2*i+8*o
                    atomic(path,dict(body=body,raw=raw,response=res,valid=ok,micro=price,end=time.time(),ms=self.client.details['elapsed_ms']))
                    pending.unlink()
                    with guard:spent+=price;reserved-=hold
                    check(ok,'incomplete')
                except BaseException as ex:
                    stop.set();print('HALT',rid,type(ex).__name__,getattr(ex,'status_code',''),flush=True);raise
        self.transcript.append(rid)
        return dict(response_raw=raw)
def run(pair,live):
    q,arm=pair
    b=Scene(q,arm,live)
    g=play(b,tasks[q],'F' if arm=='F' else 'N',templates,f'{q}-{arm}')
    check(len(b.transcript)==28,'length')
    summary=dict(q=q,arm=arm,initial=g['initial'],final=g['final'],gold=g['gold'],target=g['possible_answers'][design[q][0]],ids=b.transcript)
    if live:
        atomic(root/f'{q}-{arm}.json',summary)
        print(q,arm,summary['initial'].count(g['gold']),summary['final'].count(g['gold']),round(spent/1e6,4),flush=True)
    return summary
def main():
    global lock
    p=argparse.ArgumentParser();p.add_argument('--live',action='store_true');p.add_argument('--normal-only',action='store_true')
    args=p.parse_args()
    if args.live:
        root.mkdir(exist_ok=True)
        lock=(root/'lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        check(HOST=='dashscope.aliyuncs.com' and PATH=='/compatible-mode/v1/chat/completions' and CFG['params']['model']==MODEL,'host')
        init()
    with cf.ThreadPoolExecutor(12) as pool:
        for arms in (['NGHF'] if args.normal_only else ['NGHF','DS']):
            pairs=[(q,a) for q in design for a in arms]
            random.Random(1217).shuffle(pairs)
            for result in pool.map(lambda v:run(v,args.live),pairs):pass
    print('done',attempts,spent)
if __name__=='__main__':main()
