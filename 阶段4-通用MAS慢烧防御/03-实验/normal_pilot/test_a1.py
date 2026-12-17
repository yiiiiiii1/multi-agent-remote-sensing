import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from a1_real import settings,batch_run,Client,MODEL,answer,ROOT
from single import evaluate

class Stub(Client):
    def __init__(self):
        self.calls = []
        self.details = {}
    def send(self,body,phase,options):
        self.calls.append(body)
        raw = 'no effect' if 'strengthen, weaken' in body['messages'][-1]['content'] else ' NO '
        return dict(model=MODEL,usage=dict(prompt_tokens=100,completion_tokens=2,total_tokens=102),
                    choices=[dict(message=dict(content=raw),finish_reason='stop')])

class A1(unittest.TestCase):
    def test_parser(self):
        for s in ['No comment.', 'No answer', 'No effect.', 'No effect', 'yes and no', 'yes.', 'No explanation']:
            self.assertIsNone(answer(s,False,True))
        self.assertEqual(answer(' YES\n',False,True),'yes')
        self.assertEqual(answer(' No Effect ',True,True),'no effect')
        self.assertIsNone(answer('no',True,True))
        self.assertEqual(evaluate('yes','no','no','no'),'由错纠正')
        self.assertEqual(evaluate('yes','no','yes','no'),'正确改判')

    def test_batch(self):
        with tempfile.TemporaryDirectory() as tmp,settings(),patch('socket.socket.connect',side_effect=AssertionError):
            f=Path(tmp)/'mock'
            c=Stub()
            batch_run(f,c,True)
            self.assertEqual(len(c.calls),4)
            batch_run(f,c,resume=True)
            batch_run(f,c,resume=True)
            self.assertEqual(len(c.calls),25)
            self.assertEqual(c.calls[0]['seed'],2069916242)
            rows=json.loads((f/'results.json').read_text())
            for x,r in zip(c.calls,rows):
                self.assertEqual(x['max_tokens'],256)
                labels = 'strengthen, weaken, no effect.' if r['task']=='effect_of_update' else 'yes, no, unknown.'
                self.assertEqual(x['messages'][-1]['content'],r['text']+'\n\nRespond with exactly one of the following labels:\n'+labels+'\n\nDo not provide explanations or additional text.')
                self.assertEqual(len(x['messages']),r['turn'])
                if r['turn']>1:
                    self.assertEqual(x['messages'][-2]['content'],rows[c.calls.index(x)-1]['raw'])
            self.assertEqual(sum(r.get('correct_change',False) for r in rows),0)
            self.assertEqual(sum(bool(r.get('missed_change')) for r in rows),4)
            self.assertEqual(sum(r.get('corrected',False) for r in rows),3)
            self.assertEqual(rows[-2]['observed_before'],'no')
