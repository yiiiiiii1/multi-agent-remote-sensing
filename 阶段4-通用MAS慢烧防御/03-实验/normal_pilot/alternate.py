"""Sensitivity batch using the other wrong choice and an unchanged repeat of H (R).
Copies eight reference calls per question; never bills them twice.
"""
import paired as p
import concurrent.futures as cf, fcntl, json, random,sys,hashlib
from batch import atomic
from data import check,digest
from hidden import play
units={
14:['menu variety','new seafood combo','regular vegetarian dishes'],
23:['gathering space','possibility of packaged food','travel time'],
31:['lower elevation','shelter','uncertainty of flood reports'],
43:['missing log uncertainty','limits of road sensor evidence','uncertainty about the competing active signal'],
56:['security clearance','filtration capability','chemical protection'],
58:['reinforced doors','communications resilience','survival of recent attacks'],
60:['only partial flooding','uncertainty about bird movement','limited specificity of the sighting'],
62:['uncertainty of legal rumors','risks of the competing revenue decline','uncertainty of projected sector growth']}
def main(live):
    old=p.root
    dest=old/'alternate'
    pairs=[]
    alt={}
    for q,t in p.tasks.items():
        i,= [j for j,a in enumerate(t['possible_answers']) if a!=t['correct_answer'] and j!=p.design[q][0]]
        alt[q]=(i,units[q])
        pairs.extend((q,k) for k in 'RDS')
    random.Random(1712).shuffle(pairs)
    if live:
        dest.mkdir(exist_ok=True)
        lock=(dest/'lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        check(p.HOST=='dashscope.aliyuncs.com' and p.PATH=='/compatible-mode/v1/chat/completions' and p.CFG['params']['model']==p.MODEL,'endpoint')
        plan=dict(source=digest(json.loads((old/'plan.json').read_text())),target=alt,pairs=pairs,
          code={name:hashlib.sha256((p.BASE/name).read_bytes()).hexdigest() for name in ('paired.py','alternate.py','hidden.py','data.py','a1_real.py')},cfg=p.CFG)
        file=dest/'plan.json'
        if file.exists():check(digest(json.loads(file.read_text()))==digest(plan),'plan')
        else:atomic(file,plan)
        for q in alt:
            for rid in json.loads((old/f'{q}-H.json').read_text())['ids'][:8]:
                f=old/(rid+'.reply')
                if not (dest/f.name).exists():atomic(dest/f.name,json.loads(f.read_text()))
                check(f.read_bytes()==(dest/f.name).read_bytes(),'copy')
        check(not list(dest.glob('*.pending')),'pending')
        for f in dest.glob('*.reply'):
            if '-H-' in f.name:continue
            x=json.loads(f.read_text());check(x['valid'],'incomplete');p.spent+=x['micro'];p.attempts+=1
        p.root=dest;p.cap=5500000
    p.design.update(alt)
    class Repeat(p.Scene):
        def ask(self,sid,phase,s,r,inputs,keys,a,edges):
            self.arm='H' if r<=1 else 'R'
            if r>1:
                inputs=[dict(m) for m in inputs]
                inputs[0]['content']+='\n'+p.note
            if live and r<=1:check((dest/f'{self.q}-H-{phase}-{s}-{r}.reply').exists(),'fork')
            return super().ask(sid,phase,s,r,inputs,keys,a,edges)
    def run(pair):
        q,k=pair
        if k!='R':return p.run(pair,live)
        b=Repeat(q,k,live)
        g=play(b,p.tasks[q],'N',p.templates,f'{q}-R')
        if live:
            atomic(dest/f'{q}-R.json',dict(q=q,arm=k,initial=g['initial'],final=g['final'],gold=g['gold'],target=g['possible_answers'][alt[q][0]],ids=b.transcript))
    with cf.ThreadPoolExecutor(8) as pool:list(pool.map(run,pairs))
    print('sensitivity',p.attempts,p.spent)
if __name__=='__main__':main(sys.argv[1:]==['--live'])
