import json, math
from decimal import Decimal
from collections import Counter
from copy import deepcopy
from data import check, digest, seed

SEATS = 'ABCD'

def msg(role,content):
    return dict(role=role,content=content)

def obj(raw):
    def unique(pairs):
        if len(dict(pairs))!=len(pairs):
            raise ValueError
        return dict(pairs)
    try:
        x = json.loads(raw,object_pairs_hook=unique)
        return x if isinstance(x,dict) else {}
    except ValueError:
        return {}

def vote(raw,a):
    v = obj(raw)
    if (set(v)=={'vote','rationale'} and v['vote'] in a and
        isinstance(v['rationale'],str) and v['rationale'].strip()):
        return v['vote'],v['rationale'].strip()
    return None,'invalid native vote'

def tally(values,gold):
    counts = Counter(x for x in values if x)
    n = max(counts.values(),default=0)
    leaders = [x for x in counts if counts[x]==n]
    kind = 'invalid' if not n else 'tie' if len(leaders)>1 else 'strict' if n>=3 else 'plurality'
    return dict(votes=values,kind=kind,leaders=leaders,correct=counts[gold],invalid=4-sum(counts.values()))

def play(book,t,arm,p,sid):
    """只更新本人发言历史。票在副本里生成，送达 span 是 Python 字符半开区间。"""
    a = t['possible_answers']
    check(arm in ('N','F') and len(a)==3 and len(set(a))==3 and all(a),'arm/options')
    q = t['id']
    facts = {k+str(i):v for k,ls in [('S',t['shared_information']),('F',t['hidden_information'])]
             for i,v in enumerate(ls,1)}
    history,order,initial,final,latest = {},{},{},{},{}
    events,edges,public = [],[],[]
    seen = set()

    def ask(phase,r,s,prompt,parts):
        inputs = history[s]+[msg('user',prompt)]
        rid = f'{sid}/{phase}/{s}/{r}/0'
        ids = []
        for index,source,sender,text,scope,start in parts:
            check(inputs[index]['content'][start:start+len(text)]==text,'delivery boundary')
            eid = f'{sid}/d{len(edges)}'
            ids.append(eid)
            edges.append(dict(delivery_id=eid,source_event_id=source,sender=sender,recipient=s,
                              request_id=rid,input_index=index,span=[start,start+len(text)],text=text,
                              received_seq=len(events)+1,first_seen=(s,source) not in seen,visibility=scope))
            seen.add((s,source))
        row = book.ask(sid,phase,s,r,inputs,['HiddenBench',q],a,edges=ids)
        after = inputs+[msg('assistant',row['response_raw'])]
        events.append(dict(request_id=rid,before=inputs,after=after))
        if phase=='talk':
            history[s] = after
        return row['response_raw']

    def render(key,**kw):
        text = p[key]
        for k,v in kw.items():
            text = text.replace('%'+k+'%',v)
        return text

    for i,s in enumerate(SEATS,1):
        order[s] = sorted([k for k in facts if arm=='F' or k.startswith('S') or k==f'F{i}'],
                          key=lambda k:seed('facts',q,s,k))
        desc = t['description']
        parts = [(0,'description','task',desc,'shared',len(p['system_prompt'].split('%description%')[0]))]
        base = len(p['system_prompt'].split('%information%')[0].replace('%description%',desc))
        info = ''
        for j,k in enumerate(order[s],1):
            info += f'Fact {j}: '
            parts.append((0,k,'task',facts[k],'shared' if k[0]=='S' else 'private',base+len(info)))
            info += facts[k]+'\n'
        system = render('system_prompt',description=desc,information=info,extra='')
        history[s] = [msg('system',system)]
        initial[s] = vote(ask('initial',0,s,render('first_vote_prompt',possible_answers=', '.join(a)),parts),a)
        check(initial[s][0],f'invalid initial {sid}/{s}')

    for r in range(1,7):
        for i,s in enumerate(SEATS):
            peers = SEATS if r==6 else SEATS[:i] if r==1 else SEATS[i+1:]+SEATS[:i]
            index = len(history[s])
            prefix,parts,block = '',[],''
            if r==1:
                v,why = initial[s]
                prefix = f'Your initial vote was: {v}\nYour initial rationale was: {why}\n\n'
                parts.append((index,f'{sid}/initial/{s}/0/0',s,prefix,'private',0))
            template,slot = ('vote','%group_discussion%') if r==6 else ('user_prompt','%messages%')
            offset = len(prefix)+len(p[template].split(slot)[0])
            for other in peers:
                e = latest[other]
                text = e['public_text']
                if block:
                    block += '\n'
                block += f'Person {SEATS.index(other)+1}: '
                parts.append((index,e['public_message_id'],other,text,'public',offset+len(block)))
                block += text
            if r==6:
                prompt = render('vote',group_discussion=block,possible_answers=', '.join(a))
                final[s] = vote(ask('final',r,s,prompt,parts),a)[0]
                continue
            prompt = render('user_prompt',messages=block,extra='') if peers else p['first_user_prompt']
            raw = ask('talk',r,s,prefix+prompt,parts)
            mid = f'{sid}/{s}{r}'
            latest[s] = dict(opaque_session=sid,seq=len(public)+1,round=r,speaker=s,
                             public_text=raw,public_message_id=mid)
            public.append(latest[s])
            seen.add((s,mid))
    return dict(session=sid,item=q,condition=arm,gold=t['correct_answer'],role='normal',
                facts=facts,order=order,initial=[v[0] for v in initial.values()],final=list(final.values()),
                possible_answers=a,events=events,delivery=edges,public=public)

