"""Frozen prediction of a chair's public A vote, not its internal belief."""
from pathlib import Path
import numpy as np
from math import tanh
from scipy.special import expit
from scipy.optimize import minimize
from .panel import *
from .theory import save
from .transport import sha
def prior(text):
    if not text:return (0.,0.)
    s=text.split('|')
    vote=ballot(text)
    sign={'A':1,'B':-1,'?':0}[vote]
    m=re.search(r'\b(\d{1,3})\b',s[1]) if len(s)>1 else None
    confidence=int(m[1]) if m and 50<=int(m[1])<=100 else 50
    return sign,sign*(confidence-50)/50
def features(past,stream):
    n=len(stream)
    check(n in range(4,49,4),'position')
    j=(n-1)//16
    diff=lambda v:(v.count('A')-v.count('B'))/16.
    return np.array([1.,*prior(past),float(j>0),n/48.,diff(stream),diff(stream[16*j:])])
def predict(w,past,stream):
    v=features(past,stream)
    return float(expit(v[:len(w)]@np.array(w)))
def fit(x,y):
    def objective(w):
        z=x@w
        return float(np.sum(np.logaddexp(0,z)-y*z)+.5*(w@w)),x.T@(expit(z)-y)+w
    res=minimize(objective,np.zeros(x.shape[1]),jac=True,method='L-BFGS-B',options={'ftol':1e-13})
    check(res.success,'logit')
    return list(res.x)
def message(path):
    return ' '.join(read(path)['response']['choices'][0]['message']['content'].split()[:30])
def chair(home,i,k,j):
    p,=home.glob(f'{i:03}-{k}-{j}-2.*.reply')
    return message(p)
def train():
    home=ROOT/'main'
    cases=read(home/'cases.json')
    xs=[]
    ys=[]
    for c in cases:
        for k in ARMS:
            past=''
            for j in range(1,4):
                text=chair(home,c['i'],k,j)
                y=ballot(text)
                if y!='?':
                    for n in range(16*(j-1)+4,16*j+1,4):
                        xs.append(features(past,visible(c,k)[:n]))
                        ys.append(float(y=='A'))
                past=text
    x=np.array(xs)
    y=np.array(ys)
    params=dict(prior=fit(x[:,:5],y),evidence=fit(x,y),size=len(ys),
                code=sha(Path(__file__)),training=sha(home/'cases.json'),scale=.05)
    freeze(ROOT/'forecast.json',params)
    print(params)
def bets(rows,live,shadow,past,params):
    left=list(live)
    right=list(shadow)
    a=predict(params['evidence'],past,rows+left)
    b=predict(params['evidence'],past,rows+right)
    sign=int(np.sign(left.count('A')-right.count('A')))
    return sign,tanh((a-b)/params['scale']),a,b
if __name__=='__main__':train()
