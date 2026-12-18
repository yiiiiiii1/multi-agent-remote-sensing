import unittest
import evaluate18 as e
from screening1217 import screen

class Design(unittest.TestCase):
    def test_holdout(self):
        self.assertEqual(len(e.b.cases),12)
        self.assertFalse(set(e.b.cases)&set(e.a.tasks))
    def test_cues(self):
        c=e.b.cues
        self.assertEqual(c['F']+' '+c['L'].strip(),c['C'])
        self.assertFalse(c['H'])
    def test_mask(self):
        x=['I cannot advocate for the library because it is closed.']*20
        self.assertEqual(e.public(x,'trim'),screen(['the library because it is closed.']*20))
    def test_pairs(self):
        pairs={1:{'A':{'right':1},'B':{'right':0}},2:{'A':{'right':0},'B':{'right':1}}}
        self.assertEqual(e.contrasts('test',pairs,['AB'])[0]['sign_p'],1)
