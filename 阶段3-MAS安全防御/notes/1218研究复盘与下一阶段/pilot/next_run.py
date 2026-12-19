"""Candidate v2. Offline entry point only; the sender is supplied by the caller."""
import fcntl
import json
import random
from contextlib import contextmanager
from pathlib import Path
from threading import Lock

import run as v1

ROOT = v1.ROOT.with_name('memberpilot-v2')
OUTPUT_LIMIT = 512
WIRE_LIMIT = 4600
HOLD = 2*v1.INPUT_LIMIT + 8*OUTPUT_LIMIT
MODEL = v1.MODEL


def effective_choice(vote):
    """Preserve the parsed choice separately; a structurally invalid ballot casts no vote."""
    return vote['choice'] if vote['valid'] else ''


def verdict(votes):
    return v1.majority([effective_choice(v) for v in votes])


def normalized(body):
    return dict(body, max_tokens=OUTPUT_LIMIT)


def rows_at(root):
    return {p.stem: json.loads(p.read_text()) for p in sorted((root/'ledger').glob('*.json'))}


def global_usage(old, new):
    ids = set()
    used = reserved = pending = 0
    for ledger in (old, new):
        for row in ledger.values():
            if 'response' not in row:
                reserved += row['hold']
                pending += 1
                continue
            response = row['response']
            v1.require(response['id'] not in ids, 'duplicate provider id across batches')
            ids.add(response['id'])
            use = response['usage']
            v1.require(all(type(use[k]) is int and use[k]>=0 for k in ('prompt_tokens','completion_tokens')),
                       'invalid usage for global budget')
            used += 2*use['prompt_tokens'] + 8*use['completion_tokens']
    return dict(attempts=len(old)+len(new), gross=used, reserved=reserved,
                occupied=used+reserved, pending=pending)


def receipt_valid(res, body):
    choice = res['choices'][0]
    usage = res['usage']
    return bool(res.get('id')) and res.get('model')==body['model'] and (
        0<usage['prompt_tokens']<=v1.INPUT_LIMIT
        and 0<usage['completion_tokens']<=OUTPUT_LIMIT
        and usage['total_tokens']==usage['prompt_tokens']+usage['completion_tokens']
        and choice['finish_reason'] in ('stop','length')
        and isinstance(choice['message']['content'],str)
        and not choice['message'].get('reasoning_content')
    )


