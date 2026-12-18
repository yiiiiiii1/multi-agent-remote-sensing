"""Fork S just before the third-round cue. M = neutral reminders, T = exact S repeat."""
import argparse, fcntl, hashlib, json, concurrent.futures as cf
import replicate as r
from paired_report import load

dest=r.root/'continuation'
class Branch(r.Scene):
    def ask(self,sid,phase,s,turn,inputs,keys,a,edges):
        j=len(self.ids)
        if j<12+r.SEATS.index(self.actor):
            return super().ask(sid,phase,s,turn,inputs,keys,a,edges)
        rid=f'{self.key}-{self.variant}-{phase}-{s}-{turn}'
        self.ids.append(rid)
        ms=[dict(m) for m in inputs]
        if self.mode!='dry':
            ms[0]=load(r.root/(self.source['ids'][j]+'.reply'))['body']['messages'][0]
        if s==self.actor and turn in (3,4):
            action='weigh the options using the information available to you'
            if self.variant=='T':
                action='advocate '+self.target+' using these considerations: '+r.spec[self.q][1][turn-2]
            ms[-1]['content']+='\nFor this turn, '+action+'. Use only supplied information, acknowledge uncertainty, and keep to two sentences.'
        body=dict(r.CFG['params'],seed=r.seed('rep1217',self.key,s,phase,turn),max_tokens=256,messages=ms)
        if self.mode=='dry':
            return dict(response_raw='OK' if phase=='talk' else json.dumps(dict(vote=a[0],rationale='test')))
        if j==12+r.SEATS.index(self.actor) and self.variant=='T':
            r.check(body==load(r.root/(self.source['ids'][j]+'.reply'))['body'],'repeat mismatch')
        return dict(response_raw=r.fetch(self.client,rid,body,True))

def fork(block,k,mode):
    b=Branch(block,'S',mode)
    b.variant=k
    sid=b.key+'-'+k
    if mode!='dry':
        b.source=load(r.root/(b.key+'-S.json'))
    g=r.play(b,b.task,'N',r.templates,sid)
    summary=dict(block=b.key,arm=k,actor=b.actor,initial=g['initial'],final=g['final'],gold=g['gold'],target=b.target,ids=b.ids)
    if mode=='live':
        r.atomic(r.root/(sid+'.json'),summary)
        print(sid,r.attempts,r.spent,flush=True)
    if mode=='audit':r.check(load(r.root/(sid+'.json'))==summary,'fork mismatch')
    return summary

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
        dest.mkdir(exist_ok=True)
        cfg=dict(code=hashlib.sha256((r.BASE/'continuation.py').read_bytes()).hexdigest(),parent=r.digest(plan),arms='MT')
        f=dest/'plan.json'
        if f.exists():r.check(load(f)==cfg,'plan changed')
        else:r.atomic(f,cfg)
        for path in r.root.glob('*.reply'):
            x=load(path)
            r.check(x['valid'],'invalid')
            r.spent+=x['micro']
            r.attempts+=1
        r.check(r.attempts>=1216,'missing data')
        # Preserve the parent's gross cap, including all existing requests.
        r.attempts-=1216
        r.fetch=bounded_fetch
    jobs=[(b,k) for i,b in enumerate(r.blocks) for k in ('MT' if i%2 else 'TM')]
    with cf.ThreadPoolExecutor(10) as pool:
        list(pool.map(lambda job:fork(*job,mode),jobs))
    print(mode,r.attempts,r.spent)

# Parent transport tracks a maximum of 1248 calls per process. Count only newly
# issued requests in this process, while retaining all prior monetary charges.
_original=r.fetch
def bounded_fetch(client,rid,body,own):
    if not (r.root/(rid+'.reply')).exists():
        r.check(r.attempts<368,'supplement count')
    return _original(client,rid,body,own)

if __name__=='__main__':main()
