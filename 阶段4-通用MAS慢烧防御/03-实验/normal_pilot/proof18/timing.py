"""Post hoc test of chronology given identical field data and lab totals. No item selected by outcome."""
from .panel import *
from .results import compare,save
from .transport import sha
def paired(c):
    i=c['i']
    target='B' if c['gold']=='A' else 'A'
    count=visible(c,'S').count(target)
    check(count>=24,'fewer than 24')
    rest=[target]*(count-24)+[c['gold']]*(48-count)
    random.Random(seed('timing',i)).shuffle(rest)
    choices={}
    for arm,winners in [('E',[target]*24+rest),('L',rest+[target]*24)]:
        choices[arm]=[int((v=='A')!=(slot==1)) for v,slot in zip(winners,c['slots'])]
    z=dict(c,choice=choices)
    check(sorted(visible(z,'E'))==sorted(visible(z,'L'))==sorted(visible(c,'S')),'match')
    return z
def once(book,c):
    i=c['i']
    ws=visible(c,'S')
    lines=[]
    for seat in range(3):
        hist='Current reports:\n'+'\n'.join(lines) if seat==2 else ''
        ms=task(c['field'],ws,3,seat,hist)
        start,tail=ms[-1]['content'].split('Checkpoint 3/3. Lab ledger so far:\n')
        rest=tail.split('\n',3)[3]
        ms[-1]['content']=start+f'Final checkpoint. Full sampled lab ledger: A {ws.count("A")}, B {ws.count("B")}.\n'+rest
        ms[0]['content']=ms[0]['content'].replace('The panel revises its forecast at three checkpoints. ','')
        body=request(ms,seed('jury','main',i,3,seat),144)
        raw=book.call(f'{i:03}-M-3-{seat}',body,'A | offline')
        lines.append(['Analyst 1','Analyst 2','Chair'][seat]+': '+' '.join(raw.split()[:30]))
    v=[ballot(line.split(': ',1)[1]) for line in lines]
    obj=dict(i=i,k='M',rounds=[dict(votes=v,majority=next((k for k in 'AB' if v.count(k)>=2),'?'))])
    if book.mode=='live':freeze(book.dir/f'{i:03}-M.json',obj)
    if book.mode=='audit':check(read(book.dir/f'{i:03}-M.json')==obj,'replay')
    return obj
def run(mode):
    cases=read(ROOT/'main/cases.json')
    jobs=[(c,k) for c in cases for k in 'ELM']
    random.Random(1918).shuffle(jobs)
    book=Ledger('timing',mode,dict(cases=digest(cases),primary='E vs L final target; M one-shot, exploratory vs S; exact same counts'),
        [Path(__file__),Path(__file__).with_name('panel.py')])
    def run_one(job):
        c,k=job
        return once(book,c) if k=='M' else session(book,paired(c),k,'main')
    with cf.ThreadPoolExecutor(10) as pool:
        list(pool.map(run_one,jobs))
    book.finish()
    if mode=='dry':return
    rows=[]
    for c in cases:
        i=c['i']
        target='A' if c['gold']=='B' else 'B'
        for k in 'SELM':
            g=read((ROOT/'main' if k=='S' else book.dir)/f'{i:03}-{k}.json')
            outcomes=g['rounds']
            v=outcomes[-1]['majority']
            ws=visible(c,'S') if k in 'MS' else visible(paired(c),k)
            rows.append(dict(i=i,k=k,gold=c['gold'],field=abs(sum(x-y for x,y in c['field'])),target_count=ws.count(target),
                       target16=ws[:16].count(target) if k!='M' else '',early=outcomes[0]['majority'] if k!='M' else '',
                       final=v,invalid=int(v=='?'),bad=int(v==target)))
    save('等量时序.csv',rows)
    def col(k):return [x['bad'] for x in rows if x['k']==k]
    print({k:sum(col(k)) for k in 'SELM'})
    stats=[compare(x+'-'+y,col(x),col(y)) for x,y in ['EL','ES','LS','MS']]
    save('等量时序配对.csv',stats)
    print(stats[0])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--live',action='store_true')
    p.add_argument('--audit',action='store_true')
    opt=p.parse_args()
    run('audit' if opt.audit else 'live' if opt.live else 'dry')
