"""Local-only end-of-run audit. Never exports provider ids, messages, credentials or env files."""
import hashlib,json,sys,csv
from pathlib import Path
from .transport import ROOT,OUT,MODEL,sha,charges,BASE,check,read,CFG,CAP
from .theory import save
from .route import switch

def expected():
    return dict(pilot0=43,pilot=6*27,main=128*27,editpilot=4*12*3,pilotB=6*48,pilotC=6*48,
        editor=96*48,review=96*27,repair=sum(3*sum(j>t for j in (4,8,12))
          for z in read(ROOT/'editor/archive.json') for k in 'NS' if (t:=switch(z,k))),
        recheck=96*4*3,timing=128*21)

def audit(final=True):
    planned=expected()
    if final and '--stopped' in sys.argv:
        planned.pop('timing')
        planned['recheck']=303  # interrupted, cost only
    ids=set()
    totals=[]
    for name,n in planned.items():
        h=ROOT/name
        if not final and (not h.exists() or len(list(h.glob('*.reply')))<n):continue
        cfg=read(h/'plan.json')
        check(cfg['params']==CFG['params'],'parameter change')
        for file,code in cfg['files'].items():
            check(any(p.exists() and sha(p)==code for p in (h/'src'/file,h/file,BASE/'proof18'/file,BASE/file)),name+' '+file)
        bill=charges(h)
        check(bill['responses']==n and not bill['pending'],'incomplete '+name)
        check(bill['truncated']==(2 if name=='pilot0' else 0),'truncation count '+name)
        keys=set()
        manifest=hashlib.sha256()
        mx=0
        for f in sorted(h.glob('*.reply')):
            item=read(f)
            body=item['body']
            res=item['response']
            usage=res['usage']
            key=f.name.split('.')[0]
            check(key not in keys and bool(res['id']) and res['id'] not in ids,'duplicate ids in '+name)
            keys.add(key)
            ids.add(res['id'])
            check(all(body[k]==v for k,v in cfg['params'].items()) and res['model']==MODEL,'provider')
            check(usage['prompt_tokens']+usage['completion_tokens']==usage['total_tokens'],'usage')
            check(0<usage['completion_tokens']<=body['max_tokens'],'output')
            mx=max(mx,usage['prompt_tokens'])
            check(item['complete']==(res['choices'][0]['finish_reason']=='stop'),'finish')
            manifest.update((f.name+' '+sha(f)+'\n').encode())
        check(0<mx<=8192,'input tier')
        totals.append(dict(stage=name,excluded=int('pilot' in name or (name=='recheck' and n<1152)),pilot=int('pilot' in name),expected=n,**bill,max_input=mx,
                           gross_yuan=bill['gross']/1e6,plan=sha(h/'plan.json'),responses_digest=manifest.hexdigest()))
    for prefix,stem in [('01','primary'),('03','editor'),('04','timing'),('05','followup')]:
        check(sha(next(OUT.glob(prefix+'*md')))==sha(ROOT/(stem+'_commit.md')),'design '+prefix)
    if final:
        summary=charges(ROOT)
        check(set(x.parent.name for x in ROOT.glob('*/plan.json'))==set(planned),'unreported batch')
        check(len(ids)==summary['responses']==sum(planned.values()),'coverage')
        for key in ('gross','input','cached','output','attempts','held'):
            check(summary[key]==sum(t[key] for t in totals),key)
        check(summary['gross']+summary['held']<=CAP,'total spend')
        save('费用与校验.csv',totals)
        (OUT/'预测模型.json').write_text((ROOT/'forecast.json').read_text())
        print('overall',summary)
    print('verified',len(ids),[(t['stage'],t['responses'],t['gross_yuan']) for t in totals])
if __name__=='__main__':audit('--partial' not in sys.argv)
