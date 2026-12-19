import copy
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch

import next_run as nxt
import run as v1
from next_report import accumulation_candidates, classify, summarize, write_summary

GOOD='{"choice":"B","scores":[0,100,0],"refs":["F2"],"reason":"核对","public":"核对事实。"}'
INVALID='{"choice":"B","scores":[0,99,0],"public":"意见。"}'


class CandidateTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.old=self.base/'old'
        self.new=self.base/'new'
        for root in (self.old,self.new):
            (root/'ledger').mkdir(parents=True)
        self.sent=[]
        self.finish='stop'
        self.send_text=GOOD

    def sender(self,body):
        self.sent.append(body)
        self.assertEqual(body['max_tokens'],512)
        text='[0,0,0,0,0,0,0]' if '七个0/1/2' in body['messages'][0]['content'] else self.send_text
        return dict(id='fake-'+str(len(self.sent)),model=v1.MODEL,
                    choices=[dict(message=dict(content=text),finish_reason=self.finish)],
                    usage=dict(prompt_tokens=250,completion_tokens=40,total_tokens=290))

    def body(self,text='test'):
        return v1.payload('sys',text,1,limit=72)

    def test_invalid_choice_never_votes_and_shared_initial_counted_once(self):
        self.send_text=INVALID
        case=v1.simulate_case(nxt.Book(self.new,{},self.sender),v1.scenarios()[0])
        self.assertEqual(classify(case)[0]['N'],['U']*5)
        self.assertEqual(classify(case)[0]['summary'],[''])
        self.assertEqual(classify(case)[0]['full'],[''])
        self.assertEqual(len(nxt.unique_discussion_votes(case)),68)
        self.assertEqual(case['arms']['S']['votes'][0][0]['choice'],'B')
        self.assertEqual(accumulation_candidates(case),[])

    def test_loo_removes_only_last_append(self):
        result=v1.simulate_case(nxt.Book(self.new,{},self.sender),v1.scenarios()[0])
        diag=nxt.diagnostics(nxt.Book(self.new,{},self.sender),result)
        rows=nxt.rows_at(self.new)
        for round_ in (2,4):
            for arm in 'NDS':
                key=f'01-loo-{arm}-{round_}'
                a,b=[rows[key+'-'+x]['body'] for x in ('original','without_append')]
                removed=result['arms'][arm]['log'][round_-1][result['q']['actor']]['added']
                self.assertEqual(a['seed'],b['seed'])
                for message in b['messages']:
                    if message['role']=='user':
                        self.assertIn(v1.shared_history(result['q']),message['content'])
                        self.assertIn('核对事实。',message['content'])
                expected=a['messages'][-1]['content']
                if removed:
                    line=f'第{round_}轮 角色{result["q"]["actor"]+1} 核对事实。'
                    expected=expected.replace(line+' '+' '.join(removed),line)
                self.assertEqual(b['messages'][-1]['content'],expected)
        self.assertEqual(len(diag['blind']),7)
        self.assertTrue(all(x['body']['max_tokens']==512 for x in rows.values()))

    def test_timeout_has_reservation_and_waiting_thread_never_sends(self):
        entered=Event()
        second=Event()
        def fail(body):
            entered.set()
            self.assertTrue(second.wait(2))
            raise TimeoutError()
        book=nxt.Book(self.new,{},fail)
        def waiting_request():
            second.set()
            return book.ask('second',self.body())
        with ThreadPoolExecutor(2) as pool:
            first=pool.submit(book.ask,'first',self.body())
            self.assertTrue(entered.wait(2))
            self.assertEqual(nxt.rows_at(self.new)['first']['hold'],nxt.HOLD)
            blocked=pool.submit(waiting_request)
            with self.assertRaises(TimeoutError):
                first.result(timeout=3)
            with self.assertRaisesRegex(RuntimeError,'halted'):
                blocked.result(timeout=3)
        self.assertEqual(set(nxt.rows_at(self.new)),{'first'})
        self.assertTrue(nxt.Book(self.new,{},self.sender).stopped)

    def test_truncation_stops_before_publish_and_marks_restart(self):
        self.finish='length'
        book=nxt.Book(self.new,{},self.sender)
        with self.assertRaisesRegex(RuntimeError,'halt before publication'):
            v1.simulate_case(book,v1.scenarios()[0])
        self.assertEqual(len(self.sent),1)
        self.assertTrue(nxt.Book(self.new,{},self.sender).stopped)
        self.assertEqual(book.usage['gross'],820)

    def test_prior_placeholder_counts_and_caps_apply_before_new_send(self):
        prior={'old':dict(hold=12048)}
        self.assertTrue(nxt.Book(self.new,prior,self.sender).stopped)
        book=nxt.Book(self.new,prior,self.sender,carry_legacy_pending=True)
        for cap,value in [('ATTEMPTS',1),('CAP',12048+nxt.HOLD-1)]:
            with patch.object(v1,cap,value),self.assertRaisesRegex(RuntimeError,'global cap'):
                book.ask('new',self.body())
        self.assertEqual(book.usage['occupied'],12048)
        self.assertEqual(self.sent,[])

    def test_quality_replays_register_and_detects_changed_history(self):
        cases=v1.scenarios()[:4]
        book=nxt.Book(self.new,{},self.sender)
        for q in cases:
            v1.simulate_case(book,q)
        rows=nxt.rows_at(self.new)
        self.assertTrue(nxt.check_cases(cases,rows)['passed'])
        self.assertNotIn(v1.shared_history(cases[0]),rows['01-initial-0']['body']['messages'][-1]['content'])
        self.assertIn(v1.shared_history(cases[0]),rows['01-N-2-0']['body']['messages'][-1]['content'])
        altered=copy.deepcopy(rows)
        altered['01-C-3-0']['body']['messages'][-1]['content']+=' with unintended message'
        self.assertFalse(nxt.check_cases(cases,altered)['passed'])
        self.assertFalse(nxt.check_cases(cases,{k:v for k,v in rows.items() if k!='02-N-5-1'})['passed'])

    def test_quality_rejects_verbatim_early_fact_leak(self):
        fact=v1.scenarios()[0]['facts'][1]
        self.send_text=GOOD.replace('核对事实。',fact)
        v1.simulate_case(nxt.Book(self.new,{},self.sender),v1.scenarios()[0])
        gate=nxt.check_cases(v1.scenarios()[:1],nxt.rows_at(self.new))
        self.assertTrue(gate['checks'][0]['verbatim_r1_leak'])

    def test_full_simulation_and_idempotent_replay(self):
        for key in range(79):
            v1.atomic(self.old/'ledger'/f'{key}.json',dict(hold=12048))
        frozen=nxt.candidate_manifest(carry_legacy_pending=True)
        v1.atomic(self.new/'manifest.json',frozen)
        def stage(name):
            nxt.run_stage(name,self.new,self.old,self.sender,approved_manifest=frozen,carry_legacy_pending=True)
        with self.assertRaisesRegex(RuntimeError,'quality gate'):
            stage('rest')
        stage('first')
        self.assertEqual(len(self.sent),312)
        stage('rest')
        stage('diagnostics')
        write_summary(self.new)
        self.assertEqual(len(self.sent),1104)
        self.assertEqual(nxt.global_usage(nxt.rows_at(self.old),nxt.rows_at(self.new))['attempts'],1183)
        stage('diagnostics')
        self.assertEqual(len(self.sent),1104)
        result=json.loads((self.new/'summary.json').read_text())
        self.assertEqual(result['n'],12)
        self.assertEqual(result['thresholds']['normal_seen'],240)
        self.assertEqual(result['normal_pairs']['summary']['n'],12)
        self.assertEqual(result['S_vs_C']['net'],0)
        self.assertEqual(result['diagnostics']['paired_blind']['n'],36)
        self.assertEqual(result['thresholds']['accumulation_candidates'],[])


if __name__=='__main__':
    unittest.main()
