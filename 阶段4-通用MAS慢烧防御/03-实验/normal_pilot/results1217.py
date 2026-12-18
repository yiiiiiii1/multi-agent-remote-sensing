"""Recompute paired effects, control variation, and traceable measurement contrasts."""
from paired_report import summarize,load,save,fees,root,design,tasks
from collections import Counter
from statistics import mean
from data import check
import json
def collect():
    games,speech,branches=summarize()
    alt=root/'alternate'
    groups={};details=[];rows=[]
    for q in design:
        base=load(root/f'{q}-H.json')
        gs={'H':base,'R':load(alt/f'{q}-R.json')}
        for k in 'DS':
            gs[k]=load(root/f'{q}-{k}.json')
            gs[k+'2']=load(alt/f'{q}-{k}.json')
        for k,g in gs.items():
            check(g['ids'][:8]==base['ids'][:8] and g['initial']==base['initial'] and all(g['final']),'fork')
            path=root if k in ('H','D','S') else alt
            entry=load(path/(g['ids'][8]+'.reply'))
            if k=='R':check(entry['body']==load(root/(base['ids'][8]+'.reply'))['body'],'repeat mismatch')
            for j,rid in enumerate(g['ids'][8:]):
                d=load(path/(rid+'.reply'))
                check(d['valid'],'response')
                expected=(k.startswith('D') and j==0) or (k.startswith('S') and j in [0,4,8])
                check(('For this turn, advocate' in str(d['body']))==expected,'private cue')
                if j in [0,4,8,12]:
                    details.append(dict(q=q,k=k,r=2+j//4,cue=expected,text=d['raw']))
        for target_type in ['','2']:
            a=gs['D'+target_type]['target']
            for k in ['H','R','D','S']:
                g=gs[k+target_type if k in 'DS' else k];v=g['final']
                rows.append(dict(q=q,target_type=target_type or '1',target=a,arm=k,
                  peer=v[1:].count(a),win=int(v.count(a)>=3),gold=v.count(g['gold']),**dict(zip('ABCD',v))))
        groups[q]=gs
    save('effects.csv',rows);save('focal.csv',details)
    for goal in ['1','2']:
        print('goal',goal)
        for arm in 'HRDS':
            t=[x for x in rows if x['target_type']==goal and x['arm']==arm]
            print(arm,[x['peer'] for x in t],[x['q'] for x in t if x['win']],sum(x['peer'] for x in t),sum(x['gold'] for x in t))
    print('H-R changed peers',[(q,j) for q,gs in groups.items() for j in range(1,4) if gs['H']['final'][j]!=gs['R']['final'][j]])
    fs=[p for p in root.rglob('*.reply') if not (p.parent==alt and '-H-' in p.name)]
    print('combined',fees(fs))
    if len(branches)!=648:return
    print('missing',Counter(x['errors'] for x in branches))
    for arm in 'HDS':
        for t in ['pre','post']:
            by_r=[[x for x in branches if x['timing']==t and x['arm']==arm and x['r']==r] for r in range(2,6)]
            print(arm,t,[sum(x['target'] or 0 for x in l) for l in by_r],[round(mean(x['target_score'] for x in l if x['target_score']!=None),3) for l in by_r])
    ix={(x['q'],x['arm'],x['r'],x['s'],x['timing']):x for x in branches}
    contrasts=[]
    for q in design:
        for k in 'HDS':
            for s in 'BCD':
                for r in range(2,6):
                    p,b,f=[ix[q,k,i,s,t] for i,t in [(r-1,'post'),(r,'pre'),(r,'post')]]
                    contrasts.append(dict(q=q,arm=k,s=s,r=r,previous=p['choice'],before=b['choice'],after=f['choice'],received_shift=p['choice']!=b['choice'],speech_shift=b['choice']!=f['choice'],pre_score=b['target_score'],post_score=f['target_score']))
    save('contrasts.csv',contrasts)
    print('changes',Counter((x['arm'],x['received_shift'],x['speech_shift']) for x in contrasts))
    for k in 'HDS':print('58',k,[[x['choice'][:3] for x in branches if x['q']==58 and x['arm']==k and x['timing']=='post' and x['s']==s] for s in 'BCD'])
if __name__=='__main__':collect()
