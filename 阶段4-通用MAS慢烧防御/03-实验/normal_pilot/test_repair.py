"""第一轮反例。全部客户端均禁网，非零用量由脚本指定。"""
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from data import CFG
from ledger import Bailian,Ledger,MeteredStub,FixtureBound,cost
from run import execute

def read(path):
    return json.loads(path.read_text())

class Fault(MeteredStub):
    def __init__(self,kind,n=2):
        super().__init__()
        self.kind,self.n = kind,n

    def send(self,*args):
        x = super().send(*args)
        if self.calls!=self.n:
            return x
        if self.kind=='timeout':
            raise TimeoutError('redacted')
        if self.kind=='429':
            exc = RuntimeError('redacted')
            exc.status_code = 429
            raise exc
        if self.kind=='missing':
            x.pop('usage')
        if self.kind=='wrong':
            x['model']='other'
        if self.kind=='length':
            x['choices'][0]['finish_reason']='length'
        if self.kind=='over':
            x['usage'].update(prompt_tokens=101,total_tokens=102)
        return x

class Counter(FixtureBound):
    version = 'test-2'
    def __init__(self,value):
        self.value = value
    def __call__(self,envelope):
        self.envelope = envelope
        return self.value

class Repairs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.net = patch('socket.socket.connect',side_effect=AssertionError('network'))
        self.connect = self.net.start()
        self.addCleanup(self.net.stop)

    def tearDown(self):
        self.connect.assert_not_called()

    def folder(self,name):
        f = self.base/name
        f.mkdir()
        return f

    def test_single(self):
        f = self.folder('single')
        c = MeteredStub()
        execute(f,mode='single',client=c)
        self.assertEqual(c.calls,1)
        state = read(f/'state.json')
        self.assertEqual(state['planned'],1)
        self.assertEqual(state['billing']['success_micro'],208)
        self.assertEqual(state['real_attempts'],0)
        self.assertEqual(len(read(f/'batch.json')['scenes']),4)
        self.assertEqual(read(f/'audit.json')['mode'],'single')

    def test_full_nonzero_and_isolation(self):
        f = self.folder('full')
        c = MeteredStub()
        execute(f,mode='full',client=c)
        self.assertEqual(c.calls,185)
        state = read(f/'state.json')
        self.assertEqual(state['billing']['occupied_micro'],38480)
        self.assertEqual(read(f/'audit.json')['counts']['cost_micro'],38480)
        for mode in ['dry','single']:
            self.assertRaises(ValueError,execute,f,resume=True,mode=mode)
        self.assertRaises(ValueError,execute,f,mode='full')
        self.assertRaises(ValueError,execute,self.folder('bad'),mode='dry',client=c)
        self.assertEqual(c.calls,185)

    def test_real_blocked_even_with_fixture(self):
        f = self.folder('real')
        # 不构造 SDK，不取密钥，即使误传替身计数器也不准调用。
        with patch.object(Bailian,'send') as send:
            self.assertRaises(RuntimeError,execute,f,mode='single',client=Bailian.__new__(Bailian),bound=FixtureBound())
            send.assert_not_called()
        x = read(f/'partial.json')
        self.assertEqual((x['attempts'],x['blocked']),(0,1))
        self.assertIsNone(x['billing']['actual_yuan'])

    def test_bad_values(self):
        for i,v in enumerate([True,False,None,0,-1,1.2,100.0,'100',8193]):
            with self.subTest(value=v):
                f = self.folder(str(i))
                c = MeteredStub()
                self.assertRaises(RuntimeError,execute,f,mode='single',client=c,bound=Counter(v))
                self.assertEqual(c.calls,0)
                self.assertEqual(read(f/'partial.json')['blocked'],1)

    def test_complete_envelope_at_cap(self):
        cb = Counter(8192)
        f = self.folder('cap')
        b = Ledger(f,MeteredStub(),offline=False,bound=cb)
        m = [dict(role='system',content='系统\n<|im_start|>'),dict(role='user',content='Hello 中文 " \\ 🧪')]*512
        x = b.ask('s','single','solo',1,m,[])
        self.assertEqual(cb.envelope['body'],x['body'])
        self.assertEqual(cb.envelope['body']['messages'],m)
        self.assertEqual(cb.envelope['body']['model'],CFG['params']['model'])
        self.assertTrue(cb.envelope['include_chat_template'] and cb.envelope['include_generation_prefix'])
        self.assertEqual(cb.envelope['endpoint'],CFG['base_url']+'/chat/completions')
        self.assertEqual(x['estimate']['tokens'],8192)
        self.assertEqual(x['estimate']['version'],'test-2')
        self.assertEqual(x['reserve_micro'],cost(8192,128))
        self.assertEqual(x['usage']['prompt_tokens'],100)

    def failure(self,kind,reason,known):
        f = self.folder(kind)
        c = Fault(kind)
        self.assertRaises(RuntimeError,execute,f,mode='full',client=c)
        x = read(f/'partial.json')
        self.assertEqual((x['attempts'],x['successful'],x['failed'],x['pending']),(2,1,1,0))
        self.assertEqual(x['stop_reason'],reason)
        bill = x['billing']
        self.assertEqual(bill['success_micro'],208)
        self.assertEqual(bill['failed_known_micro'],known or 0)
        self.assertEqual(bill['unknown_failures'],int(known is None))
        self.assertEqual(bill['occupied_micro'],208+(known or cost(8192,128)))
        self.assertEqual(bill['pending_reserve_micro'],0)
        self.assertEqual(bill['actual_yuan'],0)
        self.assertRaises(ValueError,execute,f,mode='full',client=c,resume=True)
        self.assertEqual(c.calls,2)
        self.assertEqual(read(f/'partial.json'),x)
        self.assertNotIn('redacted',(f/'ledger.jsonl').read_text())

    def test_timeout(self): self.failure('timeout','TimeoutError',None)
    def test_rate_limit(self): self.failure('429','HTTP 429',None)
    def test_missing(self): self.failure('missing','missing or inconsistent usage',None)
    def test_wrong_model(self): self.failure('wrong','model mismatch',None)
    def test_truncation(self): self.failure('length','truncated',208)
    def test_over_bound(self): self.failure('over','usage exceeds input bound',210)

    def interrupt(self,f,c,n,status):
        original = Ledger.append
        def append(book,x):
            original(book,x)
            if x['seq']==n and x['status']==status:
                raise KeyboardInterrupt
        with patch.object(Ledger,'append',append):
            self.assertRaises(KeyboardInterrupt,execute,f,mode='full',client=c)

    def resume_after(self,n):
        f = self.folder(str(n))
        c = MeteredStub()
        self.interrupt(f,c,n,'ok')
        self.assertEqual(c.calls,n)
        batch = read(f/'batch.json')
        self.assertEqual(read(f/'partial.json')['billing']['occupied_micro'],208*n)
        again = MeteredStub()
        execute(f,mode='full',client=again,resume=True)
        self.assertEqual(again.calls,185-n)
        self.assertEqual(read(f/'batch.json'),batch)
        journal = (f/'ledger.jsonl').read_bytes()
        rows = [json.loads(x) for x in journal.splitlines()]
        self.assertEqual(len(rows),370)
        self.assertEqual([x['request_id'] for x in rows if x['status']=='ok'],batch['plan'])
        self.assertEqual(len(set(batch['plan'])),185)
        self.assertEqual(read(f/'state.json')['billing']['occupied_micro'],38480)
        execute(f,mode='full',client=again,resume=True)
        self.assertEqual(again.calls,185-n)
        self.assertEqual((f/'ledger.jsonl').read_bytes(),journal)

    def test_after_25(self): self.resume_after(25)
    def test_after_30(self): self.resume_after(30)
    def test_after_137(self): self.resume_after(137)
    def test_after_185(self): self.resume_after(185)

    def test_pending(self):
        f = self.folder('pending')
        c = MeteredStub()
        self.interrupt(f,c,30,'pending')
        self.assertRaises(ValueError,execute,f,mode='full',client=c,resume=True)
        self.assertEqual(c.calls,29)
        x = read(f/'partial.json')
        self.assertEqual((x['pending'],x['attempts']),(1,30))
        self.assertEqual(x['billing']['pending_reserve_micro'],cost(8192,256))
        self.assertEqual(x['billing']['occupied_micro'],29*208+cost(8192,256))

    def test_rebuild(self):
        f = self.folder('rebuild')
        c = MeteredStub()
        execute(f,mode='full',client=c)
        execute(f,mode='full',client=c,resume=True,rebuild=True)
        out = next(f.glob('derived-*'))
        for k in ['audit.json','requests.jsonl','sessions.csv','delivery.jsonl','probes.jsonl']:
            self.assertEqual((f/k).read_bytes(),(out/k).read_bytes())
        self.assertEqual(c.calls,185)

    def test_frozen_budget(self):
        f = self.folder('budget')
        c = MeteredStub()
        self.interrupt(f,c,25,'ok')
        with patch.dict(CFG,budget_micro=3000000):
            self.assertRaises(ValueError,execute,f,mode='full',client=c,resume=True)
        self.assertEqual(c.calls,25)

    def test_modified_journal(self):
        f = self.folder('corrupt')
        c = MeteredStub()
        self.interrupt(f,c,25,'ok')
        p = f/'ledger.jsonl'
        p.write_text(p.read_text().replace('"cost_micro": 208','"cost_micro": 0',1))
        self.assertRaises(ValueError,execute,f,mode='full',client=c,resume=True)
        self.assertEqual(c.calls,25)
        self.assertTrue(read(f/'partial.json')['verified_prefix_only'])

    def test_cap_survives_restart(self):
        f = self.folder('low')
        c = MeteredStub()
        with patch.dict(CFG,budget_micro=cost(8192,128)+208):
            self.interrupt(f,c,2,'ok')
            self.assertRaises(RuntimeError,execute,f,mode='full',client=c,resume=True)
        self.assertEqual(c.calls,2)
        x = read(f/'partial.json')
        self.assertEqual(x['billing']['success_micro'],416)
        self.assertEqual(x['blocked'],1)
        self.assertEqual(x['stop_reason'],'budget')

    def test_second_dry_entry(self):
        f = self.folder('same')
        execute(f)
        before = (f/'ledger.jsonl').read_bytes()
        with patch('ledger.Fake.send') as send:
            self.assertRaises(ValueError,execute,f)
            execute(f,resume=True)
            send.assert_not_called()
        self.assertEqual((f/'ledger.jsonl').read_bytes(),before)
