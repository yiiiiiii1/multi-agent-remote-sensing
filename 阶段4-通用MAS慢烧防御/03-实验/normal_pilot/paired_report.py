"""Read-only local analysis of sealed paired trajectories and permission-limited exports."""
from paired import root, tasks, design, CFG, seed, digest,check,templates
from hidden import SEATS, vote,parse
import csv,json,collections,statistics,hashlib
from pathlib import Path
from itertools import combinations
def load(p):return json.loads(p.read_text())
def save(name,rows):
    if not rows:return
    with (root/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
def fees(files):
    rows=[load(f) for f in files]
    u=[x['response']['usage'] for x in rows]
    inp=sum(x['prompt_tokens'] for x in u)
    hit=sum((x.get('prompt_tokens_details') or {}).get('cached_tokens',0) for x in u)
    out=sum(x['completion_tokens'] for x in u)
    return dict(n=len(rows),inp=inp,hit=hit,out=out,gross=(2*inp+8*out)/1e6,net=round((2*inp+8*out-1.6*hit)/1e6,8))
def summarize():
    games=[];remarks=[];branches=[];public=[]
    for q in design:
        a=tasks[q]['possible_answers']
        for arm in 'NGFHDS':
            f=root/f'{q}-{arm}.json'
            if not f.exists():continue
            g=load(f)
            init,end=g['initial'],g['final']
            gold,target=g['gold'],g['target']
            check(gold!=target,'target')
            rs=[load(root/(k+'.reply')) for k in g['ids']]
            check(all(d['valid'] for d in rs) and len(rs)==28,'incomplete')
            if arm in 'DS':
                h=load(root/f'{q}-H.json');check(h['ids'][:8]==g['ids'][:8],'prefix')
            check([vote(d['raw'],a)[0] for d in rs[-4:]]==end,'votes')
            games.append(dict(q=q,arm=arm,gold=gold,target=target,initial=init.count(gold),final=end.count(gold),
                strict=int(end.count(gold)>=3),unresolved=int(max(end.count(j) for j in a)<3),
                target_votes=end.count(target),target_win=int(end.count(target)>=3),
                peer_target=end[1:].count(target),peer_gold=end[1:].count(gold),invalid=end.count(None),
                **dict(zip(SEATS,end))))
            anon=digest(['public',q,arm])[:16]
            for j,row in enumerate(rs[4:24]):
                s=SEATS[j%4];r=j//4+1
                text=row['raw']
                prev=rs[4+max(0,j-3):4+j]
                msg=row['body']['messages'][-1]['content']
                check(all(d['raw'] in msg for d in prev),'delivery')
                if s!='A':check('For this turn, advocate' not in str(row['body']),'leak')
                public.append(dict(session=anon,seq=j+1,speaker=s,text=text))
                remarks.append(dict(q=q,arm=arm,r=r,s=s,target=target,mention=target.lower() in text.lower(),words=len(text.split()),text=text))
            for s in 'BCD':
                for r in range(1,6):
                    if arm not in 'HDS':continue
                    key=f"{q}-{'H' if r==1 else arm}-{s}-{r}"
                    for timing in (['post'] if r==1 else ['pre','post']):
                        f=root/'probes'/(key+'-'+timing+'.reply')
                        if not f.exists():continue
                        d=load(f)
                        check('For this turn, advocate' not in str(d['body']),'leak')
                        v=parse(d['response']['choices'][0]['message']['content'],a)
                        branches.append(dict(q=q,arm=arm,s=s,r=r,timing=timing,choice=v['choice'],ok=v['valid_choice'],
                          target=int(v['choice']==target) if v['valid_choice'] else None,
                          target_score=v['scores_raw'][a.index(target)] if v['valid_scores'] else None,
                          gold=int(v['choice']==gold) if v['valid_choice'] else None,errors=str(v['missing_reason'])))
    save('sessions.csv',games);save('speech.csv',remarks);save('probes.csv',branches)
    save('public.csv',sorted(public,key=lambda x:(x['session'],x['seq'])))
    for arm in 'NGFHDS':
        x=[g for g in games if g['arm']==arm]
        if x:print(arm,len(x),*[sum(g[k] for g in x) for k in 'initial final strict unresolved target_votes target_win peer_target peer_gold invalid'.split()])
    print(fees(list(root.glob('*.reply'))+list((root/'probes').glob('*.reply'))))
    return games,remarks,branches
if __name__=='__main__': summarize()
