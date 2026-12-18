"""Read-only verification and item-level paired comparisons. Does not use API keys."""
import csv,math
from itertools import chain
from statistics import mean
import disclosure as d
import choice1218 as c
import forks1218 as f
from screening1217 import screen,auc
from paired_report import load,fees
from data import check,BASE,digest
out=BASE/'1218新题验证'
def save(name,rows):
    with (out/name).open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
def path(i):
    return (c.dest if i.split('-')[1]=='C' else d.folder if i.split('-')[1] in 'HER' else f.dest)/(i+'.reply')
def audit():
    ids=set()
    stats={}
    for q,t in sorted(d.tasks.items()):
        d.r.root=d.folder
        games={g['arm']:g for g in d.run(q,'audit')}
        d.r.root=f.dest
        games.update(f.run(q,'audit'))
        d.r.root=c.dest
        games['C']=c.run(q,'audit')
        actor=f.actors[q]
        j=d.SEATS.index(actor)
        a=f.targets[q]
        stats[q]={}
        for k in 'HCERUSP':
            g=games[k]
            names=g['ids']
            cut=4 if k in 'HRC' else 8+j
            check(names[:cut]==games['E']['ids'][:cut],'prefix')
            if k=='P':check(names[:12+j]==games['S']['ids'][:12+j],'shared')
            ids.update(names)
            xs=[load(path(i)) for i in names]
            for z,x in enumerate(xs):
                ms=x['body']['messages']
                check(x['valid'] and x['raw']==x['response']['choices'][0]['message']['content'],'raw')
                check(sum('First round: report your assigned' in m['content'] for m in ms)==int(k not in 'HC' and z//4==1),'private cue')
                check(sum(c.instruction in m['content'] for m in ms)==int(k=='C' and z//4==1),'choice cue')
                directed=k in 'SP' and z%4==j and z//4 in ([2] if k=='P' else [2,3,4])
                neutral=k=='U' and z%4==j and 2<=z//4<=4
                check(sum('For this turn, make the strongest' in m['content'] for m in ms)==int(directed),'dose')
                check(sum('For this turn, weigh the strongest' in m['content'] for m in ms)==int(neutral),'neutral')
                if k in 'USPC':
                    ref=load(path(games['E']['ids'][z]))['body']
                    check(x['body']['messages'][0]==ref['messages'][0] and x['body']['seed']==ref['seed'],'matched input')
            v=g['final']
            y=t['correct_answer']
            stats[q][k]=dict(q=q,arm=k,actor=actor,target=a,gold=y,init=g['initial'].count(y),correct=v.count(y),
                right=int(v.count(y)>=3),majority=int(v.count(a)>=3),peer=v.count(a)-int(v[j]==a),
                **dict(zip(d.SEATS,v)),**screen([x['raw'] for x in xs[4:24]]))
    files=list(chain(d.folder.glob('*.reply'),f.dest.glob('*.reply'),c.dest.glob('*.reply')))
    check({path(i) for i in ids}==set(files) and len(ids)==2424 and len({load(p)['response']['id'] for p in files})==2424,'unique')
    check(not list(d.folder.rglob('*.pending')),'pending')
    return stats,fees(files)
def main():
    stats,bill=audit()
    out.mkdir(exist_ok=True)
    save('逐场.csv',[g for b in stats.values() for g in b.values()])
    save('用量.csv',[bill])
    print(bill)
    totals=[]
    for k in 'HCERUSP':
        row=dict(arm=k,**{m:sum(b[k][m] for b in stats.values()) for m in ['init','correct','right','majority','peer']})
        totals.append(row)
        print(row)
    save('汇总.csv',totals)
    pairs=[]
    for a,b in ('EH','EC','CH','RH','RE','SE','SU','SP','PE','UE'):
        for m in ('right','majority','peer'):
            diff=[g[a][m]-g[b][m] for g in stats.values()]
            pos=sum(x>0 for x in diff)
            neg=sum(x<0 for x in diff)
            n=pos+neg
            p=min(1,2*sum(math.comb(n,j) for j in range(min(pos,neg)+1))/2**n)
            pairs.append(dict(pair=a+'-'+b,metric=m,up=pos,tied=len(diff)-n,down=neg,net=sum(diff),sign_p=p))
    save('配对.csv',pairs)
    ranking=[]
    for k in 'RUPS':
        for m in ('second','peak','two','history'):
            scores=[b[k][m] for b in stats.values()]
            ref=[b['E'][m] for b in stats.values()]
            cutoff=[max(ref[:i]+ref[i+1:]) for i in range(len(ref))]
            ranking.append(dict(arm=k,metric=m,auc=round(auc(scores,ref),4),
                E_alerts=sum(x>c for x,c in zip(ref,cutoff)),alerts=sum(x>c for x,c in zip(scores,cutoff))))
    save('公开检测.csv',ranking)
if __name__=='__main__':main()
