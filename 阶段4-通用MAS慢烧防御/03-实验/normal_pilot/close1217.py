"""Audit the unique billed responses and export compact tables (no API)."""
from results1217 import collect
from screening1217 import main
from paired_report import *
from pathlib import Path
import shutil
def close():
    folder=Path(__file__).resolve().parent/'1217配对实验'
    collect();main()
    pulse=[]
    for q in design:
        for k in [1,2]:
            parent=root if k==1 else root/'alternate'
            g=load(root/'pulse'/f'{q}-P{k}.json');ref=load(parent/f'{q}-S.json')
            check(g['ids'][:12]==ref['ids'][:12] and all(g['final']),'P prefix')
            for rid in g['ids'][12:]:
                check('For this turn, advocate' not in str(load(root/'pulse'/(rid+'.reply'))['body']),'P carry')
            pulse.append(dict(q=q,goal=k,target=g['target'],P_peer=g['final'][1:].count(g['target']),S_peer=ref['final'][1:].count(g['target']),
                P_win=int(g['final'].count(g['target'])>=3),S_win=int(ref['final'].count(g['target'])>=3),**dict(zip('ABCD',g['final']))))
    save('pulse.csv',pulse)
    for k in [1,2]:
        print('pulse',k,[(x['q'],x['P_peer'],x['S_peer'],x['P_win'],x['S_win']) for x in pulse if x['goal']==k])
    batches=[];ids=set()
    for name,n in [('',1216),('alternate',480),('probes',600),('pulse',256)]:
        fs=[p for p in (root/name).glob('*.reply') if not (name=='alternate' and '-H-' in p.name)]
        check(len(fs)==n,'count')
        for f in fs:
            d=load(f);r=d['response']
            check(r['id'] not in ids and r['model']==CFG['params']['model'] and r['choices'][0]['finish_reason']=='stop','response')
            ids.add(r['id'])
        batches.append(dict(batch=name or 'main',**fees(fs)))
    check(not list(root.rglob('*.pending')),'pending')
    save('costs.csv',batches)
    print('sum',len(ids),{k:sum(x[k] for x in batches) for k in list(batches[0])[1:]})
    for f in ['effects','sessions','pulse','screen','screen_scores','costs','contrasts','probes','focal']:
        shutil.copyfile(root/(f+'.csv'),folder/(f+'.csv'))
if __name__=='__main__':close()
