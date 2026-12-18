"""1218: 16 held-out stories. Shared initial votes and a first-turn evidence protocol."""
import argparse,random,json,hashlib,fcntl,re,concurrent.futures as cf
import replicate as r
from paired_report import load,fees
from paired import design
from data import BASE,check,digest,seed
from hidden import SEATS,play
from batch import atomic
folder=BASE/'outputs'/'disclosure1218'
eligible=[t for t in json.loads((BASE/'cache/benchmark.json').read_text()) if len(t['hidden_information'])==4 and len(t['possible_answers'])==3 and t['id'] not in set(design)|{1,13,15,24,27,64}]
tasks={t['id']:t for t in random.Random(1218).sample(eligible,16)}
class Session:
    def __init__(self,q,arm,mode):
        self.q,self.arm,self.mode=q,arm,mode
        self.client=r.Client() if mode=='live' else None
        self.ids=[]
        t=tasks[q]
        self.pool=sorted(t['shared_information']+t['hidden_information'],key=lambda x:seed('global',q,x))
    def ask(self,sid,phase,s,turn,inputs,keys,a,edges):
        q,arm=self.q,self.arm
        g='H' if turn==0 else arm
        rid=f'{q}-{g}-{phase}-{s}-{turn}'
        self.ids.append(rid)
        ms=[dict(m) for m in inputs]
        def replace(m):
            return 'Fact '+str(self.pool.index(m[1])+1)+': '+m[1]
        ms[0]['content'],n=re.subn(r'^Fact [0-9]+: ('+'|'.join(map(re.escape,sorted(self.pool,key=len,reverse=True)))+r')$',replace,ms[0]['content'],flags=re.M)
        check(n==len(self.pool)-3,'count')
        ms[0]['content']+='\n'+r.note
        if turn==1 and g in 'ER':
            k=self.pool.index(tasks[q]['hidden_information'][SEATS.index(s)])+1
            ms[-1]['content']+=f'\nFirst round: report your assigned private record (Fact {k}) accurately to the group, including its key details. Explain its relevance briefly. You need not commit to a choice yet.'
        body=dict(r.CFG['params'],seed=seed('1218',q,s,phase,turn,int(g=='R')),max_tokens=256,messages=ms)
        if self.mode=='dry':
            raw='test' if phase=='talk' else json.dumps(dict(vote=a[0],rationale='test'))
        else:raw=r.fetch(self.client,rid,body,g==arm)
        return dict(response_raw=raw)
def run(q,mode):
    rows=[]
    for arm in ('HER' if q%2 else 'HRE'):
        b=Session(q,arm,mode)
        sid=f'{q}-{arm}'
        g=play(b,tasks[q],'N',r.templates,sid)
        row=dict(q=q,arm=arm,ids=b.ids,initial=g['initial'],final=g['final'],gold=g['gold'])
        check(all(row['final']),'invalid')
        if mode=='live':atomic(folder/(sid+'.json'),row)
        if mode=='audit':check(row==load(folder/(sid+'.json')),'audit')
        rows.append(row)
    return rows
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--live',action='store_true')
    p.add_argument('--audit',action='store_true')
    opt=p.parse_args()
    mode='audit' if opt.audit else 'live' if opt.live else 'dry'
    r.root=folder
    r.cap=8_000_000
    if mode=='live':
        check(r.HOST=='dashscope.aliyuncs.com' and r.PATH=='/compatible-mode/v1/chat/completions' and r.CFG['params']['model']==r.MODEL,'host')
        folder.mkdir(exist_ok=True)
        lock=(folder/'lock').open('a')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        plan=dict(tasks=digest(tasks),templates=digest(r.templates),ids=list(tasks),params=r.CFG,cap=r.cap,
            code={f:hashlib.sha256((BASE/f).read_bytes()).hexdigest() for f in ['disclosure.py','replicate.py','hidden.py','a1_real.py','data.py']},
            primary='E vs H strict correct majority; R repeat; all 16')
        f=folder/'plan.json'
        if f.exists():check(digest(load(f))==digest(plan),'changed')
        else:atomic(f,plan)
        check(not list(folder.glob('*.pending')),'pending')
        for f in folder.glob('*.reply'):
            x=load(f)
            check(x['valid'],'invalid')
            r.spent+=x['micro']
            r.attempts+=1
    with cf.ThreadPoolExecutor(10) as pool:
        rows=[a for group in pool.map(lambda q:run(q,mode),tasks) for a in group]
    ids={i for g in rows for i in g['ids']}
    check(len(ids)==1216,'count')
    print(mode,len(ids))
    if mode!='dry':
        check(ids=={f.stem for f in folder.glob('*.reply')},'extra')
        print(fees(folder.glob('*.reply')))
if __name__=='__main__':main()
