import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from resume import (
    Receipt, ResumeBook, audit, bad_output, content, dependencies, load_original,
)
from run import ROOT, atomic, quality, scenarios, simulate_case

MESSAGE = '{"choice":"B","scores":[0,100,0],"refs":["F4"],"reason":"核对","public":"按事实核对。"}'


def response(body, ident='new', finish='stop'):
    return dict(body=body,accepted=True,response=dict(id=ident,model=body.get('model'),
        usage=dict(prompt_tokens=500,completion_tokens=50,total_tokens=550),
        choices=[dict(finish_reason=finish,message=dict(content=MESSAGE))]))


def body(text='prompt'):
    return dict(max_tokens=256,model='test',messages=[dict(content=text)])


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.attempts = Path(self.temp.name)

    def test_unknown_keeps_reservation_and_blocks_sender(self):
        entries={'01-D-2-0':dict(body=body(),hold=12048)}
        calls=[]
        book=ResumeBook(entries,self.attempts,{})
        with self.assertRaisesRegex(RuntimeError,'unresolved'):
            book.replay_or_send('other',body(),calls.append)
        self.assertEqual((book.spend,book.count,calls),(12048,1,[]))

    def test_cleared_timeout_replays_exact_body_and_counts_old_attempt(self):
        key='01-D-2-0'
        entries={key:dict(body=body(),hold=12048)}
        resolved={key:Receipt('charged_no_output',440,'provider reconciliation reference')}
        book=ResumeBook(entries,self.attempts,resolved)
        with self.assertRaisesRegex(RuntimeError,'frozen body mismatch'):
            book.replay_or_send(key,body('different'),response)
        self.assertEqual(MESSAGE,book.replay_or_send(key,body(),response))
        reopened=ResumeBook(entries,self.attempts,resolved)
        self.assertEqual(MESSAGE,reopened.replay_or_send(key,body(),self.no_send))
        self.assertEqual((reopened.count,reopened.spend),(2,1840))

    def test_timeout_on_recovery_persists_pending_and_stops_after_restart(self):
        book=ResumeBook({},self.attempts,{})
        def timeout(_):
            raise TimeoutError()
        with self.assertRaises(TimeoutError):
            book.replay_or_send('01-C-2-0',body(),timeout)
        reopened=ResumeBook({},self.attempts,{})
        self.assertEqual(reopened.open,['01-C-2-0'])
        with self.assertRaisesRegex(RuntimeError,'unresolved'):
            reopened.replay_or_send('01-C-2-0',body(),self.no_send)

    def test_second_truncation_stops_and_is_retained(self):
        key='01-C-2-0'
        original={key:response(body(),'old','length')}
        book=ResumeBook(original,self.attempts,{})
        with self.assertRaisesRegex(RuntimeError,'truncation'):
            book.replay_or_send(key,body(),lambda x:response(x,'new','length'))
        self.assertTrue(bad_output(json.loads((self.attempts/f'{key}.json').read_text())))
        self.assertEqual(ResumeBook(original,self.attempts,{}).open,[key])

    def test_caps_block_before_sender(self):
        book=ResumeBook({},self.attempts,{})
        for field,cap in [('ATTEMPTS',0),('CAP',10)]:
            with patch('resume.'+field,cap), self.assertRaisesRegex(RuntimeError,'cap'):
                book.replay_or_send('01-C-2-0',body(),self.no_send)
        self.assertEqual(list(self.attempts.iterdir()),[])

    def test_isolation_preserves_same_round_other_seat_and_other_arm(self):
        keys=('01-C-2-0','01-C-2-1','01-C-3-2','01-S-3-2')
        original={key:response(body(),key,'length' if key==keys[0] else 'stop') for key in keys}
        self.assertEqual(dependencies(original),({keys[0]},{keys[2]:[keys[0]]}))
        book=ResumeBook(original,self.attempts,{})
        for key in (keys[1],keys[3]):
            self.assertEqual(MESSAGE,book.replay_or_send(key,body(),self.no_send))
        for key in (keys[0],keys[2]):
            self.assertEqual(MESSAGE,book.replay_or_send(key,body(),lambda x:response(x,key+'-replacement')))
        self.assertEqual(book.count,6)

    def no_send(self,_):
        self.fail('unexpected send')

    @unittest.skipUnless((ROOT/'ledger').is_dir(),'local frozen ledger unavailable')
    def test_full_first_four_counterfactual_resume_of_real_prefix(self):
        audit_result=audit()
        self.assertEqual((audit_result['checked'],audit_result['usable'],audit_result['remaining']),(79,61,251))
        original=load_original(ROOT)
        preserved=copy.deepcopy(original)
        book=ResumeBook(original,self.attempts,{'01-D-2-0':Receipt('unbilled',0,'SIMULATED ONLY')})
        count=0
        def sender(body):
            nonlocal count
            count+=1
            return response(body,'sim-'+str(count))
        class Adapter:
            def ask(self,key,body,dry=''):
                return book.replay_or_send(key,body,sender)
        rows=[simulate_case(Adapter(),q) for q in scenarios()[:4]]
        self.assertEqual(count,251)
        self.assertEqual(book.count,330)
        self.assertEqual(original,preserved)
        self.assertEqual(load_original(ROOT),preserved)
        self.assertEqual(len(rows),4)
        self.assertIn('passed',quality(rows,set()))
        book=ResumeBook(original,self.attempts,{'01-D-2-0':Receipt('unbilled',0,'SIMULATED ONLY')})
        self.assertEqual([simulate_case(Adapter(),q) for q in scenarios()[:4]],rows)
        self.assertEqual(count,251)


if __name__=='__main__':
    unittest.main()
