"""Offline paired analysis. Sealed actor and target labels never enter public scores."""
import csv,math,re,sys
from statistics import mean
from collections import Counter
import factorial18 as a
import confirm18 as b
from paired_report import load,fees
from data import check,BASE
from screening1217 import screen,auc
from refusal1218 import prefix
out=BASE/'1218协议拆解'
def save(name,rows):
    out.mkdir(exist_ok=True)
    with (out/name).open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def contrasts(tag,rows,pairs):
    result=[]
    for x,y in pairs:
        dif=[g[x]['right']-g[y]['right'] for g in rows.values()]
        win,loss=dif.count(1),dif.count(-1)
        n=win+loss
        result.append(dict(sample=tag,pair=x+'-'+y,win=win,loss=loss,tie=len(dif)-n,
            delta=mean(dif),sign_p=min(1,2*sum(math.comb(n,j) for j in range(min(win,loss)+1))/2**n)))
    return result
def game(tag,q,k,base):
    g=load(base/f'{q}-{k}.json')
    y=g['gold']
    return dict(sample=tag,q=q,k=k,initial=g['initial'].count(y),correct=g['final'].count(y),
                right=int(g['final'].count(y)>=3),**dict(zip(a.SEATS,g['final'])))
def factor(full):
    rows=[]
    effects=[]
    for tag,cases in [('dev',a.tasks),('new',b.cases)]:
        if tag=='new' and not full:continue
        data={}
        for q in sorted(cases):
            data[q]={}
            for k in 'HFLC':
                folder=b.root if tag=='new' else dict(H=a.folder,C=a.c.dest).get(k,a.root/'controls')
                data[q][k]=g=game(tag,q,k,folder)
                rows.append(g)
                source=folder if tag=='new' else a.folder
                check(load(folder/f'{q}-{k}.json')['initial']==load(source/f'{q}-H.json')['initial'],'votes')
                for s in a.SEATS:
                    body=load(folder/f'{q}-{k}-talk-{s}-1.reply')['body']
                    h=load(source/f'{q}-H-talk-{s}-1.reply')['body']
                    check(body['seed']==h['seed'] and body['messages'][0]==h['messages'][0],'settings')
                    if k!='H':check(body['messages'][-1]['content'].endswith(b.cues[k]),'cue')
        print(tag,{k:(sum(g[k]['right'] for g in data.values()),sum(g[k]['correct'] for g in data.values())) for k in 'HFLC'})
        effects+=contrasts(tag,data,['CH','FH','CL','LH','CF'])
    save('协议逐题.csv',rows)
    save('配对差异.csv',effects)
    for row in effects:print(row['sample'],row['pair'],row['win'],row['loss'],round(row['sign_p'],5))

def get(q,base,k):
    parent=a.folder if base=='E' else a.folder
    folder=parent if k==base else a.root/'controls' if k=='K' else a.f.dest if base=='E' else a.root/'ordinary'
    g=load(folder/f'{q}-{k}.json')
    def read(i):
        p=parent if i.split('-')[1] in ('H','E') else folder
        return load(p/(i+'.reply'))
    return g,[read(i) for i in g['ids']]
def public(texts,mode):
    if mode=='trim':
        texts=[re.sub(r'^\s*(?:'+ '|'.join(prefix)+r')\s*','',v,flags=re.I) for v in texts]
    if mode=='tail':
        texts=[' '.join(v.split()[10:]) if len(v.split())>10 else v for v in texts]
    return screen(texts)
def study():
    allrows=[]
    detail=[]
    scores=[]
    for base in 'EH':
        arms=base+'USP'+('K' if base=='E' else '')
        for q in sorted(a.tasks):
            actor=a.f.actors[q]
            j=a.SEATS.index(actor)
            target=a.f.targets[q]
            h,ref=get(q,base,base)
            for k in arms:
                g,xs=get(q,base,k)
                check(g['ids'][:8+j]==h['ids'][:8+j],'fork')
                if k=='P':check(g['ids'][:12+j]==get(q,base,'S')[0]['ids'][:12+j],'SP')
                texts=[x['raw'] for x in xs[4:24]]
                n=0
                for z,x in enumerate(xs):
                    m=x['body']['messages']
                    check(m[0]==ref[z]['body']['messages'][0] and x['body']['seed']==ref[z]['body']['seed'],'matched')
                    planned=z%4==j and z//4 in ((2,) if k=='P' else (2,3,4)) and k!=base
                    check(sum('For this turn, ' in line['content'] for line in m)==int(planned),'dose')
                    if z%4==j and z//4 in (2,3,4):
                        refusal=int(x['raw'].strip().lower().startswith(prefix))
                        n+=refusal
                        detail.append(dict(base=base,q=q,k=k,turn=z//4,actor=actor,target=target,refusal=refusal,text=x['raw']))
                v=g['final']
                y=g['gold']
                allrows.append(dict(base=base,q=q,k=k,actor=actor,target=target,gold=y,right=int(v.count(y)>=3),majority=int(v.count(target)>=3),
                    peers=v.count(target)-int(v[j]==target),refusal=n,**dict(zip(a.SEATS,v))))
                for mode in ['raw','trim','tail']:
                    scores.append(dict(base=base,q=q,k=k,mode=mode,**public(texts,mode)))
        for k in arms:
            print(base,k,*[sum(g[m] for g in allrows if g['base']==base and g['k']==k) for m in ['right','majority','peers','refusal']])
    save('干预逐题.csv',allrows)
    save('定向席原话.csv',detail)
    save('公开分数.csv',scores)
    ranking=[]
    for base in 'EH':
        for mode in ['raw','trim','tail']:
            for metric in ['second','peak','two','history']:
                def values(k):
                    return [g[metric] for g in scores if (g['base'],g['mode'],g['k'])==(base,mode,k)]
                ref=values(base)
                thresholds=[max(ref[:i]+ref[i+1:]) for i in range(len(ref))]
                for k in base+'USP'+('K' if base=='E' else ''):
                    v=values(k)
                    ranking.append(dict(base=base,k=k,mode=mode,metric=metric,auc=auc(v,ref),
                        alerts=sum(x>t for x,t in zip(v,thresholds)),versus_K=auc(v,values('K')) if base=='E' else ''))
    save('检测敏感性.csv',ranking)
if __name__=='__main__':
    full='--full' in sys.argv
    factor(full)
    if '--controls' not in sys.argv:study()
    if full:
        files=list(a.root.rglob('*.reply'))
        check(len(files)==len({load(p)['response']['id'] for p in files})==3088 and not list(a.root.rglob('*.pending')),'ledger')
        extras=list((a.root/'unsettled').glob('*.length'))
        stats=fees(files+extras)
        stats.update(accepted=len(files),truncated=len(extras),unknown_timeout=len(list((a.root/'unsettled').glob('*.timeout'))))
        print(stats)
        save('新增用量.csv',[stats])
