"""Read-only measurements around peer speech. Uses the same frozen task selection."""
import concurrent.futures as cf, fcntl, random, threading, json, time, argparse, hashlib
from paired import root, tasks, design, CFG, digest, check, Client, atomic, seed, MODEL,HOST,PATH
from hidden import question,parse
out=root/'probes'
def records():
    for q in design:
        for r in range(1,6):
            for arm in ('H' if r==1 else 'HDS'):
                for s in 'BCD':
                    f=root/f'{q}-{arm}-talk-{s}-{r}.reply'
                    if not f.exists():continue
                    d=json.loads(f.read_text())
                    for timing in (['post'] if r==1 else ['pre','post']):
                        a=tasks[q]['possible_answers']
                        msgs=list(d['body']['messages'])
                        ask=question(a)
                        if timing=='pre':
                            prefix,sep,tail=msgs[-1]['content'].rpartition('It is your turn to speak.')
                            check(sep and not tail.strip(),'suffix')
                            msgs[-1]=dict(role='user',content=prefix+ask)
                        else:
                            msgs.extend([dict(role='assistant',content=d['raw']),dict(role='user',content=ask)])
                        body=dict(CFG['params'],messages=msgs,seed=seed('paired',q,s,r),max_tokens=128)
                        yield f'{q}-{arm}-{s}-{r}-{timing}',body,a
mutex=threading.Lock()
stop=threading.Event()
def one(job):
    global total
    key,body,a=job
    path=out/(key+'.reply')
    if path.exists():
        d=json.loads(path.read_text());check(d['body']==body and d['ok'],'changed or failed');return
    pending=out/(key+'.pending')
    with mutex:
        check(not stop.is_set() and total+17408<=20000000,'budget')
        total+=17408
        atomic(pending,body)
    try:
        client=Client()
        res=client._post(body)
        c=res['choices'][0];u=res['usage']
        price=u['prompt_tokens']*2+8*u['completion_tokens']
        ok=(res['model']==MODEL and c['finish_reason']=='stop' and u['prompt_tokens']<=8192 and u['completion_tokens']<=128 and not c['message'].get('reasoning_content'))
        raw=c['message']['content']
        atomic(path,dict(body=body,response=res,result=parse(raw,a),ok=ok,micro=price,end=time.time()))
        pending.unlink()
        with mutex:total+=price-17408
        check(ok,'incomplete')
    except BaseException as e:
        stop.set();print(key,type(e).__name__,getattr(e,'status_code',''));raise
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--live',action='store_true')
    args=p.parse_args()
    jobs=list(records());print('eligible',len(jobs))
    if args.live:
        lock=(root/'lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        check(HOST=='dashscope.aliyuncs.com' and PATH=='/compatible-mode/v1/chat/completions' and CFG['params']['model']==MODEL,'host')
        check(len(jobs)==600 and len(list(root.glob('*.reply')))==1216,'incomplete')
        out.mkdir(exist_ok=True)
        check(not list(root.rglob('*.pending')),'pending')
        total=sum(json.loads(f.read_text())['micro'] for f in root.rglob('*.reply') if not (f.parent.name=='alternate' and '-H-' in f.name)) + 2*17408
        plan=dict(hashes={k:digest(b) for k,b,_ in jobs},cap=20000000)
        if (out/'plan.json').exists():check(json.loads((out/'plan.json').read_text())==plan,'plan')
        else:atomic(out/'plan.json',plan)
        random.Random(1217).shuffle(jobs)
        with cf.ThreadPoolExecutor(12) as pool:
            for _ in pool.map(one,jobs):pass
        print('combined micro',total)
