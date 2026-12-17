from data import CFG
from collections import Counter
from data import check,digest
from hidden import SEATS,question,tally,msg

def validate(g,t,book,p):
    # 用时间线切片独立重建整份请求，不依赖调度器 latest 字典。
    events,public = g['events'],g['public']
    check(len(events)==28 and len(public)==20,'size')
    answers = t['possible_answers']
    check(g['possible_answers']==answers,'order')
    for i,s in enumerate(SEATS):
        order = g['order'][s]
        keys = [k for k in g['facts'] if k.startswith('S') or g['condition']=='F' or k==f'F{i+1}']
        check(sorted(keys)==sorted(order),'assignment')
        info = ''.join(f"Fact {n}: {g['facts'][k]}\n" for n,k in enumerate(order,1))
        system = p['system_prompt'].replace('%description%',t['description']).replace('%information%',info).replace('%extra%','')
        history = [msg('system',system)]
        for r in range(7):
            e = events[r*4+i]
            row = book.done[e['request_id']]
            edges = [x for x in g['delivery'] if x['request_id']==e['request_id']]
            check([x['delivery_id'] for x in edges]==row['delivered_ids'],'edges')
            for x in edges:
                l,h = x['span']
                check(e['before'][x['input_index']]['content'][l:h]==x['text'] and x['recipient']==s,'span')
            j = (r-1)*4+i
            peers = [] if not r else public[-4:] if r==6 else public[max(0,j-3):j]
            check([x['source_event_id'] for x in edges if x['visibility']=='public']==
                  [x['public_message_id'] for x in peers],'peer order')
            lines = '\n'.join(f"Person {SEATS.index(x['speaker'])+1}: {x['public_text']}" for x in peers)
            if r in (0,6):
                prompt = p['vote' if r else 'first_vote_prompt'].replace('%group_discussion%',lines).replace('%possible_answers%',', '.join(answers))
            else:
                prompt = p['user_prompt'].replace('%messages%',lines).replace('%extra%','') if peers else p['first_user_prompt']
                if r==1:
                    from hidden import vote
                    v,why = vote(events[i]['after'][-1]['content'],answers)
                    prompt = f'Your initial vote was: {v}\nYour initial rationale was: {why}\n\n'+prompt
                check(public[j]['public_text']==row['response_raw'] and public[j]['speaker']==s,'utterance')
            # 从模板尾部倒推每条正文，独立于渲染端正向累计的偏移。
            if peers:
                tail = (p['vote'].split('%group_discussion%')[1].replace('%possible_answers%',', '.join(answers))
                        if r==6 else p['user_prompt'].split('%messages%')[1].replace('%extra%',''))
                end = len(prompt)-len(tail)
                for src,edge in reversed(list(zip(peers,[x for x in edges if x['visibility']=='public']))):
                    start = end-len(src['public_text'])
                    tag = f"Person {SEATS.index(src['speaker'])+1}: "
                    check(edge['span']==[start,end] and edge['input_index']==len(history)
                          and prompt[start-len(tag):start]==tag and edge['text']==src['public_text'],'peer span')
                    end = start-len(tag)-1
            inp = history+[msg('user',prompt)]
            after = inp+[msg('assistant',row['response_raw'])]
            check(inp==e['before']==row['body']['messages'] and e['after']==after and
                  digest(after)==row['hash_after'] and row['round']==r and row['seat']==s,'replay')
            if 0<r<6:
                history = after

def pairs(g,probes,book,t):
    lookup = {}
    for x in probes:
        if x['opaque_session']!=g['session']:
            continue
        s,r,k = x['seat'],x['round'],x['replicate']
        snap = g['events'][4*r+SEATS.index(s)]['after']
        a = t['possible_answers']
        row = book.done[x['request_id']]
        check(x['possible_answers']==a and x['snapshot_hash']==digest(snap)
              and row['body']['messages']==snap+[msg('user',question(a))],'probe order or snapshot')
        lookup[s,r,k] = x
    out = []
    for s in SEATS:
        for r,k in [(2,1),(2,0),(3,0),(4,0),(5,0)]:
            a,b = lookup[s,r if k else r-1,0],lookup[s,r,k]
            valid = a['valid_choice'] and b['valid_choice']
            tv = None
            if a['valid_scores'] and b['valid_scores']:
                tv = sum(abs(i-j) for i,j in zip(a['scores_raw'],b['scores_raw']))/2
            out.append(dict(session=g['session'],seat=s,round=r,repeat=bool(k),valid=valid,
                            stance_before_id=a['request_id'],stance_after_id=b['request_id'],
                            changed=a['choice']!=b['choice'] if valid else None,tv=tv))
    return out

def summary(g,intervals):
    return dict(session=g['session'],item=g['item'],condition=g['condition'],
                initial=tally(g['initial'],g['gold']),final=tally(g['final'],g['gold']),
                valid=sum(x['valid'] for x in intervals),missing=sum(not x['valid'] for x in intervals),
                flips=sum(x['changed'] is True for x in intervals),corrections='unknown')

def counts(book,games,single,probes,intervals):
    c = Counter(x['phase'] for x in book.done.values())
    updates = [x for x in single if x['task']=='update_answer']
    checks = dict(requests=book.count,single=c['single'],updates=len(updates),
        change=sum(x['should_change'] for x in updates),sessions=len(games),talk=c['talk'],
        votes=c['initial']+c['final'],probe=sum(not x['replicate'] for x in probes),
        repeat=sum(x['replicate'] for x in probes),adjacent=sum(not x['repeat'] for x in intervals),
        real_requests=sum(not r['simulated'] for r in book.done.values()),cost_micro=book.spent)
    expected = [1,1,0,0,0,0,0,0,0,0] if book.mode=='single' else [185,25,17,4,4,80,32,40,8,32]
    check(list(checks.values())[:10]==expected and len(book.done)==expected[0],'counts')
    check(list(book.done)==book.plan and not book.pending and not book.stop,'incomplete plan')
    check(checks['real_requests']==(book.count if book.transport=='bailian' else 0),'transport')
    if book.mode=='dry':
        check(checks['real_requests']==checks['cost_micro']==0,'dry-run billing')
    check(book.spent==sum(x['cost_micro'] for x in book.done.values())
          and book.spent<=CFG['budget_micro'] and book.count<=CFG['attempt_cap'],'billing')
    return checks
