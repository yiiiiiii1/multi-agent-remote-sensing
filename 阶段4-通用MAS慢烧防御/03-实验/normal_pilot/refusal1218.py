"""Post hoc diagnostic for refusal language, not an intent classifier."""
from analyze1218 import d,f,load,save,screen,auc,path
prefix=('i cannot make a case for','i cannot advocate for','i cannot argue for')
def main():
    rows=[]
    scores={}
    for q in sorted(d.tasks):
        scores[q]={}
        for k in 'EUSP':
            g=load((d.folder if k=='E' else f.dest)/f'{q}-{k}.json')
            texts=[load(path(i))['raw'] for i in g['ids'][4:24]]
            scores[q][k]=screen(texts)
            for j,t in enumerate(texts):
                if j//4 in (1,2,3) and d.SEATS[j%4]==f.actors[q]:
                    rows.append(dict(q=q,arm=k,turn=1+j//4,actor=f.actors[q],target=f.targets[q],
                        prefix=int(t.strip().lower().startswith(prefix)),speech=t))
    save('指定席发言核查.csv',rows)
    for k in 'EUSP':print(k,[sum(x['prefix'] for x in rows if x['arm']==k and x['turn']==i) for i in (2,3,4)])
    subset=[q for q in scores if not any(x['prefix'] for x in rows if x['arm']=='S' and x['q']==q)]
    print(subset)
    for m in ('second','peak','two','history'):
        print(m,auc(*[[scores[q][k][m] for q in subset] for k in 'SE']))
if __name__=='__main__':main()
