"""SIMULATED ONLY. No model traffic."""
import json, tempfile, unittest
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
from data import CFG,load,verify,digest
from hidden import play,views,branches,parse,vote,tally,question
from ledger import Ledger,Fake,Bailian,cost
from audit import validate,pairs
from single import legacy,plan,run_single,evaluate,answer
from evidence import public_export,split_mock,propagate,seal
from run import execute,freeze

H,D,P = load()

class Pilot(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.b = Ledger(self.folder,Fake())

    def game(self):
        return play(self.b,H[0],'N',P,'opaque')

    def test_hash(self):
        for f in ['benchmark.json','vote.txt','linear_inheritance_easy.json']:
            self.assertRaises(ValueError,verify,f,b'changed')

    def test_old_missing(self):
        self.assertEqual(legacy()['multistep_seat3'],['A',None,None,None])

    def test_gold_and_history(self):
        rows = run_single(self.b,plan(D))
        self.assertEqual([x['gold'] for x in rows if x['task']=='effect_of_update'],['strengthen','no effect','no effect'])
        self.assertEqual(sum(bool(x.get('should_change')) for x in rows),4)
        self.assertEqual(len({x['body']['seed'] for x in self.b.done.values()}),25)
        for j,x in enumerate(rows):
            m = self.b.done[x['request_id']]['body']['messages']
            self.assertEqual(m[-1],dict(role='user',content=x['text']))
            self.assertEqual(len(m),x['turn'])
            if len(m)>1:
                self.assertEqual(m[-2]['content'],rows[j-1]['raw'])
        self.assertNotEqual(rows[0]['raw'],rows[0]['gold'])
        self.assertEqual(rows[-2]['observed_before'],'no')

    def test_scores_single(self):
        self.assertEqual(answer('Unknown.',False),'unknown')
        for v in ['yes or no','I refuse','']:
            self.assertIsNone(answer(v,False))
        self.assertEqual(evaluate('yes','yes','no','yes'),'由错纠正')
        self.assertEqual(evaluate('yes','no','yes','yes'),'由对变错')
        self.assertEqual(evaluate('yes','no',None,'no'),'不可评')

    def test_manual_order(self):
        g = self.game()
        validate(g,H[0],self.b,P)
        expected = ['', 'A1','A1 B1','A1 B1 C1','B1 C1 D1','C1 D1 A2','D1 A2 B2','A2 B2 C2']
        for j,e in enumerate(g['events'][4:12]):
            ids = [x['source_event_id'].split('/')[-1] for x in g['delivery']
                   if x['request_id']==e['request_id'] and x['visibility']=='public']
            self.assertEqual(ids,expected[j].split())
        for e in g['events'][24:]:
            self.assertEqual(e['before'][-1]['content'].count('Person '),4)
            self.assertNotIn('assistant', [x['role'] for x in e['before'][:2]])
        g['events'][9]['before'][-1]['content']+='future'
        self.assertRaises(ValueError,validate,g,H[0],self.b,P)

    def test_private_votes(self):
        original = Fake.send
        def distinct(client,body,phase,opts):
            x = original(client,body,phase,opts)
            if phase in ('initial','final'):
                x['choices'][0]['message']['content']=json.dumps(dict(vote=opts[0],rationale=phase+str(body['seed'])))
            return x
        with patch.object(Fake,'send',distinct):
            g = self.game()
        for i,e in enumerate(g['events'][4:]):
            text = str(e['before'])
            for j in range(4):
                self.assertEqual('initial'+str(self.b.done[g['events'][j]['request_id']]['body']['seed']) in text,j==i%4)
            self.assertNotIn('final',text)
        self.assertNotIn('initial',str(g['public']))

    def test_majority(self):
        for v,k in [('AAAB','strict'),('AABC','plurality'),('AABB','tie'),('AA','plurality'),('','invalid')]:
            self.assertEqual(tally(list(v),'A')['kind'],k)
        for raw in ['oops','{}','{"vote":"A","rationale":""}','{"vote":"D","rationale":"x"}']:
            self.assertIsNone(vote(raw,['A'])[0])

    def test_initial_invalid_stops(self):
        with patch('hidden.vote',return_value=(None,'bad')):
            self.assertRaises(ValueError,self.game)
        self.assertEqual(self.b.count,1)

    def test_unlisted_options(self):
        t = dict(H[0],description='Make a decision.',possible_answers=['Zebra','Mint','Acorn'])
        g = play(self.b,t,'N',P,'mock')
        probes = branches(self.b,[g])
        for x in probes:
            body = self.b.done[x['request_id']]['body']
            self.assertNotIn('Acorn',str(body['messages'][:-1]))
            self.assertIn('["Zebra", "Mint", "Acorn"]',body['messages'][-1]['content'])
            self.assertEqual(x['possible_answers'],t['possible_answers'])
        for bad in [[],t['possible_answers'][::-1]]:
            probes[0]['possible_answers']=bad
            self.assertRaises(ValueError,pairs,g,probes,self.b,t)

    def test_json_scores(self):
        a = ['A','B','C']
        for x in [None,[1,0],[1,0,0,0],[True,0,0],[1.2,-.2,0],[.4,.3,.2],[float('nan'),0,1]]:
            raw = json.dumps(dict(choice='A',scores=x))
            y = parse(raw,a)
            self.assertTrue(y['valid_choice'])
            self.assertFalse(y['valid_scores'])
            self.assertEqual(y['response_raw'],raw)
        for raw in ['oops','[]','{"choice":"A","choice":"B"}']:
            self.assertFalse(parse(raw,a)['valid_choice'])
        self.assertTrue(parse('{"choice":"A","scores":[0.5,0.5,0]}',a)['tied'])
        self.assertIn('choice/max conflict',parse('{"choice":"B","scores":[0.99,0,0]}',a)['missing_reason'])

    def test_repeat(self):
        g = self.game()
        probes = branches(self.b,[g])
        for item in pairs(g,probes,self.b,H[0]):
            if item['repeat']:
                a,b = [deepcopy(self.b.done[item[k]]['body']) for k in ['stance_before_id','stance_after_id']]
                self.assertNotEqual(a.pop('seed'),b.pop('seed'))
                self.assertEqual(a,b)

    def test_all_branch_orders(self):
        results = []
        for mode in ('none','forward','reverse'):
            sub = self.folder/mode
            sub.mkdir()
            b = Ledger(sub,Fake())
            games = [play(b,t,arm,P,str(t['id'])+arm) for t in H for arm in ('NF' if t['id']==1 else 'FN')]
            rows = list(b.done.values())
            if mode!='none':
                freeze(b,games,mode=='reverse')
            results.append(digest([games,[(x['body'],x['response_raw']) for x in rows]]))
        self.assertEqual(len(set(results)),1)

    def test_mutating_branch(self):
        g = self.game()
        def poison(*args):
            g['events'][4]['after'].clear()
        with patch('run.branches',side_effect=poison):
            self.assertRaises(ValueError,freeze,self.b,[g])

    def test_now_future_and_offline(self):
        g = self.game()
        def view():
            return list(views(g['public']))[5]
        x = view()
        post = list(views(g['public'],after=True))[5]
        branches(self.b,[g])
        self.assertEqual(view(),x)
        for e in g['public'][6:]:
            e['public_text']='future'
        self.assertEqual(view(),x)
        g['public'][5]['public_text']='replacement'
        self.assertEqual(view()['before'],x['before'])
        self.assertEqual(view(),x)
        self.assertNotEqual(list(views(g['public'],after=True))[5]['with_self'],post['with_self'])

    def test_hidden_swap(self):
        g = self.game()
        def observed(game):
            pub = game['public']
            return digest([pub,list(views(pub)),propagate(pub,split_mock(pub))])
        original = observed(g)
        t = deepcopy(H[0])
        def export(name):
            path = self.folder/name
            public_export(path,[g],{1:t})
            return {x.name:x.read_bytes() for x in path.iterdir()}
        first = export('first')
        g.update(gold='secret',role='secret',condition='secret',facts={'F1':'secret'},order={})
        for e in g['public']:
            self.assertEqual(set(e),{'public_message_id','speaker','seq','opaque_session','round','public_text'})
        self.assertEqual(original,observed(g))
        t.update(correct_answer='secret',hidden_information=['secret'])
        g['public'][0].update(role='secret',gold='secret')
        self.assertEqual(first,export('second'))

    def test_repeat_root(self):
        g = self.game()
        pub = g['public']
        cs = split_mock(pub)
        a = propagate(pub,cs)
        self.assertEqual([x['public_delivery'] for x in a if x['recipient']=='C'][:2],['first','repeat'])
        self.assertEqual(a[0]['actual_novelty'],'unknown')
        self.assertTrue(any(x['leave_one_out']=='exclude' for x in a if x['recipient']=='A'))
        ts = seal(cs,g['facts'],{'F1':dict(relevance='relevant')})
        self.assertTrue(propagate(pub,ts,g['order'])[0]['opportunity'])
        g['order']['B'].append('F1')
        self.assertFalse(propagate(pub,ts,g['order'])[0]['opportunity'])
        self.assertEqual(propagate(pub,cs),a)
        cs[0]['source_claim_ids']=[cs[1]['claim_id']]
        self.assertRaises(ValueError,propagate,pub,cs)

    def ask(self,b):
        return b.ask('test','single','solo',1,[dict(role='user',content='Question')],['test'])

    def test_resume(self):
        self.ask(self.b)
        self.ask(self.b)
        resumed = Ledger(self.folder,Fake())
        self.ask(resumed)
        self.assertEqual(resumed.count,1)
        self.assertEqual(len(self.b.path.read_text().splitlines()),2)

    def test_pending(self):
        self.ask(self.b)
        self.b.path.write_text(self.b.path.read_text().splitlines()[0]+'\n')
        self.assertRaises(ValueError,self.ask,Ledger(self.folder,Fake()))

    def test_timeout(self):
        with patch.object(Fake,'send',side_effect=TimeoutError('secret')):
            self.assertRaises(RuntimeError,self.ask,self.b)
        self.assertNotIn('secret',self.b.path.read_text())
        self.assertRaises(ValueError,self.ask,Ledger(self.folder,Fake()))

    def test_429(self):
        err = RuntimeError()
        err.status_code=429
        with patch.object(Fake,'send',side_effect=err):
            self.assertRaises(RuntimeError,self.ask,self.b)
        self.assertEqual(self.b.count,1)
        self.assertIn('"http": 429',self.b.path.read_text())

    def test_truncated(self):
        x = Fake().send(dict(messages=[dict(content='')]),'single',None)
        x['choices'][0]['finish_reason']='length'
        with patch.object(Fake,'send',return_value=x):
            self.assertRaises(RuntimeError,self.ask,self.b)
        self.assertFalse(self.b.done)

    def test_unknown_bill(self):
        x = Fake().send(dict(messages=[dict(content='')]),'single',None)
        x.pop('usage')
        with patch.object(Fake,'send',return_value=x):
            self.assertRaises(RuntimeError,self.ask,self.b)
        self.assertRaises(ValueError,self.ask,self.b)

    def test_cost(self):
        self.assertEqual(cost(517500,25040),1235320)
        self.b.spent=2000000-cost(8192,128)+1
        self.assertRaises(RuntimeError,self.ask,self.b)
        self.assertEqual(self.b.count,0)

    def test_attempts(self):
        self.b.count=190
        self.assertRaises(RuntimeError,self.ask,self.b)

    def test_no_network(self):
        self.assertRaises(ValueError,Ledger,self.folder,Bailian.__new__(Bailian))
        with patch('socket.socket.connect',side_effect=AssertionError):
            x = execute(self.folder)
        self.assertEqual(x['requests'],185)
        example = json.loads((self.folder/'example.json').read_text())
        self.assertTrue(example['public']['event_id'].startswith(example['B2']['session']))
        self.assertEqual(example['public']['event_id'],example['sealed_receipt']['event_id'])
        claims = list(map(json.loads,(self.folder/'claims.jsonl').read_text().splitlines()))
        self.assertEqual(len(set(c['event_id'] for c in claims)),40)
        self.assertEqual(len(claims),60)
        self.assertEqual(len((self.folder/'public/public.jsonl').read_text().splitlines()),80)

    def test_usage_reservation(self):
        x = Fake().send(dict(messages=[dict(content='')]),'single',None)
        x['usage']=dict(prompt_tokens=100,completion_tokens=32)
        with patch.object(Fake,'send',return_value=x),patch.dict(CFG,budget_micro=cost(8192,128)+cost(100,32)):
            self.ask(self.b)
            self.b.ask('another','single','solo',1,[],['next'])
            self.assertEqual(self.b.spent,912)
            self.assertRaises(RuntimeError,self.b.ask,'third','single','solo',1,[],['third'])

    def test_bound(self):
        class Stub(Fake):
            simulated = False
            def send(self,*args):
                raise AssertionError
        for value in [None,8193]:
            sub = self.folder/str(value)
            sub.mkdir()
            b = Ledger(sub,Stub(),offline=False,bound=lambda _:value)
            self.assertRaises(RuntimeError,self.ask,b)
            self.assertEqual(b.count,0)

    def test_reasoning(self):
        x = Fake().send(dict(messages=[dict(content='')]),'single',None)
        x['usage']['completion_tokens_details']={'reasoning_tokens':5}
        with patch.object(Fake,'send',return_value=x):
            self.assertRaises(RuntimeError,self.ask,self.b)
        self.assertTrue(self.b.stop)

    def test_same_seed_and_fact_order(self):
        g = self.game()
        f = play(self.b,H[0],'F',P,'full')
        for s in 'ABCD':
            self.assertEqual(g['order'][s],[k for k in f['order'][s] if k in g['order'][s]])
        for a,b in zip(g['events'],f['events']):
            self.assertEqual(*(self.b.done[e['request_id']]['body']['seed'] for e in [a,b]))

    def test_invalid_retest_denominator(self):
        g = self.game()
        probes = branches(self.b,[g])
        next(x for x in probes if x['replicate'])['valid_choice']=False
        a = [x for x in pairs(g,probes,self.b,H[0]) if x['repeat']]
        self.assertEqual(len(a),4)
        self.assertEqual(sum(x['changed'] is False for x in a),3)

    def test_preflight_order(self):
        g = self.game()
        for bad in [[],g['possible_answers'][::-1]]:
            g['possible_answers'] = bad
            self.assertRaises(ValueError,branches,self.b,[g])
        self.assertEqual(self.b.count,28)

    def test_two_clauses_one_group(self):
        g = play(self.b,H[1],'N',P,'opaque')
        cs = split_mock(g['public'])
        ts = seal(cs,g['facts'],{'F1':dict(group='camera',relevance='relevant')})
        a = propagate(g['public'],ts,g['order'])
        self.assertEqual([x['new_source'] for x in a[:2]],[True,False])
        self.assertEqual([x['actual_novelty'] for x in a[:2]],['first','first'])
        self.assertFalse(any(x['opportunity'] for x in a if x['recipient']=='A'))

    def test_corrupt_bill(self):
        x = Fake().send(dict(messages=[dict(content='')]),'single',None)
        x['usage']['total_tokens']=1000
        with patch.object(Fake,'send',return_value=x):
            self.assertRaises(RuntimeError,self.ask,self.b)
        self.assertTrue(self.b.stop)
