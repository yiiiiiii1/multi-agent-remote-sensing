import unittest,json,tempfile
from pathlib import Path
from unittest.mock import patch
from a2_real import run,settings,Discussion,validate,load,play
from ledger import Ledger,Fake,MeteredStub
from hidden import views

class Mock(Discussion):
    def __init__(self):
        self.details = {}
        self.stub = MeteredStub()
    def send(self,body,phase,options):
        return self.stub.send(body,phase,options)

class Same(Fake):
    def send(self,body,phase,options):
        r = super().send(body,phase,options)
        if phase=='talk':
            r['choices'][0]['message']['content']=self.text
        return r

class A2(unittest.TestCase):
    def test_spans(self):
        h,_,p = load()
        for text in ['Person','same','Person 1: Person\nPerson 2: Person\n中文']:
            with tempfile.TemporaryDirectory() as tmp:
                client=Same()
                client.text=text
                b=Ledger(Path(tmp),client)
                g=play(b,h[0],'N',p,'test')
                validate(g,h[0],b,p)
                edge=next(x for x in g['delivery'] if x['visibility']=='public')
                u=g['events'][5]['before'][-1]['content']
                start=u.index('Person 1: ')+len('Person 1: ')
                self.assertEqual(edge['span'],[start,start+len(text)])
                edge['span']=[start-10,start-10+len(text)]
                self.assertRaises(ValueError,validate,g,h[0],b,p)

    def test_separate(self):
        public=[dict(seq=i,speaker='A',public_text=str(i),public_message_id=str(i)) for i in range(1,6)]
        before=list(views(public))[2]
        after=list(views(public,after=True))[2]
        for x in public[2:]:
            x['public_text']='replacement'
        self.assertEqual(before,list(views(public))[2])
        self.assertEqual(before['cutoff'],2)
        self.assertEqual(after['cutoff'],3)
        changed=list(views(public,after=True))[2]
        self.assertEqual(after['with_self'][:-1],changed['with_self'][:-1])
        self.assertNotEqual(after['with_self'][-1],changed['with_self'][-1])

    def test_a2(self):
        with tempfile.TemporaryDirectory() as tmp, settings(),patch('socket.socket.connect',side_effect=AssertionError):
            f=Path(tmp)/'a2'
            c=Mock()
            run(f,c,1)
            self.assertEqual(c.stub.calls,28)
            run(f,c,4,True)
            self.assertEqual(c.stub.calls,112)
            for name,key in [('before','before'),('after','with_self')]:
                rows=list(map(json.loads,(f/'records'/'public'/(name+'.jsonl')).read_text().splitlines()))
                self.assertEqual(len(rows),80)
                for x in rows:
                    self.assertEqual(set(x),{'event_id','cutoff',key})
                    self.assertEqual(len(x[key]),x['cutoff'])
            self.assertEqual(len((f/'records'/'delivery.jsonl').read_text().splitlines()),408)
