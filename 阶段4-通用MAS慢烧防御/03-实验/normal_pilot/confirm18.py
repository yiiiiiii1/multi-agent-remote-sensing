"""Frozen first-round factorial validation on 12 additional items. Run as separate process."""
import random,hashlib,fcntl,argparse,concurrent.futures as cf,json
import disclosure as d
import factorial18 as a
from data import check,digest,BASE
from paired_report import load,fees
from hidden import SEATS,play
from batch import atomic
root=a.root/'confirm'
sample=random.Random(181218).sample([t for t in d.eligible if t['id'] not in d.tasks],12)
cases={t['id']:t for t in sample}
cues=dict(H='',C=a.c.instruction,**a.prompts)
class Trial(d.Session):
    def ask(self,sid,phase,s,turn,inputs,keys,options,edges):
        if turn==0:
            old=self.arm
            self.arm='H'
            try:return super().ask(sid,phase,s,turn,inputs,keys,options,edges)
            finally:self.arm=old
        if turn==1:
            inputs=[dict(m) for m in inputs]
            inputs[-1]['content']+=cues[self.arm]
        return super().ask(sid,phase,s,turn,inputs,keys,options,edges)
def item(q,mode):
    arms=list(cues)
    random.Random(q*1218).shuffle(arms)
    rows=[]
    for k in arms:
        b=Trial(q,k,mode)
        sid=f'{q}-{k}'
        g=play(b,cases[q],'N',d.r.templates,sid)
        row=dict(q=q,arm=k,ids=b.ids,initial=g['initial'],final=g['final'],gold=g['gold'])
        check(all(row['final']),'invalid votes')
        file=root/(sid+'.json')
        if mode=='live':atomic(file,row)
        if mode=='audit':check(load(file)==row,'audit')
        rows.append(row)
    return rows
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--live',action='store_true')
    p.add_argument('--audit',action='store_true')
    opt=p.parse_args()
    mode='audit' if opt.audit else 'live' if opt.live else 'dry'
    r=d.r
    r.root=root
    r.cap=13_000_000
    if mode=='live':
        root.mkdir(exist_ok=True)
        lock=(a.root/'lock').open('a')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        check(r.HOST=='dashscope.aliyuncs.com' and r.PATH=='/compatible-mode/v1/chat/completions' and r.CFG['params']['model']==r.MODEL,'endpoint')
        check(not list(a.root.rglob('*.pending')),'pending')
        cfg=dict(tasks=digest(cases),ids=list(cases),cues=cues,params=r.CFG,cap=r.cap,templates=digest(r.templates),
                 code={n:hashlib.sha256((BASE/n).read_bytes()).hexdigest() for n in ['confirm18.py','factorial18.py','disclosure.py','hidden.py','replicate.py']},
                 primary='strict correct majority: C-H; factorial contrasts F-H,C-L,L-H,C-F')
        file=root/'plan.json'
        if file.exists():check(digest(load(file))==digest(cfg),'plan')
        else:atomic(file,cfg)
        for path in a.root.rglob('*.reply'):
            x=load(path)
            check(x['valid'],'invalid')
            r.spent+=x['micro']
            r.attempts+=int(path.parent==root)
    with cf.ThreadPoolExecutor(12) as pool:
        rows=[g for group in pool.map(lambda q:item(q,mode),cases) for g in group]
    ids={i for g in rows for i in g['ids']}
    check(len(ids)==1200,'count')
    if mode!='dry':
        check(ids=={p.stem for p in root.glob('*.reply')},'ledger')
        print(fees(root.glob('*.reply')))
    print(mode,list(cases))
if __name__=='__main__':
    d.tasks.update(cases)
    main()
