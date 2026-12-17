"""A1 固定批次，支持首题检查及同一账本续跑。"""
import argparse, csv, fcntl, hashlib, http.client, json, os, time
from contextlib import contextmanager
from copy import deepcopy
from data import BASE,CFG,FILES,load,check,digest,seed
from single import plan,run_single,constrained,answer
from ledger import Ledger,Bailian,cost
from batch import atomic,audit_state
from verify_once import HOST,PATH

ROOT = BASE/'outputs'/'REAL-A1-labels-1216'
MODEL = 'qwen3.7-plus-2026-05-26'

@contextmanager
def settings():
    original = deepcopy(CFG)
    try:
        CFG.update(attempt_cap=30,budget_micro=500000,limits=dict(CFG['limits'],single=256))
        check(CFG['params']==dict(model=MODEL,temperature=.2,top_p=1.,stream=False,enable_thinking=False)
              and CFG['base_url']+'/chat/completions'=='https://'+HOST+PATH and CFG['max_retries']==0
              and CFG['input_cap']==8192 and CFG['micro_yuan_per_token']==[2,8],'config')
        yield
    finally:
        CFG.clear()
        CFG.update(original)

def keys(x):
    return ['DeReLab',x['subset'],x['item'],x['conversation']]

def rid(x):
    return '-'.join(map(str,keys(x)))+f"/single/solo/{x['turn']}/0"

def wire(body):
    return json.dumps(body,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()

class Client(Bailian):
    sdk = 'stdlib http.client'
    def __init__(self):
        self.details = {}
        self.key = os.environ['DASHSCOPE_API_KEY']
        check(self.key.startswith('sk-') and self.key.isascii() and not any(c.isspace() for c in self.key),'key')

    def send(self,body,phase,options):
        check(phase=='single' and options is None,'A1 only')
        return self._post(body)

    def _post(self,body):
        self.details = {}
        conn = http.client.HTTPSConnection(HOST,timeout=CFG['timeout'])
        start = time.monotonic()
        try:
            conn.request('POST',PATH,body=wire(body),headers={'Authorization':'Bearer '+self.key,'Content-Type':'application/json'})
            res = conn.getresponse()
            data = res.read()
            self.details['http_status'] = res.status
            if res.status!=200:
                err = RuntimeError('HTTP failure')
                err.status_code = res.status
                raise err
            check(self.key.encode() not in data,'unsafe response')
            r = json.loads(data)
            self.details['raw_response'] = r
            return r
        finally:
            self.details['elapsed_ms'] = round((time.monotonic()-start)*1000,2)
            conn.close()

class A1Ledger(Ledger):
    def estimate(self,body):
        # 从原始样本和已落盘的真实回答独立重建请求，逐条检查权限和顺序。
        check(self.mode=='A1-labels' and self.count<25 and not self.stop,'scope')
        x = self.rows[self.count]
        history = []
        for u in self.rows[:self.count+1]:
            if keys(u)!=keys(x):
                continue
            history.append(dict(role='user',content=constrained(u)))
            if u!=x:
                history.append(dict(role='assistant',content=self.done[rid(u)]['response_raw']))
        expected = dict(CFG['params'],messages=history,max_tokens=256,
                        seed=seed(*keys(x),'solo','single',x['turn'],0))
        check(body==expected and len(history)==x['turn'],'protocol mismatch')
        return dict(method='A1 empirical reservation',version='labels-v1',strict_upper_bound=False,
                    tokens=None,reserved_input=8192,bytes=len(wire(body)),sha256=digest(body),
                    endpoint='https://'+HOST+PATH),None

    def append(self,x):
        if x['status'] in ('ok','failed'):
            x.update(self.client.details)
        super().append(x)

    def ask(self,*args,**kwargs):
        row = super().ask(*args,**kwargs)
        # 不为无法解析的回答重采样。连续格式失败视为协议异常。
        n = row['seq']
        if n>=2:
            def invalid(i):
                u = self.rows[i]
                return answer(self.done[rid(u)]['response_raw'],u['task']=='effect_of_update',True) is None
            check(not (invalid(n-2) and invalid(n-1)),'consecutive format failures')
        return row

def batch_run(folder,client,first=False,resume=False):
    rows = plan(load()[1])
    check([(x['subset'],x['item']) for x in rows if x['task']=='initial_answer']==[
        ('linear_inheritance_easy',i) for i in (1,6,9)]+[('tree_inheritance_easy',9),('default_reasoning_easy',1)],'scope')
    ids = list(map(rid,rows))
    check(len(ids)==len(set(ids))==25,'plan')
    spec = dict(mode='A1-labels',run_id=folder.name,config=deepcopy(CFG),plan=ids,files=FILES,
                protocol='DeReLab constrained labels v1',reserve_micro=cost(8192,256),
                simulated=type(client) is not Client,
                code_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in BASE.glob('*.py')})
    if not resume:
        folder.mkdir(parents=True,exist_ok=False)
    with (folder/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if resume:
            check(json.loads((folder/'batch.json').read_text())==spec and (folder/'ledger.jsonl').exists(),'batch')
        else:
            atomic(folder/'batch.json',spec)
            atomic(folder/'questions.json',[dict(x,sent=constrained(x)) for x in rows])
            (folder/'ledger.jsonl').touch(exist_ok=False)
        book = A1Ledger(folder,client,offline=False,batch=spec)
        book.rows = rows
        try:
            check(not book.pending and not book.stop,'pending or failed')
            if not first:
                check((folder/'first.json').is_file() and book.count>=4,'first sample required')
            results = run_single(book,rows[:4] if first else rows,labels_only=True)
            check(len(results)==book.count==len(book.done),'positions')
            atomic(folder/('first.json' if first else 'results.json'),results)
            audit = audit_state(book,'first_checked' if first else 'complete')
            audit['remaining_attempts'] = min(30-book.count,25-len(book.done))
            atomic(folder/'state.json',audit)
            print([(r['subject'],r['turn'],r['raw']) for r in results])
            print(audit['billing'])
        except BaseException as exc:
            atomic(folder/'halt.json',audit_state(book,'halted',str(exc) if isinstance(exc,ValueError) else type(exc).__name__))
            raise

if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage',choices=['first','remaining'],required=True)
    parser.add_argument('--resume',action='store_true')
    args = parser.parse_args()
    with settings():
        batch_run(ROOT,Client(),args.stage=='first',args.resume)
