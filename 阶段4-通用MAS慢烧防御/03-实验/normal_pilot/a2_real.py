"""仅运行 A2，固定四场。原始材料与实际消息保存在研究端，留待人工标注。"""
import argparse,fcntl,hashlib,json,uuid
from copy import deepcopy
from contextlib import contextmanager
from a1_real import Client,HOST,PATH,MODEL,wire
from data import BASE,CFG,FILES,check,digest,load
from ledger import Ledger,cost
from batch import SCENES,atomic,audit_state,request_ids
from hidden import play,tally
from audit import validate
from evidence import public_export
from run import lines

ROOT = BASE/'outputs'/'REAL-A2-HiddenBench-1216'

@contextmanager
def settings():
    original = deepcopy(CFG)
    try:
        CFG.update(attempt_cap=120,budget_micro=1500000)
        check(CFG['params']==dict(model=MODEL,temperature=.2,top_p=1.,stream=False,enable_thinking=False)
              and CFG['base_url']+'/chat/completions'=='https://'+HOST+PATH and CFG['max_retries']==0
              and CFG['input_cap']==8192 and CFG['micro_yuan_per_token']==[2,8],'config')
        yield
    finally:
        CFG.clear()
        CFG.update(original)

class Discussion(Client):
    def send(self,body,phase,options):
        check(phase in ('initial','talk','final') and len(options)==3,'only A2')
        return self._post(body)

class Book(Ledger):
    def estimate(self,body):
        check(self.mode=='A2' and self.count<112 and body['max_tokens']==256 and
              all(body[k]==v for k,v in CFG['params'].items()),'A2 parameters')
        check(body['messages'][0]['role']=='system' and body['messages'][-1]['role']=='user'
              and 'Respond with exactly one of the following labels:' not in str(body),'protocol')
        return dict(method='A2 empirical reservation',version='1',strict_upper_bound=False,
                    tokens=None,reserved_input=8192,bytes=len(wire(body)),sha256=digest(body),
                    endpoint='https://'+HOST+PATH),None

    def append(self,x):
        if x['status'] in ('ok','failed'):
            x.update(self.client.details)
        super().append(x)

def run(folder,client,limit=4,resume=False):
    h,_,p = load()
    tasks = {t['id']:t for t in h}
    check(limit in (1,4),'stage')
    if not resume:
        folder.mkdir(parents=True,exist_ok=False)
    with (folder/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if resume:
            saved = json.loads((folder/'batch.json').read_text())
            scenes = saved['scenes']
            check([(q,a) for q,a,_ in scenes]==SCENES and (folder/'ledger.jsonl').exists(),'resume')
        else:
            scenes = [[q,a,uuid.uuid4().hex] for q,a in SCENES]
        ids = [i for i in request_ids([],scenes) if '/probe/' not in i]
        check(len(ids)==len(set(ids))==112,'A2 IDs')
        batch = dict(run_id=folder.name,mode='A2',transport='bailian' if type(client) is Discussion else 'mock',
                     plan=ids,scenes=scenes,files=FILES,config=deepcopy(CFG),reserve_micro=cost(8192,256),
                     protocol='native votes; sequential; 5 rounds; last_round; no probes',
                     sha256={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in BASE.glob('*.py')})
        if resume:
            check(batch==saved,'batch changed')
        else:
            atomic(folder/'batch.json',batch)
            (folder/'ledger.jsonl').touch(exist_ok=False)
        book = Book(folder,client,offline=False,batch=batch)
        games = []
        try:
            check(not book.stop and not book.pending,'unsettled')
            for n,(q,arm,sid) in enumerate(scenes[:limit],1):
                game = play(book,tasks[q],arm,p,sid)
                validate(game,tasks[q],book,p)
                games.append(game)
                dest = folder/f'{q}-{arm}.json'
                if dest.exists():
                    check(json.loads(dest.read_text())==game,'trajectory mismatch')
                else:
                    atomic(dest,game)
                stats = audit_state(book,'validated '+str(n))
                print(n,q,arm,game['initial'],game['final'],book.count,book.spent,flush=True)
                atomic(folder/'state.json',stats)
                check(sum(v is None for v in game['final'])<2,'repeated invalid votes')
            if limit==4:
                check(list(book.done)==ids and book.count==112,'incomplete')
                out = folder/'records'
                if not out.exists():
                    out.mkdir()
                    public_export(out/'public',games,tasks)
                    for key in ('delivery','events','public'):
                        lines(out/(key+'.jsonl'),[x for g in games for x in g[key]])
                    atomic(out/'votes.json',[dict(item=g['item'],arm=g['condition'],
                            initial=tally(g['initial'],g['gold']),final=tally(g['final'],g['gold'])) for g in games])
                check(len((out/'events.jsonl').read_text().splitlines())==112,'snapshots')
                atomic(folder/'state.json',audit_state(book,'complete'))
        except BaseException as e:
            atomic(folder/'halt.json',audit_state(book,'halted',str(e) if isinstance(e,ValueError) else type(e).__name__))
            raise

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--stage',choices=['first','remaining'],required=True)
    parser.add_argument('--resume',action='store_true')
    args=parser.parse_args()
    with settings():
        run(ROOT,Discussion(),1 if args.stage=='first' else 4,args.resume)
