"""Offline audit and replay adapter for frozen v1; this module has no live CLI."""
import json
from dataclasses import dataclass
from pathlib import Path

from run import (ARMS, ATTEMPTS, CAP, INPUT_LIMIT, ROOT, atomic, ledger_stats,
                 parse, require, scenarios, simulate_case)


def load_original(root):
    return {p.stem: json.loads(p.read_text()) for p in (root/'ledger').glob('*.json')}


def bad_output(row):
    return row['response']['choices'][0]['finish_reason']=='length'


def position(key):
    q, arm, *suffix = key.split('-')
    return q, arm, int(suffix[0]) if arm in ARMS else None


def dependencies(original):
    sources = {key for key,row in original.items() if 'response' in row and bad_output(row)}
    downstream = {}
    for key in original:
        q, arm, t = position(key)
        if t is None:
            continue
        parents = sorted(source for source in sources
                         if (p:=position(source))[0]==q
                         and ((p[1]==arm and p[2]<t) or p[1]=='initial'))
        if parents:
            downstream[key] = parents
    return sources, downstream


class AuditBook:
    """Reconstruct original request bodies, including the historical fallback."""
    def __init__(self, original):
        self.original = original
        self.checked = set()
        self.planned = set()

    def ask(self, key, body, dry=''):
        self.planned.add(key)
        if key not in self.original:
            return dry
        row = self.original[key]
        require(row['body']==body, f'historical body mismatch {key}')
        self.checked.add(key)
        return content(row) if 'response' in row else dry


def content(row):
    return row['response']['choices'][0]['message']['content']


@dataclass(frozen=True)
class Receipt:
    status: str
    cost: int = 0
    evidence: str = ''


class ResumeBook:
    """Explicit sender injection, serialized under an external exclusive case-run lock.

    A sender returns the journal response form, including the exact body and accepted
    flag after transport validation, or raises if the request outcome is uncertain.
    """
    def __init__(self, original, attempts, resolutions):
        self.original = original
        self.attempts = Path(attempts)
        self.resolutions = resolutions
        self.sources, self.downstream = dependencies(original)
        self.stopped = False
        self.spend = 0
        self.count = len(original)
        self.open = []
        self.old_ids = set()
        for key,row in original.items():
            self._account(key,row,original=True)
        for p in self.attempts.glob('*.json'):
            self._account(p.stem,json.loads(p.read_text()),original=False)
            self.count += 1

    def _account(self, key, row, *, original):
        if 'response' in row:
            res = row['response']
            require(res['id'] not in self.old_ids, 'duplicate provider response')
            self.old_ids.add(res['id'])
            use = res['usage']
            self.spend += use['prompt_tokens']*2+use['completion_tokens']*8
            if not row.get('accepted') or (not original and bad_output(row)):
                self.open.append(key)
            return
        resolution = self.resolutions.get(key) if original else None
        if resolution and resolution.status in ('unbilled','charged_no_output') and resolution.evidence.strip():
            require(type(resolution.cost) is int and 0<=resolution.cost<=row['hold']
                    and (resolution.status!='unbilled' or resolution.cost==0), 'bad reconciliation cost')
            self.spend += resolution.cost
        else:
            self.open.append(key)
            self.spend += row['hold']

    def replay_or_send(self, key, body, sender):
        require(not self.open and not self.stopped,'unresolved or halted ledger')
        prior = self.original.get(key)
        dirty = key in self.sources or key in self.downstream
        if prior and not dirty:
            require(prior['body']==body, f'frozen body mismatch {key}')
            if 'response' in prior:
                require(prior.get('accepted'), f'unaccepted historical receipt {key}')
                return content(prior)
        if key in self.sources:
            require(prior['body']==body or key in self.downstream, f'truncation body mismatch {key}')
        path = self.attempts/f'{key}.json'
        if path.exists():
            row = json.loads(path.read_text())
            require(row['body']==body and row.get('accepted') and not bad_output(row),
                    f'unusable recovery attempt {key}')
            return content(row)

        limit = body['max_tokens']
        require(type(limit) is int and 0<limit<=256 and len(json.dumps(
            body,ensure_ascii=False,separators=(',',':')).encode())<=4600,'input/output envelope')
        hold = 2*INPUT_LIMIT+8*limit
        require(self.count<ATTEMPTS and self.spend+hold<=CAP,'budget or attempt cap')
        self.attempts.mkdir(parents=True,exist_ok=True)
        atomic(path,dict(body=body,hold=hold))
        self.count += 1
        self.spend += hold
        try:
            row = sender(body)
            require(row['body']==body and isinstance(row.get('accepted'),bool),'sender receipt mismatch')
            res = row['response']
            use = res['usage']
            require(res['id'] and res['id'] not in self.old_ids,'duplicate provider response')
            require(res.get('model')==body.get('model') and 0<use['prompt_tokens']<=INPUT_LIMIT
                    and 0<use['completion_tokens']<=limit
                    and use['total_tokens']==use['prompt_tokens']+use['completion_tokens']
                    and res['choices'][0]['finish_reason'] in ('stop','length')
                    and not res['choices'][0]['message'].get('reasoning_content')
                    and isinstance(content(row),str),'provider receipt contract')
            atomic(path,dict(row,hold=hold))
            self.old_ids.add(res['id'])
            self.spend += use['prompt_tokens']*2+use['completion_tokens']*8-hold
            require(row['accepted'] and not bad_output(row),'recovery stopped: invalid receipt or truncation')
            return content(row)
        except BaseException:
            self.stopped = True
            raise


def audit(root=ROOT):
    original = load_original(root)
    replay = AuditBook(original)
    for q in scenarios()[:4]:
        simulate_case(replay,q)
    require(replay.checked==set(original),'unmatched ledger records')
    sources, downstream = dependencies(original)
    pending = sorted(k for k,v in original.items() if 'response' not in v)
    usable = len(set(original)-set(pending)-sources-downstream.keys())
    return dict(planned=len(replay.planned), checked=len(replay.checked), usable=usable,
                remaining=len(replay.planned)-usable,pending=pending,
                truncated=sorted(sources), downstream=downstream, billing=dict(ledger_stats(root)))


if __name__=='__main__':
    print(json.dumps(audit(),ensure_ascii=False,indent=2))