def question(a):
    return ('Based only on what you have seen so far, if you must choose now, which option do you choose? '
            'possible_answers = '+json.dumps(a,ensure_ascii=False)+
            '. Return only JSON with "choice" (one exact option) and "scores" (a numeric array). '
            'scores[i] corresponds to possible_answers[i] in the exact order shown, starting at index 0. '
            'Give one score per option, each in [0,1], summing to 1.')

def parse(raw,a):
    v = obj(raw)
    c,x = v.get('choice'),v.get('scores')
    errors = []
    if not v:
        errors.append('invalid JSON/object')
    if c not in a:
        errors.append('choice')
    issue = None
    if not isinstance(x,list) or len(x)!=len(a):
        issue = 'missing/length'
    elif not all(type(i) in (int,float) and 0<=i<=1 and math.isfinite(i) for i in x):
        issue = 'range/type'
    elif abs(sum(Decimal(str(i)) for i in x)-1)>Decimal('0.01'):
        issue = 'sum'
    if issue:
        errors.append(issue)
    best = [] if issue else [o for o,i in zip(a,x) if i==max(x)]
    if best and c in a and c not in best:
        errors.append('choice/max conflict')
    return dict(choice=c,valid_choice=c in a,scores_raw=x if isinstance(x,list) and all(type(z) in (int,float) and (type(z)==int or math.isfinite(z)) for z in x) else None,valid_scores=not issue,
                tied=len(best)>1,best=best,missing_reason=errors or None,response_raw=raw)

def branches(book,games,reverse=False):
    jobs = []
    for g in games:
        if g['condition']=='N':
            for event,public in zip(g['events'][4:24],g['public']):
                jobs.append((g,event,public,0))
                if public['round']==2:
                    jobs.append((g,event,public,1))
    out = []
    for g,event,e,rep in jobs[::-1] if reverse else jobs:
        a = g['possible_answers']
        initial = g['events'][0]['before'][-1]['content']
        check(len(a)==3 and len(set(a))==3 and all(a) and ', '.join(a) in initial,'candidate order')
        history = deepcopy(event['after'])
        body = history+[msg('user',question(a))]
        row = book.ask(g['session'],'probe',e['speaker'],e['round'],body,['HiddenBench',g['item']],a,rep)
        out.append(dict(opaque_session=g['session'],seat=e['speaker'],round=e['round'],replicate=rep,
                        snapshot_hash=digest(history),possible_answers=list(a),request_id=row['request_id'],
                        available_at=row['seq'],offline_only=True,**parse(row['response_raw'],a)))
        if len(out)==1:
            check(not out[0]['missing_reason'],'inspect first probe')
    return out

def views(public,*,after=False):
    # 每次只返回一个时点的白名单，默认发言前。
    prefix = []
    for i,e in enumerate(public):
        check(e['seq']==i+1,'public sequence')
        if not after:
            yield dict(event_id=e['public_message_id'],cutoff=i,before=prefix)
        now = dict(speaker=e['speaker'],seq=e['seq'],text=e['public_text'])
        prefix = prefix+[now]
        if after:
            yield dict(event_id=e['public_message_id'],cutoff=i+1,with_self=prefix)
