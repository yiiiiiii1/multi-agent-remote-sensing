import unittest
from join import *
class Joint(unittest.TestCase):
    def test_loop_and_mixed(self):
        m=Memory('A')
        for origins in [{'A'},{'A','C'},set(),{'?'}]:
            self.assertFalse(m.accept('same',origins,'g',True,True)['新增相关'])
        self.assertTrue(m.accept('independent',{'C'},'g',True,True)['新增相关'])

    def test_inference_and_denial(self):
        m=Memory('B')
        for key in ('推断','否定'):
            self.assertFalse(m.accept(key,{'A'},'source',True,True,False)['新增相关'])
            self.assertTrue(m.accept(key,{'A'},'source',True,True)['新增相关'])

    def test_same_root_and_group(self):
        m=Memory('A',{'one'},{'g'})
        self.assertFalse(m.accept('one',{'B'},'g',True,True)['新记录组'])
        self.assertFalse(m.accept('two',{'B'},'g',True,True)['新记录组'])
        self.assertFalse(m.accept('two',{'C'},'g',True,True)['新增相关'])
        self.assertTrue(m.accept('three',{'C'},'other',True,True)['新记录组'])

    def test_combination(self):
        for a,b in [('stuck','burn'),('burn','stuck')]:
            m=Memory('A',combos=COMBOS)
            self.assertFalse(m.accept(a,{'B'},a,True,True)['组合完成'])
            self.assertEqual(len(m.accept(b,{'C'},b,True,True)['组合完成'].split('|')),1)
            self.assertFalse(m.accept(b,{'C'},b,True,True)['组合完成'])

    def test_public(self):
        m=Memory('D')
        cases=[('x',{'C'},True),('y',{'D'},True),('z',set(),False)]
        self.assertEqual(sum(m.accept(k,o,k,v,True)['新增相关'] for k,o,v in cases),1)
        self.assertEqual(track('1',[],[]),[])

    def test_swap_and_spans(self):
        g={q:data(A2/f'{q}-N.json') for q in ('1','13')}
        texts={q+':'+e['speaker']+str(e['round']):e['public_text'] for q in g for e in g[q]['public']}
        cs=annotate(texts)
        def public():return track('1',g['1']['public'],connect([dict(x) for x in cs],texts))
        def private():
            roots=materials(g)
            return track('1',g['1']['public'],connect([seal(x,roots) for x in cs],texts),roots)
        p,t=public(),private()
        g['1']['order']['A'].append('F3')
        self.assertEqual(p,public())
        self.assertNotEqual(t,private())
        self.assertTrue(all('材料' not in x for x in p))
