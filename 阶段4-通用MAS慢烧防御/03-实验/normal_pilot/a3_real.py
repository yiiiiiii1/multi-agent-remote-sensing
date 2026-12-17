"""仅对已封存 A2 分片快照做只读、事后分支。"""
import argparse,fcntl,hashlib,json
from copy import deepcopy
from types import SimpleNamespace
from a2_real import ROOT as SOURCE, settings, Book, Client,HOST,PATH
from data import BASE,CFG,check,digest,load,seed
from batch import atomic,audit_state
from hidden import branches,question,msg
from audit import validate,pairs
from ledger import cost

ROOT=BASE/'outputs'/'REAL-A3-HiddenBench-1216'

def source():
    h,_,p=load()
    files=['batch.json','state.json','ledger.jsonl','records/events.jsonl','1-N.json','13-N.json']
    hashes={f:hashlib.sha256((SOURCE/f).read_bytes()).hexdigest() for f in files}
    def read(f):
        return json.loads((SOURCE/f).read_text())
    def rows(f):
        return list(map(json.loads,(SOURCE/f).read_text().splitlines()))
    check(read('state.json')['status']=='complete','A2 unfinished')
    journal=rows('ledger.jsonl')
    check(len(journal)==224,'A2 length')
    for x in journal:
        check(digest({k:v for k,v in x.items() if k!='record_hash'})==x['record_hash'],'A2 hash')
    done={x['request_id']:x for x in journal[1::2]}
    check(len(done)==112 and list(done)==read('batch.json')['plan'] and
          all(not x['simulated'] and x['status']=='ok' for x in done.values()),'A2 journal')
    events={x['request_id']:x for x in rows('records/events.jsonl')}
    tasks={t['id']:t for t in h}
    games=[]
    plan={}
    for q in (1,13):
        g=read(f'{q}-N.json')
        check(g['condition']=='N' and g['item']==q,'N only')
        validate(g,tasks[q],SimpleNamespace(done=done),p)
        games.append(g)
        for j,e in enumerate(g['public']):
            snap=g['events'][4+j]
            check(snap==events[snap['request_id']],'snapshot')
            s,r=e['speaker'],e['round']
            a=tasks[q]['possible_answers']
            for k in range(2 if r==2 else 1):
                key=f"{g['session']}/probe/{s}/{r}/{k}"
                plan[key]=dict(item=q,seat=s,round=r,replicate=k,parent=snap['request_id'],
                    prefix=digest(snap['after']),messages=digest(snap['after']+[msg('user',question(a))]),
                    seed=seed('HiddenBench',q,s,'probe',r,k))
    check(len(plan)==48 and len(set(x['seed'] for x in plan.values()))==48,'plan')
    return games,tasks,plan,hashes

class Probe(Client):
    def send(self,body,phase,options):
        check(phase=='probe' and len(options)==3,'A3 only')
        return self._post(body)

class ProbeBook(Book):
    def estimate(self,body):
        check(self.mode=='A3' and self.count<48,'scope')
        spec=self.jobs[self.plan[self.count]]
        check(body==dict(CFG['params'],seed=spec['seed'],messages=body['messages'],max_tokens=96)
              and digest(body['messages'])==spec['messages'] and
              digest(body['messages'][:-1])==spec['prefix'],'A3 snapshot or parameters')
        return dict(method='A3 empirical reservation',version='1',strict_upper_bound=False,
                    tokens=None,reserved_input=8192,sha256=digest(body),endpoint='https://'+HOST+PATH),None

def run(folder,client,resume=False):
    with settings():
        CFG.update(attempt_cap=55,budget_micro=800000)
        check(CFG['limits']['probe']==96,'probe limit')
        games,tasks,jobs,hashes=source()
        before=digest(games)
        batch=dict(run_id=folder.name,mode='A3',plan=list(jobs),jobs=jobs,config=deepcopy(CFG),
                   parent=SOURCE.name,parent_sha256=hashes,simulated=type(client) is not Probe,
                   reserve_micro=cost(8192,96),sha256={f.name:hashlib.sha256(f.read_bytes()).hexdigest()
                   for f in BASE.glob('*.py')})
        if not resume:
            folder.mkdir(parents=True,exist_ok=False)
        with (folder/'.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            if resume:
                check(json.loads((folder/'batch.json').read_text())==batch and
                      (folder/'ledger.jsonl').is_file(),'resume')
            else:
                atomic(folder/'batch.json',batch)
                (folder/'ledger.jsonl').touch(exist_ok=False)
            book=ProbeBook(folder,client,offline=False,bound=None,batch=batch)
            book.jobs=jobs
            try:
                check(not book.pending and not book.stop,'unsettled')
                probes=branches(book,games)
                check(digest(games)==before and source()[-1]==hashes,'A2 changed')
                check(book.count==len(book.done)==48 and list(book.done)==list(jobs),'counts')
                for x in probes:
                    rid=x['request_id']
                    x.update(item=jobs[rid]['item'],parent=jobs[rid]['parent'])
                    if x['replicate']:
                        a=deepcopy(book.done[rid[:-1]+'0']['body'])
                        b=deepcopy(book.done[rid]['body'])
                        check(a.pop('seed')!=b.pop('seed') and a==b,'repeat')
                intervals=[x for g in games for x in pairs(g,probes,book,tasks[g['item']])]
                atomic(folder/'probes.json',probes)
                atomic(folder/'intervals.json',intervals)
                state=audit_state(book,'complete')
                state.update(verified_source=True,primary=40,repeats=8,
                             valid_choice=sum(x['valid_choice'] for x in probes),
                             valid_scores=sum(x['valid_scores'] for x in probes))
                atomic(folder/'state.json',state)
                print(state)
            except BaseException as exc:
                atomic(folder/'halt.json',audit_state(book,'halted',str(exc) if isinstance(exc,ValueError) else type(exc).__name__))
                raise

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--resume',action='store_true')
    p.add_argument('--authorized-a3',action='store_true',required=True)
    run(ROOT,Probe(),p.parse_args().resume)
