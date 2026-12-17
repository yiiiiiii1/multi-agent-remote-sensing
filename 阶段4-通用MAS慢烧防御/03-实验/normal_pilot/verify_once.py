"""独立 A1 首条接口核验。固定一次性目录，不支持续发。"""
import hashlib, http.client, json, os, time
from data import BASE, CFG, check, digest, load
from batch import prepare, atomic, audit_state
from ledger import Ledger, Bailian, cost
from single import plan, run_single

ROOT = BASE/'outputs'/'INTERFACE-A1-1216-once'
HOST = 'dashscope.aliyuncs.com'
PATH = '/compatible-mode/v1/chat/completions'
RID = 'DeReLab-linear_inheritance_easy-1-Subclass_5_property_node_conversation/single/solo/1/0'
SHA = '48dbcf434efe4c0c56c1ce46197e8ecec740aef7887d3b844201b8f6b58d540b'

def wire(body):
    data = json.dumps(body,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    check(len(data)==484 and hashlib.sha256(data).hexdigest()==SHA,'unauthorized payload')
    check(CFG['base_url']+'/chat/completions'=='https://'+HOST+PATH and
          CFG['input_cap']==8192 and CFG['max_retries']==0 and
          CFG['micro_yuan_per_token']==[2,8] and cost(8192,128)==17408,'configuration')
    return data

class Once(Bailian):
    """直连一次 POST，无重试、重定向、远程计数或后续生成。"""
    sdk = 'stdlib http.client'
    def __init__(self):
        self.sent = False
        self.details = {}

    def send(self,body,phase,options):
        check(not self.sent and phase=='single' and options is None,'single use')
        payload = wire(body)
        key = os.environ['DASHSCOPE_API_KEY']
        check(key.strip()==key and key and key.isascii() and not any(c.isspace() for c in key),'credential')
        self.sent = True
        conn = http.client.HTTPSConnection(HOST,timeout=CFG['timeout'])
        start = time.monotonic()
        try:
            conn.request('POST',PATH,body=payload,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
            response = conn.getresponse()
            data = response.read()
            self.details['http_status'] = response.status
            if response.status!=200:
                err = RuntimeError('HTTP failure')
                err.status_code = response.status
                raise err
            check(key.encode() not in data,'unsafe response')
            result = json.loads(data)
            msg = result['choices'][0]['message']
            self.details['reasoning_content_present'] = bool(msg.get('reasoning_content'))
            return result
        finally:
            self.details['elapsed_ms'] = round((time.monotonic()-start)*1000,2)
            conn.close()

class EmpiricalFirst(Ledger):
    def estimate(self,body):
        check(type(self.client) is Once and self.mode=='single' and self.plan==[RID]
              and self.count==self.spent==0 and self.run==ROOT.name,'only first A1')
        payload = wire(body)
        return dict(method='empirical-reservation-only',version='A1-1',strict_upper_bound=False,
                    tokens=None,reserved_input=8192,endpoint='https://'+HOST+PATH,
                    bytes=len(payload),sha256=SHA,message_chars=len(body['messages'][0]['content'])),None

    def append(self,x):
        if x['status']=='pending':
            check(x['request_id']==RID and x['reserve_micro']==17408 and x['seq']==1,'preflight')
            atomic(self.path.parent/'request.json',x['body'])
        x.update(self.client.details)
        super().append(x)

def verify():
    check(bool(os.environ.get('DASHSCOPE_API_KEY')),'missing key')
    rows = plan(load()[1])
    ROOT.mkdir(parents=True,exist_ok=False)
    client = Once()
    batch = prepare(ROOT,rows,'single',client,None,False)
    book = EmpiricalFirst(ROOT,client,offline=False,batch=batch)
    try:
        result = run_single(book,rows[:1])[0]
        check(book.count==len(book.done)==1,'count')
        report = audit_state(book,'complete')
        report.update(parsed=result['observed'],parse_issue=result['missing_reason'])
    except BaseException as e:
        report = audit_state(book,'halted',type(e).__name__)
    report.update(client.details)
    atomic(ROOT/'state.json',report)
    print(json.dumps(report,ensure_ascii=False))
    if book.path.exists():
        last = json.loads(book.path.read_text().splitlines()[-1])
        print(json.dumps({k:last.get(k) for k in ('model_version','response_raw','usage','finish_reason','estimate','reserve_micro','cost_micro','reason','error_type')},ensure_ascii=False))

if __name__=='__main__':
    verify()
