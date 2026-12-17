import os,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import verify_once as v

class OnceTests(unittest.TestCase):
    def check_once(self,status):
        with tempfile.TemporaryDirectory() as tmp, patch.object(v,'ROOT',Path(tmp)/v.ROOT.name), \
             patch.dict(os.environ,DASHSCOPE_API_KEY='fixture-only'), \
             patch('http.client.HTTPSConnection') as connect, patch('builtins.print'):
            res = connect.return_value.getresponse.return_value
            res.status = status
            res.read.return_value = json.dumps(dict(model=v.CFG['params']['model'],
                choices=[dict(message=dict(content='Yes.'),finish_reason='stop')],
                usage=dict(prompt_tokens=120,completion_tokens=2,total_tokens=122))).encode()
            v.verify()
            self.assertRaises(FileExistsError,v.verify)
            connect.return_value.request.assert_called_once()
            req = connect.return_value.request.call_args
            self.assertEqual(req.args,('POST',v.PATH))
            body = json.loads(req.kwargs['body'])
            self.assertEqual(v.digest(body),v.SHA)
            self.assertEqual(body['seed'],2069916242)
            self.assertEqual(len(body['messages']),1)
            self.assertFalse(body['enable_thinking'] or body['stream'])
            log = (v.ROOT/'ledger.jsonl').read_text()
            self.assertNotIn('fixture-only',log)
            state = json.loads((v.ROOT/'state.json').read_text())
            self.assertEqual(state['successful'],int(status==200))
            self.assertEqual(state['attempts'],1)
            self.assertEqual(state['planned'],1)
            self.assertEqual(state['billing']['occupied_micro'],256 if status==200 else 17408)
            body['messages'][0]['content']='second'
            self.assertRaises(ValueError,v.wire,body)

    def test_success(self): self.check_once(200)
    def test_failure(self): self.check_once(429)
    def test_timeout(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(v,'ROOT',Path(tmp)/v.ROOT.name), \
             patch.dict(os.environ,DASHSCOPE_API_KEY='fixture-only'), \
             patch('http.client.HTTPSConnection') as connect, patch('builtins.print'):
            connect.return_value.request.side_effect=TimeoutError()
            v.verify()
            self.assertRaises(FileExistsError,v.verify)
            connect.return_value.request.assert_called_once()
            self.assertEqual(json.loads((v.ROOT/'state.json').read_text())['stop_reason'],'TimeoutError')
