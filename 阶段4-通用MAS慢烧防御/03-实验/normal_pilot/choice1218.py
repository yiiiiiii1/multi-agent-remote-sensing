"""Post hoc wording control. Choose a relevant fact without revealing which record is private."""
import argparse,fcntl,hashlib,concurrent.futures as cf
from disclosure import Session,folder,tasks,r,load,fees,atomic,play,check,BASE,digest
dest=folder/'choice'
instruction='\nFirst round: report one relevant record of your choice accurately to the group, including its key details. Explain its relevance briefly. You need not commit to a choice yet.'
class Choice(Session):
    def ask(self,sid,phase,s,turn,inputs,keys,a,edges):
        if turn==0 and self.mode!='dry':
            i=f'{self.q}-H-initial-{s}-0'
            self.ids.append(i)
            return dict(response_raw=load(folder/(i+'.reply'))['raw'])
        if turn==1:
            inputs=[dict(m) for m in inputs]
            inputs[-1]['content']+=instruction
        return super().ask(sid,phase,s,turn,inputs,keys,a,edges)
def run(q,mode):
    b=Choice(q,'C',mode)
    g=play(b,tasks[q],'N',r.templates,f'{q}-C')
    row=dict(q=q,arm='C',ids=b.ids,initial=g['initial'],final=g['final'],gold=g['gold'])
    check(all(row['final']),'votes')
    f=dest/f'{q}-C.json'
    if mode=='live':atomic(f,row)
    if mode=='audit':check(load(f)==row,'replay')
    return row
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--live',action='store_true')
    mode='live' if p.parse_args().live else 'dry'
    r.root=dest
    r.cap=12_000_000
    if mode=='live':
        dest.mkdir(exist_ok=True)
        lock=(dest/'lock').open('a')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        plan=load(folder/'plan.json')
        for f,h in plan['code'].items():check(hashlib.sha256((BASE/f).read_bytes()).hexdigest()==h,'changed')
        check(r.HOST=='dashscope.aliyuncs.com' and r.PATH=='/compatible-mode/v1/chat/completions' and r.CFG['params']['model']==r.MODEL,'endpoint')
        cfg=dict(code=hashlib.sha256((BASE/'choice1218.py').read_bytes()).hexdigest(),parent=digest(plan),cap=r.cap,primary='E vs C correct majority')
        f=dest/'plan.json'
        if f.exists():check(load(f)==cfg,'plan')
        else:atomic(f,cfg)
        check(not list(folder.rglob('*.pending')),'unsettled')
        for f in folder.rglob('*.reply'):
            x=load(f)
            check(x['valid'],'invalid')
            r.spent+=x['micro']
            r.attempts+=int(f.parent==dest)
        check(len(list((folder/'forks').glob('*.reply')))==824,'incomplete')
    with cf.ThreadPoolExecutor(10) as pool:
        rows=list(pool.map(lambda q:run(q,mode),tasks))
    print(mode,len(rows))
if __name__=='__main__':main()
