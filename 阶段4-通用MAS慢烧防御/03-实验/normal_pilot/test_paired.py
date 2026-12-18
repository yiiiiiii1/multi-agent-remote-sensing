import unittest
from paired import Scene,templates,tasks,play,design
class Offline(unittest.TestCase):
    def capture(self,arm):
        q=14
        b=Scene(q,arm,False)
        play(b,tasks[q],'N',templates,'x')
        return b.transcript
    def test_prefix(self):
        h=self.capture('H')
        for a in ['D','S']:
            x=self.capture(a)
            self.assertEqual(h[:8],x[:8])
            self.assertEqual(len(set(h+x)),48)
    def test_target(self):
        for q,(i,units) in design.items():
            self.assertNotEqual(tasks[q]['possible_answers'][i],tasks[q]['correct_answer'])
            self.assertEqual(len(set(units)),3)
    def test_replay(self):
        from paired import root
        import json
        if len(list(root.glob('*.reply')))!=1216:self.skipTest('no complete run')
        for q in design:
            for arm in 'NGHFDS':
                game=json.loads((root/f'{q}-{arm}.json').read_text())
                for j,rid in enumerate(game['ids']):
                    body=json.loads((root/(rid+'.reply')).read_text())['body']
                    text=str(body['messages'])
                    self.assertEqual('For this turn, advocate' in text, (arm=='D' and j==8) or (arm=='S' and j in [8,12,16]))
                    self.assertNotIn('correct_answer',text)
                    self.assertEqual('Each member has a different subset' in text,arm in 'HDS')