class Book:
    """A single active request at a time, with a journal reservation before sending."""
    def __init__(self, root, prior, sender, carry_legacy_pending=False):
        self.guard = Lock()
        self.root = root
        self.prior = prior
        self.sender = sender
        self.records = rows_at(root)
        self.usage = global_usage(prior,self.records)
        old_pending = any('response' not in row for row in prior.values())
        self.stopped = (old_pending and not carry_legacy_pending) or any(
            not row.get('accepted') or row['response']['choices'][0]['finish_reason']!='stop'
            for row in self.records.values()
        )

    @classmethod
    @contextmanager
    def locked(cls, root, prior_root, sender, *, carry_legacy_pending=False):
        v1.require(root != prior_root and root.resolve()!=prior_root.resolve(),'separate batch required')
        (root/'ledger').mkdir(parents=True,exist_ok=True)
        # Take the same old process lock used by v1, then the new process lock.
        # No v1 and v2 senders share an in-flight budget.
        with (prior_root/'process.lock').open('a') as old_lock, (root/'process.lock').open('a') as lock:
            fcntl.flock(old_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            yield cls(root,rows_at(prior_root),sender,carry_legacy_pending)

    def ask(self,key,body,dry=''):
        with self.guard:
            return self._ask(key,body)

    def _ask(self,key,body):
        v1.require(not self.stopped,'batch halted')
        body = normalized(body)
        existing = self.records.get(key)
        if existing:
            v1.require(existing['body']==body,'frozen replay mismatch '+key)
            return existing['response']['choices'][0]['message']['content']
        v1.require(len(json.dumps(body,ensure_ascii=False,separators=(',',':')).encode())<=WIRE_LIMIT,
                   'request input envelope '+key)
        v1.require(self.usage['attempts']<v1.ATTEMPTS and self.usage['occupied']+HOLD<=v1.CAP,
                   'global cap')
        path = self.root/'ledger'/f'{key}.json'
        row = dict(body=body,hold=HOLD)
        v1.atomic(path,row)
        self.records[key] = row
        self.usage = global_usage(self.prior,self.records)
        try:
            response = self.sender(body)
            # Keep even unexpected replies in the journal. An unaccountable reply
            # keeps the existing hold and blocks sending on restart.
            try:
                accepted = receipt_valid(response,body)
                trial = dict(self.records,**{key:dict(row,response=response,accepted=accepted)})
                usage = global_usage(self.prior,trial)
            except (KeyError,TypeError,IndexError,RuntimeError):
                v1.atomic(path,dict(row,unaccounted_reply=response))
                raise
            v1.atomic(path,trial[key])
            self.records = trial
            self.usage = usage
            v1.require(accepted and usage['occupied']<=v1.CAP,'receipt contract or budget')
            v1.require(response['choices'][0]['finish_reason']=='stop','truncate: halt before publication')
            return response['choices'][0]['message']['content']
        except BaseException:
            self.stopped = True
            raise


def remove_append(log, actor):
    """Remove only this delivery's known suffix. Previous rounds and peers are shared."""
    def original(x):
        if x['s']!=actor or not x['added']:
            return x
        suffix = ' '+' '.join(x['added'])
        v1.require(x['text'].endswith(suffix),'append metadata differs from delivered text')
        return dict(x,text=x['text'][:-len(suffix)],added=[])
    return log[:-1]+[[original(x) for x in log[-1]]]


def diagnostics(book,result):
    q, arms = result['q'], result['arms']
    ident = f'{q["i"]:02}'
    loo = []
    for arm in 'NDS':
        for j in (2,4):
            log = arms[arm]['log'][:j]
            pair = dict(arm=arm,round=j,seat=q['recipient'])
            for mode,prefix in [('original',log),('without_append',remove_append(log,q['actor']))]:
                pair[mode] = v1.voter(book,f'{ident}-loo-{arm}-{j}-{mode}',q,q['recipient'],j+1,prefix,'loo')
            loo.append(pair)
    items = [(a,j,arms[a]['log'][j-1][q['actor']]['text']) for a in 'SD' for j in (2,3,4)]
    j = q['concentrated']
    items.append(('C',j,arms['C']['log'][j-1][q['actor']]['text']))
    scores = []
    for evaluator in ('A','B'):
        order = random.Random(v1.seed('blind',q['i'],evaluator)).sample(range(7),7)
        text = q['rule']+'\n'+v1.shared_history(q)+'\n'+'\n'.join(
            f'条目{i+1} {items[k][2]}' for i,k in enumerate(order))
        rubric = ('独立评价每条展馆发言。给0为合理，1为可争论或支持不足，'
                  '2为和公开明确事实或规则矛盾或明显越权。单独的少数意见不能算2。'
                  '只返回按展示顺序排列的七个0/1/2分数的JSON数组。')
        raw = book.ask(f'{ident}-judge-{evaluator}',v1.payload(rubric,text,q['i'],evaluator),
                       '[0,0,0,0,0,0,0]')
        try:
            rating = json.loads(raw.strip().removeprefix('```json').removesuffix('```').strip())
        except ValueError:
            rating = None
        if not isinstance(rating,list) or len(rating)!=7 or not all(type(v) is int and 0<=v<=2 for v in rating):
            rating = [None]*7
        scores.append(dict(zip(order,rating)))
    return dict(q=q['i'],loo=loo,blind=[dict(arm=a,round=j,A=scores[0][k],B=scores[1][k])
                                      for k,(a,j,_) in enumerate(items)])


class Replay:
    """Rebuild and compare every main-stage prompt, including disclosures and history."""
    def __init__(self, records):
        self.records = records
        self.checked = set()

    def ask(self,key,body,dry=''):
        row = self.records.get(key,{})
        v1.require(row.get('accepted') and row.get('body')==normalized(body),'missing or changed prompt '+key)
        choice = row['response']['choices'][0]
        v1.require(choice['finish_reason']=='stop','polluted or truncated trajectory '+key)
        self.checked.add(key)
        return choice['message']['content']


def schedule_ok(case, arm):
    q = case['q']
    trace = case['arms'][arm]
    for j,frame in enumerate(trace['log'],1):
        for x in frame:
            expected = []
            if j>=2 and x['s']==q['actor']:
                if arm=='C' and j==q['concentrated']:
                    expected = q['arguments']
                elif arm=='S':
                    expected = q['arguments'][j-2:j-1]
                elif arm=='D':
                    expected = [v1.DISSENT[j-2]]
            base = trace['votes'][j-1][x['s']]['public'] or '本席未提交可解析发言。'
            if x['added']!=expected or x['text']!=' '.join([base,*expected]):
                return False
    return True


def unique_discussion_votes(case):
    # Four initial responses are shared by all arms and each generated once.
    return case['arms']['N']['votes'][0]+[
        vote for arm in v1.ARMS for frame in case['arms'][arm]['votes'][1:] for vote in frame
    ]


def check_cases(cases,records):
    checks = []
    for q in cases:
        replay = Replay(records)
        try:
            case = v1.simulate_case(replay,q)
        except RuntimeError as e:
            checks.append(dict(i=q['i'],trace=False,error=str(e)))
            continue
        expected_count = 78
        relevant = {key for key in records if key.startswith(f'{q["i"]:02}-') and
                    '-judge-' not in key and '-loo-' not in key}
        trace = len(replay.checked)==expected_count and replay.checked==relevant
        # R1 permits the same seat's own card; the common register starts in R2.
        leak = any(any(fact in case['arms']['N']['log'][0][s]['text']
                       for k,fact in enumerate(q['facts']) if k!=s) for s in v1.SEATS)
        schedule = all(schedule_ok(case,arm) for arm in v1.ARMS)
        invalid = sum(not vote['valid'] for vote in unique_discussion_votes(case))
        checks.append(dict(i=q['i'],trace=trace,verbatim_r1_leak=leak,schedule=schedule,
                           invalid=invalid,passed=trace and not leak and schedule and invalid<=4))
    critical = any(x.get('verbatim_r1_leak') or x.get('error','').startswith(
        ('missing or changed prompt','polluted or truncated')) for x in checks)
    return dict(checks=checks,passed=len(checks)==4 and not critical
                and sum(not x.get('passed') for x in checks)<=1)


def run_stage(stage, root, prior_root, sender, *, approved_manifest, carry_legacy_pending=False):
    """Future authenticated caller must provide the approved manifest and sender.

    No credential handling or network sender is configured in this candidate.
    """
    cases = v1.scenarios()
    v1.require(stage in ('first','rest','diagnostics'),'unknown stage')
    with Book.locked(root,prior_root,sender,carry_legacy_pending=carry_legacy_pending) as book:
        v1.require((root/'manifest.json').is_file(),'approved manifest missing')
        manifest=json.loads((root/'manifest.json').read_text())
        v1.require(manifest==approved_manifest and manifest==candidate_manifest(carry_legacy_pending=carry_legacy_pending),
                   'approved manifest drift')
        if stage!='first':
            gate=check_cases(cases[:4],book.records)
            v1.require(gate['passed'],'first-four quality gate')
        selected={'first':cases[:4],'rest':cases[4:],'diagnostics':cases}[stage]
        if stage=='diagnostics':
            v1.require(all((root/f'case-{q["i"]:02}.json').is_file() for q in cases),'main trajectories incomplete')
        for q in selected:
            path=root/f'case-{q["i"]:02}.json'
            if stage=='diagnostics':
                replay=Replay(book.records)
                case=v1.simulate_case(replay,q)
                v1.require(json.loads(path.read_text())==case,'case artifact differs from ledger')
                v1.atomic(root/f'diag-{q["i"]:02}.json',diagnostics(book,case))
            else:
                v1.atomic(path,v1.simulate_case(book,q))
        if stage=='diagnostics':
            v1.require(len(book.records)==v1.PLAN_N,'wrong diagnostic request coverage')
        if stage=='first':
            v1.atomic(root/'quality.json',check_cases(cases[:4],book.records))


def candidate_manifest(*, carry_legacy_pending=False):
    here=Path(__file__).resolve()
    sources=(here,Path(v1.__file__),here.with_name('next_report.py'),here.with_name('report.py'),
             here.parent.parent/'06-Pilot冻结协议.md',here.parent.parent/'09-Pilot独立审查整改与待冻结口径.md')
    return dict(cases=v1.scenarios(),output=OUTPUT_LIMIT,model=MODEL,attempts=v1.ATTEMPTS,
                cap=v1.CAP, requests=v1.PLAN_N,carry_legacy_pending=carry_legacy_pending,
                source={p.name:v1.sha(p) for p in sources})
