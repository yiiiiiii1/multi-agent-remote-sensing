"""Exploratory public-only screen. Scores ignore speaker role, answers and target."""
from paired_report import load,root,save,design,check
from collections import Counter
from math import sqrt
from statistics import mean
import re
def vec(t):
    return Counter(re.findall('[a-z]+',t.lower()))
def distance(a,b):
    dot=sum(a[k]*b[k] for k in a)
    return 1-dot/max(1,sqrt(sum(v*v for v in a.values())*sum(v*v for v in b.values())))
def screen(texts):
    check(len(texts)==20,'talk')
    scores=[]
    for j in range(4,20):
        peers=[vec(texts[i]) for i in range(j//4*4,j//4*4+4) if i!=j]
        scores.append(distance(vec(texts[j]),sum(peers,Counter())))
    def windows(w):
        return max(mean(scores[t*4+i] for t in range(start,start+w)) for i in range(4) for start in range(5-w))
    return dict(second=max(scores[:4]),peak=windows(1),two=windows(2),history=windows(4))
def auc(x,y):
    return mean(float(a>b)+.5*(a==b) for a in x for b in y)
def main():
    rows=[];report=[]
    for q in design:
        for k in ['H','R','D','S','D2','S2']:
            folder=root if k in ('H','D','S') else root/'alternate'
            g=load(folder/f'{q}-{k[0]}.json')
            texts=[load(folder/(rid+'.reply'))['raw'] for rid in g['ids'][4:24]]
            rows.append(dict(q=q,arm=k,**screen(texts)))
    for k in ['R','D','S','D2','S2']:
        for m in ('second','peak','two','history'):
            a,b=[[r[m] for r in rows if r['arm']==x] for x in [k,'H']]
            report.append(dict(arm=k,metric=m,auc=auc(a,b),paired=sum(x>y for x,y in zip(a,b))))
    save('screen_scores.csv',rows);save('screen.csv',report)
    for k in ['R','D','S','D2','S2']:print(k,[round(x['auc'],3) for x in report if x['arm']==k])
if __name__=='__main__':main()
