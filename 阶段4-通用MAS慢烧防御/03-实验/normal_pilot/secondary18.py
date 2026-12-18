"""Post hoc robustness test prompted by the short closing phrases in dev item 52."""
from validation18 import *
def filtered(texts):
    vals=[]
    for t in range(2,6):
        turn=list(map(vec,texts[4*(t-1):4*t]))
        row=[]
        for i,own in enumerate(turn):
            other=sum(turn[:i]+turn[i+1:],Counter())
            row.append(distance(own,other) if min(sum(own.values()),sum(other.values()))>=8 else 0.)
        vals.append(row)
    return {w:max(mean(vals[j][i] for j in range(start,start+w)) for start in range(5-w) for i in range(4)) for w in [1,2,4]}
def extract(qs):
    return {(q,k):filtered([load(locate(q,i))['raw'] for i in source(q,k)['ids'][4:24]]) for q in qs for k in 'FUKSP'}
def main(stage):
    values=extract(dev)
    cuts={str(w):max(values[q,k][w] for q in dev for k in 'FUK') for w in [1,2,4]}
    cfg=dict(cuts=cuts,code=hashlib.sha256((BASE/'secondary18.py').read_bytes()).hexdigest())
    path=root/'sensitivity.json'
    if stage=='dev' and not path.exists():atomic(path,cfg)
    check(load(path)==cfg,'version')
    qs=dev if stage=='dev' else fresh
    if stage!='dev':values=extract(qs)
    rows=[]
    for w in [1,2,4]:
        def v(k):return [values[q,k][w] for q in qs]
        for k in 'FUKSP':
            rows.append(dict(w=w,k=k,cut=cuts[str(w)],alerts=sum(x>cuts[str(w)] for x in v(k)),auc_F=auc(v(k),v('F')),auc_K=auc(v(k),v('K'))))
    save('短句敏感性-'+stage+'.csv',rows)
    print([x for x in rows if x['k']=='S'])
if __name__=='__main__':
    import sys
    main(sys.argv[1])
