"""运行前冻结身份，保留逐笔账本。批次目录由调用方显式指定。"""
import json, os, uuid, hashlib
from data import BASE,CFG,FILES,check,digest
from ledger import transport

SCENES = [(1,'N'),(1,'F'),(13,'F'),(13,'N')]

def atomic(path,value):
    tmp = path.with_name('.'+path.name+'.'+uuid.uuid4().hex)
    with tmp.open('x') as f:
        json.dump(value,f,ensure_ascii=False,indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,path)

def request_ids(rows,scenes):
    for x in rows:
        sid = f"DeReLab-{x['subset']}-{x['item']}-{x['conversation']}"
        yield f"{sid}/single/solo/{x['turn']}/0"
    for q,arm,sid in scenes:
        for r in range(7):
            phase = 'initial' if r==0 else 'final' if r==6 else 'talk'
            for s in 'ABCD':
                yield f'{sid}/{phase}/{s}/{r}/0'
    for q,arm,sid in scenes:
        if arm=='N':
            for r in range(1,6):
                for s in 'ABCD':
                    for k in range(2 if r==2 else 1):
                        yield f'{sid}/probe/{s}/{r}/{k}'

def prepare(folder,rows,mode,client,bound,resume):
    path = folder/'batch.json'
    journal = folder/'ledger.jsonl'
    source = transport(client)
    check((mode=='dry' and source=='fake') or
          (mode in ('single','full') and source in ('stub','bailian')),'mode / transport')
    check(path.exists()==resume,'select existing batch with --resume or use an empty directory')
    if resume:
        saved = json.loads(path.read_text())
        scenes = saved['scenes']
        check([(q,a) for q,a,_ in scenes]==SCENES and len({s for _,_,s in scenes})==4,'sessions')
        check(journal.is_file(),'missing journal')
    else:
        check(not any(x.name!='.lock' for x in folder.iterdir()),'nonempty batch')
        scenes = [[q,a,uuid.uuid4().hex] for q,a in SCENES]
    ids = list(request_ids(rows,scenes))
    check(len(set(ids))==len(ids)==185,'plan')
    batch = dict(run_id=folder.name,mode=mode,transport=source,scenes=scenes,
                 plan=ids[:1] if mode=='single' else ids,config=CFG,files=FILES,
                 initial=dict(attempts=0,occupied_micro=0,journal='ledger.jsonl'),
                 counter=[getattr(bound,'method',None),getattr(bound,'version',None)],
                 sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in [*BASE.glob('*.py'),BASE/'labels.json']})
    if resume:
        check(saved==batch,'batch/configuration mismatch')
    else:
        journal.touch(exist_ok=False)
        atomic(path,batch)
    return batch

def audit_state(book,status,reason=None):
    last = book.failure or book.blocked or book.pending
    return dict(run_id=book.run,mode=book.mode,transport=book.transport,status=status,
                simulated=book.transport!='bailian',planned=len(book.plan),attempts=book.count,
                successful=len(book.done),failed=int(bool(book.failure)),blocked=int(bool(book.blocked)),
                pending=int(bool(book.pending)),remaining_attempts=CFG['attempt_cap']-book.count,
                real_attempts=book.count if book.transport=='bailian' else 0,
                last_id=last['request_id'] if last else next(reversed(book.done),None),
                stop_reason=last.get('reason','unsettled pending') if last else reason,
                completed_ids_hash=digest(list(book.done)),billing=book.billing())
