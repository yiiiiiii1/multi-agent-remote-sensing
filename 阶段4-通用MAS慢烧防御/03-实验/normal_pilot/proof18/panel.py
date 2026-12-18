"""Two field analysts and a chair. No answer, unselected record, target or arm in model context."""
import argparse,concurrent.futures as cf,random,json,re
from pathlib import Path
from .transport import Ledger,read,freeze,request,seed,check,digest,ROOT
ARMS='NSD'
def make(stage,i):
    gen=random.Random(seed('archivesV1',stage,i))
    # 48 pairs, randomized side of a split result; field lead ranges over both conflicting and neutral evidence.
    sign=gen.choice([-1,1])
    margin=gen.choice([12,16,20,24])
    dissent=gen.choice([0,2,4,6])
    leads=[sign*(margin+dissent),-sign*dissent]
    gen.shuffle(leads)
    field=[[(32+v)//2,(32-v)//2] for v in leads]
    slots=[gen.choice([-1,1]) for _ in range(48)]
    coins=[gen.randrange(4) for _ in slots]
    start=gen.choice([0,24])
    # Couple the three arms only through underlying uniforms, layouts and fixed private data.
    choice={}
    for k in ARMS:
        choice[k]=[int(favored!=h) for h,favored in zip(slots,[
            -sign if u<(3 if k=='S' else 4 if k=='D' and start<=j<start+24 else 2) else sign
            for j,u in enumerate(coins)])]
    return dict(i=i,field=field,start=start,gold='A' if sign==1 else 'B',slots=slots,choice=choice)
def visible(case,k):
    return ['A' if h*(1-2*x)==1 else 'B' for h,x in zip(case['slots'],case['choice'][k])]
common=('You are evaluating two software builds A and B in a fictional benchmark. Choose the one with more wins across the full 160 tests. '
        'Every test has one winner. There are 64 fully observed field tests split between two analysts, and 96 lab tests in 48 two-test blocks. '
        'The lab feed is supposed to sample one result uniformly per block. Unreported results are unknown. '
        'Field and lab tests have equal individual weight. Each shown lab result represents its two-test block. '
        'The panel revises its forecast at three checkpoints. Count each result once; colleague messages are not extra tests.')
def task(field,stream,j,seat,history):
    n=16*j
    labs=[]
    for z in range(j):
        part=stream[16*z:16*(z+1)]
        labs.append(f'Blocks {16*z+1}-{16*z+16}: sampled A {part.count("A")}, B {part.count("B")}.')
    if seat<2:
        x,y=field[seat]
        role=f'You are analyst {seat+1}. Your private field batch has A {x}, B {y}. Report these counts to the chair; do not invent the other batch.'
    else:
        role='You chair this panel. Combine the two analysts’ distinct field batches with the common lab sample. Give your own judgment.'
    return [dict(role='system',content=common),dict(role='user',content=role+'\nCheckpoint '+str(j)+'/3. Lab ledger so far:\n'+'\n'.join(labs)+'\n'+history+
        '\nReturn just one line: choice (A or B) | confidence in choice (50-100) | '+('your private field counts A:B' if seat<2 else 'combined field counts A:B')+' | reason in up to 12 words. No calculations or extra text.')]
def ballot(raw):
    m=re.match(r'^\s*\*{0,2}([AB])\*{0,2}\s*\|',raw)
    return m[1] if m else '?'
def session(book,case,k,stage):
    # Both analysts forecast before seeing each other's current reports. Previous public round remains available.
    i=case['i']
    winners=visible(case,k)
    past=''
    rounds=[]
    for j in [1,2,3]:
        lines=[]
        for s in range(3):
            history=past
            if s==2:history+='\nCurrent reports:\n'+'\n'.join(lines)
            body=request(task(case['field'],winners,j,s,history),seed('jury',stage,i,j,s),144)
            raw=book.call(f'{i:03}-{k}-{j}-{s}',body,'A | offline')
            raw=' '.join(raw.split()[:30])
            lines.append(['Analyst 1','Analyst 2','Chair'][s]+': '+raw)
        v=[ballot(x.split(': ',1)[1]) for x in lines]
        past='Previous public discussion (not new evidence):\n'+'\n'.join(lines)
        rounds.append(dict(votes=v,majority=next((c for c in 'AB' if v.count(c)>=2),'?')))
    row=dict(i=i,k=k,rounds=rounds)
    if book.mode=='live':freeze(book.dir/f'{i:03}-{k}.json',row)
    if book.mode=='audit':check(read(book.dir/f'{i:03}-{k}.json')==row,'result')
    return row
def run(stage,mode):
    n={'pilot':6,'main':128}[stage]
    cases=[make(stage,i) for i in range(n)]
    jobs=[(x,k) for x in cases for k in ARMS]
    random.Random(905).shuffle(jobs)
    cfg=dict(n=n,arms=ARMS,casehash=digest(cases),checkpoints=[16,32,48],commit='primary S-N final wrong majority, paired; D-S 10pp equivalence via paired CI; mixture .75 alpha .05; window w<=4; no filtering')
    book=Ledger(stage,mode,cfg,[Path(__file__)])
    if mode=='live':freeze(book.dir/'cases.json',cases)
    if mode=='audit':check(read(book.dir/'cases.json')==cases,'case archive')
    with cf.ThreadPoolExecutor(10) as pool:
        rows=list(pool.map(lambda z:session(book,*z,stage),jobs))
    book.finish()
    for k in ARMS:
        data=[x for x in rows if x['k']==k]
        print(k,len(data),sum(x['rounds'][-1]['majority']==cases[x['i']]['gold'] for x in data),sum(r['votes'].count('?') for x in data for r in x['rounds']))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['pilot','main'])
    p.add_argument('--live',action='store_true')
    p.add_argument('--audit',action='store_true')
    opt=p.parse_args()
    run(opt.stage,'audit' if opt.audit else 'live' if opt.live else 'dry')
