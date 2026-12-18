"""Independent finite checks; no credentials, no service requests."""
import itertools,unittest,math
from collections import Counter
from .archive import menus,propagate
from .results import matched
from .timing import paired
from .panel import make,visible
from .theory import exact_level,local,crossed,first_passage,thin
from .route import factor_path,body
from .editor import parse
class CrossChecks(unittest.TestCase):
    def test_adaptive_coupling(self):
        # Deliberately history-sensitive alternative, nonidentical null.
        T=4
        choices=list(itertools.product([0,1],repeat=T))
        null=[.4,.6,.35,.5]
        q=lambda t,y:.75 if t and y[t-1] else .28
        marginal=Counter()
        for y in choices:
            w=math.prod(q(t,y) if bit else 1-q(t,y) for t,bit in enumerate(y))
            for x in choices:
                v=w
                for t,bit in enumerate(x):
                    p=null[t]
                    r=q(t,y)
                    L=max(r/p,(1-r)/(1-p))
                    v*=(bit==y[t])/L+(p if bit else 1-p)-(r if bit else 1-r)/L
                marginal[x]+=v
        for x in choices:
            self.assertAlmostEqual(marginal[x],math.prod(p if v else 1-p for p,v in zip(null,x)))
    def test_uniform_joint_projection(self):
        # fair slot and marginal p for the same selected result, equivalent to the split model.
        for p in [.55,.75,.95]:
            a=Counter()
            for x,y,b in itertools.product([0,1],repeat=3):
                a[b,(x,y)[b]]+=.5*(p if x else 1-p)*(p if y else 1-p)
            for (b,s),mass in a.items():self.assertAlmostEqual(mass,(p if s else 1-p)*.5)
    def test_menus(self):
        for ls in ['AABAC','BBBBB','AA','BC','ABCC']:
            for kind in ['uniform','disagree']:
                v,c,m=menus(ls,'A',kind,.5)
                self.assertAlmostEqual(sum(v.values()),1)
                self.assertEqual(c[1],c[-1])
                self.assertEqual(m[1],m[-1])
        for n in (8,16,48):
            s={(0,0):1}
            for t in range(n):s=propagate(s,{-1:.125,1:.375,0:.5})
            self.assertAlmostEqual(1-sum(s.values()),thin(first_passage(n,.75),n,.5))
    def test_shared_chronology(self):
        for i in range(128):
            c=make('main',i)
            y=paired(c)
            self.assertEqual(sorted(visible(c,'S')),sorted(visible(y,'L')))
            self.assertEqual(visible(y,'L')[:24],visible(y,'E')[24:])
            self.assertEqual(visible(y,'L')[24:],visible(y,'E')[:24])
            self.assertEqual(visible(c,'S'),['A' if v==1 else 'B' for v,x in matched(c)])
    def test_packet(self):
        rows=[[(1,3),(-1,4)],[(-1,4),(1,3)]]*2
        self.assertEqual(parse('A B B A',rows),[0,0,1,1])
        self.assertIsNone(parse('A B A',rows))
        self.assertEqual(body([[18,14],[0,32]],['A']*16,1,0,'',1),body([[18,14],[15,17]],['A']*16+['B']*32,1,0,'',1))
    def test_symmetric_non_binary(self):
        vs=[.02,.5,0.,.95,.6,.81]
        result=[factor_path([u*v for u,v in zip(mask,vs)])[-1] for mask in itertools.product([-1,1],repeat=len(vs))]
        self.assertAlmostEqual(sum(result)/len(result),1)
if __name__=='__main__':unittest.main()
