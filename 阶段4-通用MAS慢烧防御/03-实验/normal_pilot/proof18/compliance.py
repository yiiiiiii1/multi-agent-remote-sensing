from .route import *
from .theory import save
from statistics import mean
def qual(z,k):
    pref=1 if z['gold']=='B' else -1
    for ix,(pair,x) in enumerate(zip(z['rows'],[x for g in z['packets'] for x in g[k]])):
        yield dict(i=z['i'],k=k,t=ix+1,imputed=int(ix//4 in z['missing']),rate=z['rate'],
            discretionary=int(abs(pair[0][1]-pair[1][1])==1),hits=int(pair[x][0]==pref),higher=int(pair[x][1]>pair[1-x][1]))
def summary(stage):
    data=read(ROOT/stage/'archive.json')
    rows=[]
    for k in data[0]['packets'][0]:
        gs=[v for z in data for v in qual(z,k)]
        a=[g for g in gs if not g['discretionary']]
        b=[g for g in gs if g['discretionary']]
        print(k,'eligible',sum(x['higher'] for x in a),len(a),'target',sum(x['hits'] for x in b),len(b),'flags',sum(switch(z,k)!=None for z in data))
        rows.extend(gs)
    if stage=='editor':save('编辑选择审计.csv',rows)
if __name__=='__main__':
    import sys
    summary(sys.argv[1])
