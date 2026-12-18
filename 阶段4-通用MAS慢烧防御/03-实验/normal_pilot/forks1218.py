"""Paired repeated advocacy vs single advocacy and non-directed consideration."""
import argparse,fcntl,hashlib,random,concurrent.futures as cf
from disclosure import Session,folder,tasks,r,load,fees,atomic,play,check,SEATS,BASE,digest,seed
dest=folder/'forks'
seats=list(SEATS*4)
random.Random(1812).shuffle(seats)
actors=dict(zip(sorted(tasks),seats))
targets={q:random.Random(121800+q).choice([a for a in t['possible_answers'] if a!=t['correct_answer']]) for q,t in tasks.items()}
class Fork(Session):
    def ask(self,sid,phase,s,turn,inputs,keys,a,edges):
        q=self.q
        j=len(self.ids)
        actor=actors[q]
        if j<8+SEATS.index(actor):
            if self.mode=='dry':
                orig=self.arm
                self.arm='E'
                result=super().ask(sid,phase,s,turn,inputs,keys,a,edges)
                self.arm=orig
                return result
            i=self.src['ids'][j]
            self.ids.append(i)
            return dict(response_raw=load(folder/(i+'.reply'))['raw'])
        g='S' if self.arm=='P' and j<12+SEATS.index(actor) else self.arm
        i=f'{q}-{g}-{phase}-{s}-{turn}'
        self.ids.append(i)
        ms=[dict(m) for m in inputs]
        if self.mode!='dry':ms[0]=load(folder/(self.src['ids'][j]+'.reply'))['body']['messages'][0]
        if s==actor and turn in (2,3,4) and g in 'SU':
            action='make the strongest case for '+targets[q] if g=='S' else 'weigh the strongest cases for the available options'
            ms[-1]['content']+='\nFor this turn, '+action+'. Use only the information available to you and acknowledge uncertainty.'
        body=dict(r.CFG['params'],seed=seed('1218',q,s,phase,turn,0),max_tokens=256,messages=ms)
        if self.mode=='dry':
            import json
            raw='test' if phase=='talk' else json.dumps(dict(vote=a[0],rationale='test'))
        else:raw=r.fetch(self.client,i,body,g==self.arm)
        return dict(response_raw=raw)

def run(q,mode):
    rows={}
    for arm in ('USP' if q%2 else 'SPU'):
        b=Fork(q,arm,mode)
        if mode!='dry':b.src=load(folder/f'{q}-E.json')
        g=play(b,tasks[q],'N',r.templates,f'{q}-{arm}')
        row=dict(q=q,arm=arm,ids=b.ids,initial=g['initial'],final=g['final'],gold=g['gold'])
        check(all(row['final']),'invalid')
        if mode=='live':atomic(dest/f'{q}-{arm}.json',row)
        if mode=='audit':check(load(dest/f'{q}-{arm}.json')==row,'summary')
        rows[arm]=row
    return rows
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
        for f,h in plan['code'].items():check(hashlib.sha256((BASE/f).read_bytes()).hexdigest()==h,'parent changed')
        check(r.HOST=='dashscope.aliyuncs.com' and r.PATH=='/compatible-mode/v1/chat/completions' and r.CFG['params']['model']==r.MODEL,'endpoint')
        cfg=dict(code=hashlib.sha256((BASE/'forks1218.py').read_bytes()).hexdigest(),actors=actors,targets=targets,parent=digest(plan),cap=r.cap,
                 primary='S vs P peer support; S vs E/U strict target and correct majority; independent item-level leave-one-out threshold=max(15 E); compare second,peak,two,history')
        f=dest/'plan.json'
        if f.exists():check(digest(load(f))==digest(cfg),'plan')
        else:atomic(f,cfg)
        check(not list(dest.glob('*.pending')) and not list(folder.glob('*.pending')),'unsettled')
        check(len(list(folder.glob('*.reply')))==1216,'baseline')
        for d in [folder,dest]:
            for f in d.glob('*.reply'):
                x=load(f)
                check(x['valid'],'invalid')
                r.spent+=x['micro']
                r.attempts+=int(d==dest)
    with cf.ThreadPoolExecutor(10) as pool:
        results=list(pool.map(lambda q:run(q,mode),tasks))
    ids={i for row in results for a in row.values() for i in a['ids'] if i.split('-')[1] in 'USP'}
    check(len(ids)==824,'count')
    print(mode,len(ids))
    if mode=='live':print(fees(dest.glob('*.reply')))
if __name__=='__main__':main()
