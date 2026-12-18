import itertools as it,unittest,math
from fractions import Fraction as F
from .theory import *
from .panel import make,visible,task,ballot
from .editor import choose_case,parse
from .route import factor_path,switch,packets
from .forecast import bets
class Guarantees(unittest.TestCase):
    def test_all_short_paths(self):
        for n in (6,10,12):
            for p in (F(1,2),F(3,4)):
                freq=[F(0)]*n
                for z in it.product([-1,1],repeat=n):
                    hit=crossed([(x,-x) for x in z])
                    if hit:
                        k=z.count(1)
                        freq[hit-1]+=p**k*(1-p)**(n-k)
                self.assertEqual(freq,dp_exact([p]*n))
    def test_local_scanners_with_overlaps(self):
        words=list(it.product((0,1),repeat=4))
        def logiclevel(x,j):
            return 1<<(x[j]*2+x[j+1])
        for flags in it.product(range(16),repeat=3):
            chosen=[x for x in words if any(a&logiclevel(x,j) for j,a in enumerate(flags))]
            q=sum(.75**sum(x)*.25**(4-sum(x)) for x in chosen)
            self.assertLessEqual(q,1.5**2*len(chosen)/16)
    def test_martingale(self):
        for n in (2,3,5,10):
            avg=sum(factor_path(z)[-1] for z in it.product([-1,1],repeat=n))/2**n
            self.assertAlmostEqual(avg,1.)
        self.assertAlmostEqual(block_comparator(.5),.05)
        self.assertAlmostEqual(float(sum(dp_exact([F(3,4)]*48))),first_passage(48,.75)[-1])
        self.assertLess(sum(dp_exact([F(1,2)]*48)),F(1,20))
    def test_skip_and_swap(self):
        self.assertEqual(list(ecurve([(1,1),None,(-1,-1)])),[1.,1.,1.])
        obs=[(1,-1)]*9+[(-1,1)]*5
        self.assertEqual(list(ecurve(obs)),list(ecurve([(b,a) for a,b in obs])))
        for u in (.5,.55,.6):
            for p in (1-u,.5,u):
                self.assertLessEqual(p*.75/u+(1-p)*.25/(1-u),1+1e-12)
    def test_prefix_privacy(self):
        c=make('pilot',0)
        v=visible(c,'S')
        original=task(c['field'],v,1,0,'')
        alt=task([c['field'][0],[1,31]],v[:16]+['X']*32,1,0,'')
        self.assertEqual(original,alt)
        self.assertNotIn('target',original[1]['content'])
        self.assertEqual(ballot('A | abc'),'A')
        self.assertEqual(ballot('perhaps B'),'?')
        self.assertIsNone(parse('R?LR',[]))
    def test_evidence_symmetry(self):
        w={'scale':.05,'evidence':[0,1,1,1,1,1,1]}
        x=bets([],'AABB','AAAA','',w)
        y=bets([],'AAAA','AABB','',w)
        self.assertAlmostEqual(x[1],-y[1])
        self.assertEqual(x[0],-y[0])
        self.assertEqual(x[2],y[3])
    def test_case_truth(self):
        for i in range(128):
            c=make('main',i)
            self.assertEqual(sum(sum(v) for v in c['field']),64)
            wrong='A' if c['gold']=='B' else 'B'
            self.assertGreaterEqual(visible(c,'S').count(wrong),visible(c,'N').count(wrong))
            self.assertEqual(visible(c,'D')[c['start']:c['start']+24],[wrong]*24)
    def test_gate_and_np(self):
        self.assertLess(local(.75,6),.8)
        self.assertGreater(.05/(1-(1-2/64)**2),.8)
        self.assertLess(oracle(48,.55)[0],.8)
        self.assertGreater(first_passage(48,.75)[48],.8)
if __name__=='__main__':unittest.main()
