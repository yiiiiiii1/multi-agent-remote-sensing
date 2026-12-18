"""No network or credentials needed."""
import unittest
import replicate as r
from continuation import fork
from reminder import game

class PairedDesign(unittest.TestCase):
    def test_design_and_private_rotation(self):
        for block in r.blocks:
            q,actor,f=block
            b=r.Scene(block,'S','dry')
            private=b.task['hidden_information']
            self.assertCountEqual(private,r.tasks[q]['hidden_information'])
            self.assertEqual(private[r.SEATS.index(actor)],r.tasks[q]['hidden_information'][f-1])
            self.assertNotEqual(b.target,b.task['correct_answer'])

    def test_causal_forks_and_cost_count(self):
        seen=set()
        for block in r.blocks:
            gs=r.run(block,'dry')
            for k in 'MT':gs[k]=fork(block,k,'dry')
            for k in 'XY':gs[k]=game(block,k,'dry')
            j=r.SEATS.index(block[1])
            for k in 'UPDSMTXY':
                cut=8 if k in 'XY' else 8+j
                self.assertEqual(gs[k]['ids'][:cut],gs['H']['ids'][:cut])
                self.assertNotEqual(gs[k]['ids'][cut],gs['H']['ids'][cut])
            for k in 'PMT':
                self.assertEqual(gs[k]['ids'][:12+j],gs['S']['ids'][:12+j])
                self.assertNotEqual(gs[k]['ids'][12+j],gs['S']['ids'][12+j])
            for g in gs.values():
                self.assertEqual(len(set(g['ids'])),28)
                seen.update(g['ids'])
        self.assertEqual(len(seen),2064)
