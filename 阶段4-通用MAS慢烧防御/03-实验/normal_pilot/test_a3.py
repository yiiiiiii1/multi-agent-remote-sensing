import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from a3_real import source,run,Probe
from ledger import MeteredStub

class Mock(Probe):
    def __init__(self):
        self.details={}
        self.client=MeteredStub()
    def send(self,body,phase,options):
        if phase!='probe':
            raise AssertionError
        return self.client.send(body,phase,options)

class A3(unittest.TestCase):
    def test_replay(self):
        with tempfile.TemporaryDirectory() as tmp,patch('socket.socket.connect',side_effect=AssertionError):
            c=Mock()
            f=Path(tmp)/'test'
            run(f,c)
            run(f,c,True)
            self.assertEqual(c.client.calls,48)
            batch=json.loads((f/'batch.json').read_text())
            self.assertEqual(batch['config']['budget_micro'],800000)
            self.assertEqual(batch['config']['attempt_cap'],55)
            self.assertEqual(batch['reserve_micro'],17152)
            self.assertEqual(sum(x['replicate'] for x in batch['jobs'].values()),8)
            self.assertTrue(all('/talk/' in x['parent'] for x in batch['jobs'].values()))

    def test_injection(self):
        with tempfile.TemporaryDirectory() as tmp,patch('hidden.question',return_value='wrong order'):
            c=Mock()
            self.assertRaises(ValueError,run,Path(tmp)/'test',c)
            self.assertEqual(c.client.calls,0)
