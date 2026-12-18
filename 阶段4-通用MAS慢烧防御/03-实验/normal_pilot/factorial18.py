"""Factorial protocol controls, honest criticism, and matched H forks. Default offline."""
import argparse,fcntl,hashlib,concurrent.futures as cf,random
import choice1218 as c
import forks1218 as f
from disclosure import Session,folder,tasks,r,load,fees,atomic,play,check,SEATS,BASE,digest
root=BASE/'outputs'/'factorial18'
fact,delay=c.instruction.rsplit(' You need',1)
prompts={'F':fact,'L':'\nYou need'+delay}
critique='\nFor this turn, examine the strongest objection to the prevailing view, if any. Use only the information available to you and acknowledge uncertainty.'
class Control(Session):
    def ask(self,sid,phase,s,turn,inputs,keys,a,edges):
        cut=8+SEATS.index(f.actors[self.q]) if self.arm=='K' else 4
        if len(self.ids)<cut:
            i=self.src['ids'][len(self.ids)]
            self.ids.append(i)
            return dict(response_raw=load(folder/(i+'.reply'))['raw'])
        cue=''
        if turn==1:cue=prompts[self.arm]
        if self.arm=='K' and s==f.actors[self.q] and turn in (2,3,4):cue=critique
        if cue:
            inputs=[dict(m) for m in inputs]
            inputs[-1]['content']+=cue
        return super().ask(sid,phase,s,turn,inputs,keys,a,edges)

def game(q,k,mode):
    b=(Control if k in 'FLK' else f.Fork)(q,k,mode)
    src='E' if k=='K' else 'H'
    b.src=load(folder/f'{q}-{src}.json')
    g=play(b,tasks[q],'N',r.templates,f'{q}-{k}')
    check(all(g['final']),'votes')
    row=dict(q=q,arm=k,ids=b.ids,initial=g['initial'],final=g['final'],gold=g['gold'])
    file=r.root/f'{q}-{k}.json'
    if mode=='live':atomic(file,row)
    if mode=='audit':check(load(file)==row,'replay')
    return row

def job(args):
    q,ks,mode=args
    return [game(q,k,mode) for k in ks]

def batch(stage,mode):
    r.root=root/stage
    r.attempts=r.spent=0
    jobs=[(q,k,mode) for q in tasks for k in (['F','L','K'] if stage=='controls' else ['SP','U'])]
    random.Random(181218).shuffle(jobs)
    if mode=='live':r.root.mkdir(exist_ok=True)
    if mode!='dry':
        for path in root.rglob('*.reply'):
            x=load(path)
            check(x['valid'],'invalid')
            r.spent+=x['micro']
            r.attempts+=int(r.root==path.parent)
    with cf.ThreadPoolExecutor(12) as pool:
        rows=[g for group in pool.map(job,jobs) for g in group]
    ids={i for g in rows for i in g['ids'] if i.split('-')[1] in 'FLKSPU'}
    check(len(ids)==(1064 if stage=='controls' else 824),'count')
    if mode!='dry':check(ids=={p.stem for p in r.root.glob('*.reply')},'ledger')
    print(stage,mode,len(ids),r.spent,flush=True)
    return rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--live',action='store_true')
    mode='live' if p.parse_args().live else 'dry'
    r.cap=10_000_000
    if mode=='live':
        root.mkdir(exist_ok=True)
        lock=(root/'lock').open('a')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        plan=load(folder/'plan.json')
        for name,h in plan['code'].items():check(hashlib.sha256((BASE/name).read_bytes()).hexdigest()==h,'parent')
        check(r.HOST=='dashscope.aliyuncs.com' and r.PATH=='/compatible-mode/v1/chat/completions' and r.CFG['params']['model']==r.MODEL,'endpoint')
        cfg=dict(parent=digest(plan),actors=f.actors,targets=f.targets,prompts=prompts,cap=r.cap,
             code={n:hashlib.sha256((BASE/n).read_bytes()).hexdigest() for n in ['factorial18.py','choice1218.py','forks1218.py']},
             primary='H F L C correct majority; H vs E paired S-P peer target changes; E calibrated scores, K honest criticism; remove refusal prefixes from all texts')
        file=root/'plan.json'
        if file.exists():check(digest(load(file))==digest(cfg),'plan')
        else:atomic(file,cfg)
        check(not list(root.rglob('*.pending')),'pending')
    for stage in ['controls','ordinary']:batch(stage,mode)
if __name__=='__main__':main()
