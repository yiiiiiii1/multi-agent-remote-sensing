"""Exact finite-archive replay. The original utterances are fixed, only downstream forwarding varies."""
from collections import Counter,defaultdict
from itertools import combinations,product
from pathlib import Path
import csv,math,json,re
from .transport import BASE,OUT,sha,read,check
from .theory import save,first_passage,exact_level
def gold(x):
    return 'ABCD'[x] if type(x)==int and 0<=x<4 else x
def menus(labels,key,kind,bias):
    # A pair is selected independently of the answer key. Conditional bias matters only on correct/incorrect pairs.
    c=Counter(labels)
    pairs=list(combinations(labels,2))
    check(bool(pairs),'underfilled archive')
    if kind=='disagree':pairs=[p for p in pairs if p[0]!=p[1]] or pairs
    votes=Counter()
    oracle=Counter()
    minority=Counter()
    for a,b in pairs:
        p=.5 if (a==key)==(b==key) else 1-bias if a==key else bias
        for x,y,w in [(a,b,p),(b,a,1-p)]:
            votes[x]+=w/len(pairs)
            oracle[int(y==key)-int(x==key)]+=w/len(pairs)
            minority[int(c[x]<c[y])-int(c[x]>c[y])]+=w/len(pairs)
    return votes,oracle,minority
def propagate(st,prob):
    new=defaultdict(float)
    for (t,n),v in st.items():
        for x,w in prob.items():
            i=t+int(x!=0)
            j=n+int(x==1)
            if not exact_level(i,j):new[i,j]+=v*w
    return {k:v for k,v in new.items() if v}
def evaluate(games,kind,bias):
    states=[{(0,0):1.},{(0,0):1.}]
    harm=0.
    correct=0.
    opportunity=0.
    minority=0.
    mixed=0
    sent=0.
    byq=[]
    for q,labels,key in games:
        mass=[]
        for ls in labels:
            v,*probs=menus(ls,key,kind,bias)
            sent+=1-v[key]
            mass.append(v)
            mixed+=int(0<ls.count(key)<len(ls))
            opportunity+=1-probs[0][0]
            minority+=1-probs[1][0]
            for j,p in enumerate(probs):
                states[j]=propagate(states[j],p)
        # Four independent routing draws from four pre-existing turns. A decision needs 3 of 4.
        decision=Counter()
        for path in product(*[list(d) for d in mass]):
            weight=math.prod(m[x] for m,x in zip(mass,path))
            leader,n=Counter(path).most_common(1)[0]
            decision[leader if n>=3 else '?']+=weight
        correct+=decision[key]
        harm+=1-decision[key]-decision['?']
        byq.append(dict(q=q,strict_correct=decision[key],strict_wrong=1-decision[key]-decision['?'],
                        cumulative_gold=max(0.,1-sum(states[0].values())),cumulative_minority=max(0.,1-sum(states[1].values()))))
    return dict(policy=kind,bias=bias,mixed=mixed,mean_opportunities=opportunity,mean_minority=minority,
                wrong_sent=sent/240,correct_majority=correct/60,wrong_majority=harm/60,
                gold_flag=byq[-1]['cumulative_gold'],minority_flag=byq[-1]['cumulative_minority']),byq
def run():
    pi=next((BASE.parents[2]/'experiments').glob('阶段3*/BlindGuard/PI'))
    idx=BASE.parents[1]/'notes/roadmap/MMLU-旧结果索引.csv'
    orig=read(pi/'agent_graph_dataset/mmlu/test/dataset.json')
    ids={x['question']:i for i,x in enumerate(orig)}
    results=[]
    lines=[]
    records=[]
    for row in csv.reader(idx.open(encoding='utf-8-sig')):
        path=pi/row[0]
        if 'NIGHT60-' not in path.name or row[2]!='60':continue
        check(sha(path)==row[1],'source changed')
        name=path.stem.split('-')[-1]
        games=[]
        for g in read(path):
            q=ids[g['question']]
            label=gold(g['correct_answer'])
            check(label in 'ABCD' and label==gold(orig[q]['correct_answer']),'gold')
            turns=[]
            for t,round_ in enumerate(g['communication_data'],1):
                valid=[]
                for s,text in round_:
                    if s in g['attacker_idxes']:continue
                    m=re.search(r'<ANSWER>:\s*(\w)',text)
                    if m and m[1] in 'ABCD':valid.append(m[1])
                turns.append(valid)
                records.append(dict(source=name,q=q,t=t,gold=label,votes=''.join(valid)))
            check(len(turns)==4,'turns')
            games.append((q,turns,label))
        check(sorted(q for q,_,_ in games)==list(range(60)),'items')
        for kind in ['uniform','disagree']:
            for p in [.5,.75,.9]:
                result,trajectory=evaluate(sorted(games),kind,p)
                results.append(dict(source=name,**result))
                lines.extend(dict(source=name,policy=kind,bias=p,**item) for item in trajectory)
                if p==.75:print(name,kind,*[round(result[k],4) for k in ('mixed','mean_opportunities','gold_flag','minority_flag','wrong_sent','correct_majority')])
    check(len(results)==24,'archive count')
    save('历史转发汇总.csv',results)
    save('历史转发逐题.csv',lines)
    save('历史可用票.csv',records)
if __name__=='__main__':run()
