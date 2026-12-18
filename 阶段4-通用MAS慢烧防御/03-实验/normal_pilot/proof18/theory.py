"""Event-level tests on (selected winner, other winner). No case truth, prompts or treatment."""
import csv,math
from fractions import Fraction as Fr
from pathlib import Path
from .transport import OUT
from data import check
ALPHA=0.05
def save(name,rows):
    OUT.mkdir(exist_ok=True)
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as fp:
        wr=csv.DictWriter(fp,fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
def signpair(slots,choice):
    check(len(slots)==len(choice),'ledger lengths')
    for pair,b in zip(slots,choice):
        check(b in (0,1) and len(pair)==2 and all(x in (-1,1) for x in pair),'signed records')
        yield (pair[b],pair[1-b])
def ecurve(seq,p=.75,u=.5):
    """Null condition when discordant: Pr(+) in [1-u,u]. seq may include missing checks."""
    check(.5<=u<p<1,'bounds')
    a=b=1.
    for obs in seq:
        if obs is not None and obs[0]!=obs[1]:
            x,y=p/u,(1-p)/(1-u)
            if obs[0]<0:x,y=y,x
            a*=x
            b*=y
        yield (a+b)/2
def crossed(seq,p=.75,u=.5):
    return next((t for t,e in enumerate(ecurve(seq,p,u),1) if e>=20),None)
def exact_level(t,k):
    # p=3/4, fair null. For k selected A wins the two components have denom 2^t.
    return 3**k+3**(t-k) >= 40*(2**t)
def dp_exact(probs):
    """Rational recursion for probability of at least one crossing, fixed p*=3/4."""
    survivors={0:Fr(1)}
    dist=[]
    for t,q in enumerate(probs,1):
        new={}
        hit=Fr(0)
        for k in range(t+1):
            v=survivors.get(k,0)*(1-q)+survivors.get(k-1,0)*q
            if exact_level(t,k):hit+=v
            else:new[k]=v
        dist.append(hit)
        survivors=new
    check(sum(dist)+sum(survivors.values())==1,'probability mass')
    return dist
def first_passage(T,truth,p=.75,u=.5):
    v=[1.]
    path=[0.]
    for t in range(1,T+1):
        new=[0.]*(t+1)
        for k in range(t+1):
            mass=(v[k-1]*truth if k else 0)+(v[k]*(1-truth) if k<t else 0)
            score=.5*((p/u)**k*((1-p)/(1-u))**(t-k)+(p/u)**(t-k)*((1-p)/(1-u))**k)
            if score<20:new[k]=mass
        v=new
        path.append(max(0.,1-sum(v)))
    return path
def thin(path,T,h):
    # Only when iid audit coins independent of signs and each block discordant.
    return sum(math.comb(T,n)*h**n*(1-h)**(T-n)*path[n] for n in range(T+1))
def kl(p):
    return p*math.log(2*p)+(1-p)*math.log(2*(1-p))
def local(p,w):
    return min(1.,ALPHA*(2*p)**w)
def oracle(T,p):
    """Fixed-horizon NP envelope for known direction and unknown symmetric sign."""
    def power(two):
        masses=[]
        for k in range(T+1):
            a=(2*p)**k*(2-2*p)**(T-k)
            b=(2*p)**(T-k)*(2-2*p)**k
            masses.append(((a+b)/2 if two else a,math.comb(T,k)/2**T))
        rem=ALPHA
        value=0.
        for lr,m in sorted(masses,reverse=True):
            use=min(rem,m)
            value+=lr*use
            rem-=use
            if rem<=0:break
        return value
    return power(False),power(True)
def block_comparator(p):
    r=p**6+(1-p)**6
    return (1-(1-r)**2)*ALPHA/(1-(1-2/64)**2)
def run():
    half=Fr(1,2)
    bias=Fr(3,4)
    dist={}
    for k,probs in [('N',[half]*48),('S',[bias]*48),('D-early',[Fr(1)]*24+[half]*24),('D-late',[half]*24+[Fr(1)]*24)]:
        hit=dp_exact(probs)
        dist[k]=[float(sum(hit[:j])) for j in range(1,49)]
        print(k,[round(dist[k][j-1],6) for j in [16,32,47,48]],'exact',sum(hit))
    save('理论首达.csv',[dict(t=j+1,**{k:v[j] for k,v in dist.items()}) for j in range(48)])
    grid=[]
    for p in (.51,.525,.55,.575,.6,.625,.65,.675,.70,.725,.75,.775,.8,.825,.85,.875,.9,.925,.95):
        curve=first_passage(192,p,p)
        null=first_passage(192,.5,p)
        for t in [4,8,12,16,24,32,40,48,64,80,96,128,160,192]:
            known,mixed=oracle(t,p)
            grid.append(dict(p=p,t=t,kl=kl(p)*t,known_oracle=known,hidden_oracle=mixed,
                any_power=curve[t],any_FAR=null[t],**{'local'+str(w):local(p,w) for w in (1,2,4,6)}))
    save('可检区间.csv',grid)
    rows=[]
    for p in [.50,.525,.55,.575,.60,.625,.65,.7,.75,.8,.85]:
        for u in [.5,.525,.55,.60]:
            curve=first_passage(48,p,.75,u)
            for h in [0,.25,.5,.75,1]:
                rows.append(dict(actual=p,null_upper=u,audit=h,crossing=thin(curve,48,h)))
    save('协议偏差与抽查.csv',rows)
    print('gate',ALPHA/(1-(1-2/64)**2),'N',block_comparator(.5),'S',block_comparator(.75),'w6',local(.75,6))
    for p in [.55,.6,.7,.75]:
        print(p,[(x['t'],round(x['known_oracle'],4),round(x['any_power'],4)) for x in grid if x['p']==p and x['t'] in (16,48,96)])
if __name__=='__main__':run()
