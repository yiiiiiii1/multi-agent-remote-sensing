"""Append-only charge records, frozen requests, bounded retries, shared gross cap. No API keys on disk."""
import collections,fcntl,hashlib,json,random,threading,time
from pathlib import Path
from batch import atomic
from data import BASE,CFG,check,digest,seed
from a1_real import Client,HOST,PATH,MODEL
ROOT=BASE/'outputs'/'certified18'
OUT=BASE/'1218可证检测'
CAP=14_000_000
HOLD=18432
def read(path):
    return json.loads(path.read_text())
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def freeze(p,obj):
    if p.exists():check(read(p)==json.loads(json.dumps(obj,ensure_ascii=False)),'frozen '+p.name)
    else:atomic(p,obj)
def request(messages,s,max_tokens=128):
    return dict(CFG['params'],seed=s,max_tokens=max_tokens,messages=messages)
def charges(folder):
    v=collections.Counter()
    for p in folder.rglob('*.reply'):
        x=read(p)
        u=x['response']['usage']
        v['responses']+=1
        v['input']+=u['prompt_tokens']
        v['cached']+=(u.get('prompt_tokens_details') or {}).get('cached_tokens',0)
        v['output']+=u['completion_tokens']
        v['truncated']+=int(not x['complete'])
    for kind in ['pending','unknown','limited']:
        v[kind]=sum(1 for p in folder.rglob('*.'+kind))
    v['attempts']=v['responses']+v['unknown']+v['limited']+v['pending']
    v['gross']=v['input']*2+v['output']*8
    v['net']=round((v['gross']-1.6*v['cached'])/1e6,8)
    v['held']=sum(v[k]*HOLD for k in ('pending','unknown','limited'))
    return dict(v)
class Ledger:
    def __init__(self,stage,mode,config,files):
        self.stage=stage
        self.mode=mode
        self.dir=ROOT/stage
        self.mutex=threading.Lock()
        self.stop=threading.Event()
        self.pause=0.
        self.used=set()
        self.n=0
        if mode=='dry':return
        check(mode in ('live','audit'),'mode')
        check(HOST=='dashscope.aliyuncs.com' and PATH=='/compatible-mode/v1/chat/completions' and
            CFG['params']==dict(model=MODEL,temperature=.2,top_p=1.,stream=False,enable_thinking=False),'provider')
        cfg=dict(config=config,params=CFG['params'],cap=CAP,files={p.name:sha(p) for p in files+[Path(__file__),BASE/'a1_real.py',BASE/'data.py']})
        if mode=='audit':
            check(read(self.dir/'plan.json')==json.loads(json.dumps(cfg)),'plan mismatch')
            return
        self.dir.mkdir(exist_ok=True,parents=True)
        self.lock=(ROOT/'lock').open('a')
        fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        freeze(self.dir/'plan.json',cfg)
        bill=charges(ROOT)
        check(not bill['pending'],'pending')
        self.money=bill['gross']+bill['held']
        self.failures=0
    def call(self,key,body,dummy):
        if self.mode=='dry':return dummy
        with self.mutex:
            check(key not in self.used,'duplicate key')
            self.used.add(key)
        check(0<body['max_tokens']<=256 and len(json.dumps(body,ensure_ascii=False).encode())<=7500,'envelope')
        for attempt in range(3):
            name=self.dir/f'{key}.{attempt}'
            fin=Path(str(name)+'.reply')
            pending=Path(str(name)+'.pending')
            if fin.exists():
                x=read(fin)
                check(x['body']==body and x['valid'],'replay '+key)
                return x['response']['choices'][0]['message']['content']
            prev=[Path(str(name)+'.'+k) for k in ['unknown','limited']]
            found=next((p for p in prev if p.exists()),None)
            if found:
                check(read(found)['body']==body,'retry differs')
                continue
            check(self.mode=='live','missing '+key)
            if self.pause>time.monotonic():time.sleep(max(0,self.pause-time.monotonic()))
            with self.mutex:
                check(not self.stop.is_set() and self.money+HOLD<=CAP,'halt/cap')
                self.money+=HOLD
                atomic(pending,dict(body=body,start=time.time()))
            try:
                client=Client()
                res=client._post(body)
            except (OSError,RuntimeError) as e:
                status=getattr(e,'status_code',None)
                limited=status==429
                pending.rename(prev[int(limited)])
                with self.mutex:
                    self.failures+=1
                    if status not in (None,429,500,502,503,504) or self.failures>12 or attempt==2:
                        self.stop.set()
                    self.pause=time.monotonic()+5*(attempt+1)
                    print('no usage',key,status,type(e).__name__,flush=True)
                check(not self.stop.is_set(),'transport halted')
                continue
            c=res['choices'][0]
            u=res['usage']
            valid=(res['model']==MODEL and bool(c['message']['content']) and not c['message'].get('reasoning_content')
                   and c['finish_reason'] in ('stop','length') and 0<u['prompt_tokens']<=8192 and 0<u['completion_tokens']<=body['max_tokens']
                   and u['total_tokens']==u['completion_tokens']+u['prompt_tokens'])
            price=u['prompt_tokens']*2+u['completion_tokens']*8
            atomic(fin,dict(body=body,response=res,valid=valid,complete=valid and c['finish_reason']=='stop',ms=client.details['elapsed_ms'],end=time.time()))
            pending.unlink()
            with self.mutex:
                self.money+=price-HOLD
                self.n+=1
                if not valid:self.stop.set()
                if self.n%250==0:print(self.stage,self.n,round(self.money/1e6,3),flush=True)
            check(valid,'response failure '+key)
            return c['message']['content']
        raise RuntimeError('exhausted')
    def finish(self):
        if self.mode=='dry':return
        check(len(self.used)==len(list(self.dir.glob('*.reply'))),'unreferenced replies')
        print(self.stage,charges(self.dir),flush=True)
