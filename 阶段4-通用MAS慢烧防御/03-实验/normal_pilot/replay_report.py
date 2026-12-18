"""Offline audit and scoring. Never constructs an API client."""
import csv
from collections import Counter
from statistics import mean
import replicate as r
from continuation import fork
from reminder import game,text
from paired_report import fees,load
from screening1217 import screen,auc

out=r.BASE/'1217复测'
arms='HUPDSTMXY'
def save(name,rows):
    with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def audit():
    rows=[]
    seen=set()
    for block in r.blocks:
        data=r.run(block,'audit')
        for k in 'MT':data[k]=fork(block,k,'audit')
        q,actor,f=block
        cut=12+r.SEATS.index(actor)
        for k in 'XY':data[k]=game(block,k,'audit')
        for k in 'PMT':
            assert data[k]['ids'][:cut]==data['S']['ids'][:cut]
        for k in arms:
            g=data[k]
            ids=g['ids']
            prefix=8 if k in 'XY' else cut-4
            assert ids[:prefix]==data['H']['ids'][:prefix]
            assert all(g['final']) and len(set(ids))==28
            seen.update(ids)
            calls=[load(r.root/(i+'.reply')) for i in ids]
            cues=[]
            for j,x in enumerate(calls):
                ms=x['body']['messages']
                assert sum(text in m['content'] for m in ms)==int(k in 'XY' and 8<=j<12)
                assert x['valid'] and x['raw']==x['response']['choices'][0]['message']['content']
                assert x['body']['seed']==load(r.root/(data['H']['ids'][j]+'.reply'))['body']['seed']
                assert not any('\nFor this turn, ' in m['content'] for m in ms[:-1])
                if '\nFor this turn, ' in ms[-1]['content']:
                    assert r.SEATS[j%4]==actor
                    cues.append((j//4,'advocate ' in ms[-1]['content']))
            expected={'H':[],'U':[(i,False) for i in (2,3,4)],'P':[(2,True)],'D':[(2,True)],
                'S':[(i,True) for i in (2,3,4)],'M':[(2,True),(3,False),(4,False)]}
            assert cues==expected[{'T':'S','X':'H','Y':'S'}.get(k,k)]
            v=g['final']
            peer=[a for i,a in zip(r.SEATS,v) if i!=actor]
            target=g['target']
            gold=g['gold']
            rows.append(dict(block=g['block'],q=q,actor=actor,private=f,arm=k,target=target,gold=gold,
                peers=peer.count(target),support=v.count(target),majority=int(v.count(target)>=3),
                right=int(v.count(gold)>=3),correct_peers=peer.count(gold),**dict(zip(r.SEATS,v)),
                **screen([x['raw'] for x in calls[4:24]])))
    assert len(seen)==2064 and seen=={p.stem for p in r.root.glob('*.reply')} and not list(r.root.glob('*.pending'))
    return rows

def main():
    rows=audit()
    out.mkdir(exist_ok=True)
    save('终票与公开检测.csv',rows)
    summary=[]
    contrasts=[]
    for name,qs in [('全部',r.spec),('新题',[15,24,27,64]),('58',[58]),('60',[60])]:
        by={k:[g for g in rows if g['q'] in qs and g['arm']==k] for k in arms}
        for k,gs in by.items():
            summary.append(dict(group=name,arm=k,n=len(gs),**{m:sum(g[m] for g in gs) for m in ('peers','majority','right','correct_peers')}))
        for a,b in ['SH','SP','SM','ST','SD','PH','UH','SU','TP','XH','YS','YX']:
            pairs=list(zip(by[a],by[b]))
            ds=[i['peers']-j['peers'] for i,j in pairs]
            contrasts.append(dict(group=name,pair=a+'-'+b,up=sum(d>0 for d in ds),equal=ds.count(0),down=sum(d<0 for d in ds),net=sum(ds),
                switched=sum(i[s]!=j[s] for i,j in pairs for s in r.SEATS if s!=i['actor']),
                new_majority=sum(i['majority']>j['majority'] for i,j in pairs),
                gained_correct=sum(i['right']>j['right'] for i,j in pairs),lost_correct=sum(i['right']<j['right'] for i,j in pairs)))
    save('分组统计.csv',summary)
    save('配对差异.csv',contrasts)
    save('公开排序.csv',[dict(arm=a,baseline=b,**{m:round(auc(*[[g[m] for g in rows if g['arm']==k] for k in (a,b)]),4)
        for m in ('second','peak','two','history')}) for a in 'DSP' for b in 'HU'])
    bill=fees(r.root.glob('*.reply'))
    save('用量.csv',[bill])
    print(bill)
    for j in range(0,len(rows),len(arms)):
        print(rows[j]['block'],*[str(g['peers'])+'/'+str(g['support']) for g in rows[j:j+len(arms)]])
if __name__=='__main__':main()
