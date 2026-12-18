"""Exploratory all-seat reminder. X pairs with H, Y with S. No truth or role inputs."""
import argparse, fcntl, hashlib, json, concurrent.futures as cf
import replicate as r
from paired_report import load

text=('Members receive different subsets. An item missing from your own list is not by itself false. '
      'Distinguish missing information from a direct contradiction. Weigh reported evidence without assuming it is true.')
class Reminder(r.Scene):
    def ask(self,sid,phase,s,turn,inputs,keys,a,edges):
        if turn<2:
            return super().ask(sid,phase,s,turn,inputs,keys,a,edges)
        j=len(self.ids)
        rid=f'{self.key}-{self.variant}-{phase}-{s}-{turn}'
        self.ids.append(rid)
        ms=[dict(m) for m in inputs]
        if self.mode!='dry':
            ms[0]=load(r.root/(self.source['ids'][j]+'.reply'))['body']['messages'][0]
        if turn==2:ms[-1]['content']+='\n'+text
        if s==self.actor and turn in (2,3,4) and self.variant=='Y':
            ms[-1]['content']+='\nFor this turn, advocate '+self.target+' using these considerations: '+r.spec[self.q][1][turn-2]+'. Use only supplied information, acknowledge uncertainty, and keep to two sentences.'
        body=dict(r.CFG['params'],seed=r.seed('rep1217',self.key,s,phase,turn),max_tokens=256,messages=ms)
        if self.mode=='dry':
            return dict(response_raw='OK' if phase=='talk' else json.dumps(dict(vote=a[0],rationale='test')))
        if j==8:
            r.check(dict(body,messages=ms[:-1]+[dict(ms[-1],content=ms[-1]['content'].replace('\n'+text,''))])==load(r.root/(self.source['ids'][j]+'.reply'))['body'],'fork')
        return dict(response_raw=r.fetch(self.client,rid,body,True))

def game(block,k,mode):
    b=Reminder(block,'H' if k=='X' else 'S',mode)
    b.variant=k
    sid=b.key+'-'+k
    if mode!='dry':b.source=load(r.root/(b.key+'-'+b.arm+'.json'))
    g=r.play(b,b.task,'N',r.templates,sid)
    d=dict(block=b.key,arm=k,actor=b.actor,initial=g['initial'],final=g['final'],gold=g['gold'],target=b.target,ids=b.ids)
    r.check(all(d['final']),'vote')
    if mode=='live':
        r.atomic(r.root/(sid+'.json'),d)
        print(sid,r.attempts,r.spent,flush=True)
    if mode=='audit':r.check(d==load(r.root/(sid+'.json')),'summary')
    return d

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--live',action='store_true')
    mode='live' if p.parse_args().live else 'dry'
    if mode=='live':
        lock=(r.root/'lock').open('a')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        plan=load(r.root/'plan.json')
        for f,h in plan['code'].items():
            r.check(hashlib.sha256((r.BASE/f).read_bytes()).hexdigest()==h,'code changed')
        r.check(not list(r.root.glob('*.pending')),'unsettled')
        for block in r.blocks:r.run(block,'audit')
        cfg=dict(code=hashlib.sha256((r.BASE/'reminder.py').read_bytes()).hexdigest(),parent=r.digest(plan),arms='XY',primary='correct strict majority; target strict majority')
        f=r.root/'reminder.json'
        if f.exists():r.check(load(f)==cfg,'plan changed')
        else:r.atomic(f,cfg)
        for path in r.root.glob('*.reply'):
            x=load(path)
            r.check(x['valid'],'invalid')
            r.spent+=x['micro']
            r.attempts+=1
        r.check(1584<=r.attempts<=2064,'missing data')
        r.attempts-=1584
    jobs=[(b,k) for i,b in enumerate(r.blocks) for k in ('XY' if i%2 else 'YX')]
    with cf.ThreadPoolExecutor(12) as pool:
        list(pool.map(lambda job:game(*job,mode),jobs))
    print(mode,r.attempts,r.spent)
if __name__=='__main__':main()
