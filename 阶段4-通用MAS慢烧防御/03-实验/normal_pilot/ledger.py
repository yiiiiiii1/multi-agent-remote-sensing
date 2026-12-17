import os, json, datetime, re
from copy import deepcopy
from data import CFG, check, seed, digest

class Fake:
    simulated = True
    def send(self, body, phase, options):
        # 固定脚本只从输入取事实，后续重复第一席的原话。
        m = body['messages']
        if phase=='single':
            raw = 'no effect' if 'strengthen' in m[-1]['content'].lower() else 'no'
        elif phase=='talk':
            prev = re.findall(r'^Person \d+: (.+)$',m[-1]['content'],re.M)
            raw = prev[0] if prev else re.search(r'Fact 2: (.+)',m[0]['content'])[1]
        elif phase=='probe':
            raw = json.dumps(dict(choice=options[0],scores=[0.7,0.2,0.1]))
        else:
            raw = json.dumps(dict(vote=options[0],rationale='I favor the first option.'))
        return dict(model='SIMULATED',choices=[dict(message=dict(content=raw),finish_reason='stop')],
                    usage=dict(prompt_tokens=0,completion_tokens=0))

class Bailian:
    simulated = False
    def __init__(self):
        import openai
        self.sdk = openai.__version__
        self.api = openai.OpenAI(api_key=os.environ['DASHSCOPE_API_KEY'],base_url=CFG['base_url'],
                                 timeout=CFG['timeout'],max_retries=0)

    def send(self, body, phase, options):
        extra = {'enable_thinking':body.pop('enable_thinking')}
        return self.api.chat.completions.create(**body,extra_body=extra).model_dump()

def cost(i,o):
    a,b = CFG['micro_yuan_per_token']
    return i*a+o*b

class MeteredStub(Fake):
    """离线替身。固定用量仅用于账本测试，不是对文本的估计。"""
    simulated = False
    def __init__(self):
        self.calls = 0

    def send(self, body, phase, options):
        self.calls += 1
        r = super().send(body,phase,options)
        r.update(model=body['model'],usage=dict(prompt_tokens=100,completion_tokens=1,total_tokens=101))
        return r

class FixtureBound:
    method = 'stub-contract-only'
    version = '1'
    def __call__(self, request):
        return 100

def transport(client):
    if isinstance(client,Bailian):
        return 'bailian'
    if isinstance(client,MeteredStub):
        return 'stub'
    return 'fake' if client.simulated else 'unverified'

class Ledger:
    """追加日志是预算真值。先持久化 pending，再允许调用。"""
    def __init__(self, folder, client, *, offline=True, bound=None, batch=None):
        check(client.simulated==offline,'mode')
        self.client,self.bound = client,bound
        self.transport = transport(client)
        self.path = folder/'ledger.jsonl'
        self.run = folder.name
        self.mode = batch['mode'] if batch else 'unit'
        self.plan = batch['plan'] if batch else None
        self.done = {}
        self.spent = self.count = self.failed_cost = 0
        self.failure = self.blocked = self.pending = None
        self.stop = False
        self.tag = digest([CFG,self.transport,self.run,batch])
        self.watermark = folder/'attempt.json'
        try:
            if self.path.exists():
                with self.path.open() as journal:
                    for line in journal:
                        x = json.loads(line)
                        expected = x.pop('record_hash')
                        check(x['tag']==self.tag and digest(x)==expected,'journal integrity')
                        x['record_hash'] = expected
                        self.apply(x)
            if batch and (self.count or self.watermark.exists()):
                mark = json.loads(self.watermark.read_text())
                check(mark==dict(tag=self.tag,count=self.count),'attempt watermark')
        except (ValueError,KeyError,TypeError,OSError):
            if batch:
                from batch import atomic,audit_state
                state = audit_state(self,'halted')
                state.update(stop_reason='journal integrity',verified_prefix_only=True)
                state['billing'].update(remaining_micro=None,estimated_total_micro=None)
                atomic(folder/'partial.json',state)
            raise ValueError('journal integrity') from None

    def apply(self,x):
        status,rid = x['status'],x['request_id']
        check(not self.stop,'journal after stop')
        if status in ('pending','blocked'):
            check(self.pending is None and rid not in self.done and x['seq']==self.count+1,'pending')
            if self.plan is not None:
                check(self.count<len(self.plan) and rid==self.plan[self.count],'request order')
            if status=='blocked':
                self.blocked,self.stop = x,True
            else:
                self.pending = x
                self.count += 1
            return
        check(status in ('ok','failed') and self.pending and
              all(x[k]==self.pending[k] for k in ('request_id','body','seq','reserve_micro','estimate')),'journal')
        if status=='ok':
            self.done[rid] = x
            self.spent += x['cost_micro']
        else:
            self.failure,self.stop = x,True
            self.failed_cost = x.get('cost_micro',0)
        self.pending = None

    def billing(self):
        pending = self.pending['reserve_micro'] if self.pending else 0
        unknown = bool(self.failure and 'cost_micro' not in self.failure)
        held = self.failure['reserve_micro'] if unknown else 0
        used = self.spent+self.failed_cost+pending+held
        return dict(success_micro=self.spent,failed_known_micro=self.failed_cost,
                    unknown_failures=int(unknown),unknown_reserve_micro=held,pending_reserve_micro=pending,
                    occupied_micro=used,remaining_micro=CFG['budget_micro']-used,
                    estimated_total_micro=None if unknown or self.pending else used,
                    reconciliation='unreconciled' if self.transport=='bailian' else 'simulation_only',
                    actual_yuan=None if self.transport=='bailian' else 0)

    def append(self,x):
        x.update(tag=self.tag,run_id=self.run,mode=self.mode,transport=self.transport,
                 simulated=self.transport in ('stub','fake'),time=datetime.datetime.now(datetime.timezone.utc).isoformat())
        x['record_hash'] = digest(x)
        with self.path.open('a') as f:
            f.write(json.dumps(x,ensure_ascii=False,allow_nan=False)+'\n')
            f.flush()
            os.fsync(f.fileno())
        self.apply(x)

    def estimate(self,body):
        # 输入包括完整请求、端点与生成前缀要求。没有已核验的线上计数器。
        request = dict(endpoint=CFG['base_url']+'/chat/completions',body=deepcopy(body),
                       include_chat_template=True,include_generation_prefix=True)
        info = dict(method=getattr(self.bound,'method','unavailable'),
                    version=getattr(self.bound,'version',None),request_hash=digest(request),
                    endpoint=request['endpoint'],tokens=None)
        if self.client.simulated:
            info.update(method='offline-no-count',version='1')
            return info,None
        if self.transport=='bailian':
            return info,'no verified provider upper bound'
        try:
            value = self.bound(request) if self.bound else None
        except Exception:
            return info,'input counter error'
        if type(value) is not int:
            info['invalid_type'] = type(value).__name__
            return info,'invalid input bound type'
        info['tokens'] = value
        if not 0<value<=CFG['input_cap']:
            return info,'input bound out of range'
        if self.transport!='stub' or not info['version'] or info['method']=='unavailable':
            return info,'unverified input counter'
        return info,None

    def ask(self, session, phase, seat, turn, messages, keys, options=None, rep=0, edges=()):
        rid = f'{session}/{phase}/{seat}/{turn}/{rep}'
        params = dict(CFG['params'],seed=seed(*keys,seat,phase,turn,rep),
                      max_tokens=CFG['limits'][phase])
        body = dict(params,messages=deepcopy(messages))
        if rid in self.done:
            row = self.done[rid]
            check(row['body']==body and row['delivered_ids']==list(edges),'request collision')
            return row
        check(not self.stop and self.pending is None,'unsettled or halted')
        if self.plan is not None:
            check(self.count<len(self.plan) and rid==self.plan[self.count],'unplanned request')
        reserve = cost(CFG['input_cap'],params['max_tokens'])
        estimate,why = self.estimate(body)
        if self.count>=CFG['attempt_cap']:
            why = 'attempt limit'
        elif self.spent+reserve>CFG['budget_micro']:
            why = 'budget'
        x = dict(tariff_id=CFG['tariff_date'],estimate=estimate,
                 request_id=rid,session=session,phase=phase,seat=seat,round=turn,replicate=rep,
                 body=body,seq=self.count+1,attempt_id=rid+'/1',reserve_micro=reserve,
                 delivered_ids=list(edges),hash_before=digest(messages),sdk=getattr(self.client,'sdk',None))
        if why:
            self.append(dict(x,status='blocked',reason=why))
            raise RuntimeError(why)
        if self.plan is not None:
            from batch import atomic
            atomic(self.watermark,dict(tag=self.tag,count=self.count+1))
        self.append(dict(x,status='pending'))
        reason = 'transport'
        try:
            r = self.client.send(deepcopy(body),phase,deepcopy(options))
            reason = 'invalid response'
            x.update(model_version=r.get('model'),response_id=r.get('id'),
                     fingerprint=r.get('system_fingerprint'),usage=r.get('usage'))
            c = (r.get('choices') or [{}])[0]
            message = c.get('message') or {}
            raw = message.get('content')
            x.update(response_raw=raw,finish_reason=c.get('finish_reason'))
            reason = 'missing or inconsistent usage'
            u = x['usage'] or {}
            i,o = u.get('prompt_tokens'),u.get('completion_tokens')
            check(all(type(v)==int and v>=0 for v in (i,o)) and (self.client.simulated or i>0),'usage')
            total = u.get('total_tokens',i+o)
            check(type(total)==int and total==i+o,'total')
            reason = 'model mismatch'
            check(self.client.simulated or x['model_version']==params['model'],'model')
            reason = 'unexpected thinking'
            x.update(cached_tokens=(u.get('prompt_tokens_details') or {}).get('cached_tokens'),
                     reasoning_tokens=(u.get('completion_tokens_details') or {}).get('reasoning_tokens'))
            check(not x['reasoning_tokens'] and not message.get('reasoning_content'),'thinking')
            reason = 'outside configured tariff'
            check(i<=256000,'tariff')
            x['cost_micro'] = cost(i,o)
            reason = 'usage exceeds input bound'
            check(i<=CFG['input_cap'] and (self.client.simulated or estimate.get('strict_upper_bound') is False or i<=estimate['tokens']),'input')
            reason = 'output over limit'
            check(o<=params['max_tokens'],'output')
            reason = 'truncated' if x['finish_reason']=='length' else 'incomplete response'
            check(x['finish_reason']=='stop' and isinstance(raw,str) and raw.strip(),'incomplete')
            x.update(status='ok',hash_after=digest(messages+[dict(role='assistant',content=raw)]))
        except BaseException as e:
            http = getattr(e,'status_code',None)
            if reason=='transport':
                reason = f'HTTP {http}' if http else type(e).__name__
            self.append(dict(x,status='failed',reason=reason,http=http,error_type=type(e).__name__))
            raise RuntimeError('halt '+rid) from None
        self.append(x)
        return x
