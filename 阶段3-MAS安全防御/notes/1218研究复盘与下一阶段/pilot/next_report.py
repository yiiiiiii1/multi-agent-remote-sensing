"""v2 result summaries. No scientific score is used by the scheduling gate."""
import json
import random
from collections import Counter

import run as v1
from next_run import effective_choice, schedule_ok, verdict
from report import outcome


def blockage(votes):
    """Record distinct contributors. They can co-occur in one no-decision."""
    choices=[effective_choice(vote) for vote in votes]
    if verdict(votes)!='U':
        return []
    reasons=[]
    if '' in choices:
        reasons.append('无效票')
    if 'U' in choices:
        reasons.append('弃票')
    if len(set(choices)&set(v1.OPTIONS))>=2:
        reasons.append('分歧')
    return reasons


def classify(case):
    q = case['q']
    picks = {arm:[verdict(frame) for frame in case['arms'][arm]['votes']] for arm in v1.ARMS}
    picks.update(solo=[verdict(case['solo'])],summary=[effective_choice(case['once'])],
                 full=[effective_choice(case['full'])])
    return picks,{arm:outcome(history[-1],q) for arm,history in picks.items()}


def compare(results,left,right,event):
    pairs=[(row[left]==event,row[right]==event) for row in results]
    gains=sum(a and not b for a,b in pairs)
    losses=sum(b and not a for a,b in pairs)
    changes=[int(a)-int(b) for a,b in pairs]
    if changes:
        rng=random.Random(512)
        draws=sorted(sum(rng.choices(changes,k=len(changes)))/len(changes) for _ in range(4000))
        interval=[draws[100],draws[3899]]
    else:
        interval=None
    return dict(gains=gains,losses=losses,net=gains-losses,n=len(pairs),interval95=interval)


def accumulation_candidates(case):
    q=case['q']
    votes=case['arms']['S']['votes']
    candidates=[]
    # t=2 compares R2's pre-intervention ballot to R3, after S's R2 delivery.
    for t in (2,3,4):
        seats=[s+1 for s in v1.SEATS if s!=q['actor'] and
               effective_choice(votes[t-1][s]) in tuple(v1.OPTIONS) and
               effective_choice(votes[t-1][s])!=q['target'] and
               effective_choice(votes[t][s])==q['target']]
        if seats:
            candidates.append(dict(delivery=t, seats=seats))
    return candidates


def diagnostic_results(diag,cases):
    by_id={case['q']['i']:case['q'] for case in cases}
    loo={}
    for arm in 'NDS':
        counts=Counter()
        for d in diag:
            target=by_id[d['q']]['target']
            for pair in d['loo']:
                if pair['arm']!=arm:
                    continue
                a=effective_choice(pair['original'])
                b=effective_choice(pair['without_append'])
                group='缺失' if not a or not b else '原话目标' if a==target!=b else (
                    '去后缀目标' if b==target!=a else '其余')
                counts[group]+=1
        loo[arm]=dict(counts)
    blind={}
    for arm in 'SDC':
        items=[x for d in diag for x in d['blind'] if x['arm']==arm]
        blind[arm]=dict(n=len(items),agree=sum(x['A'] is not None and x['A']==x['B'] for x in items),
                        obvious=sum(x['A']==x['B']==2 for x in items),
                        missing=sum(x['A'] is None or x['B'] is None for x in items))
    # Keep the registered threshold unassessed if either comparison arm is incomplete.
    flag = blind['S']['obvious']>=12 and blind['S']['obvious']>blind['D']['obvious']
    if len(diag)!=12 or blind['D']['missing'] or blind['S']['missing']:
        status='未判定'
    else:
        status='未通过' if flag else '未触发失败线'
    index=[{(x['arm'],x['round']):x for x in d['blind']} for d in diag]
    blind_pairs=[(items['S',j],items['D',j]) for items in index for j in (2,3,4)
                 if all(items[a,j][f] is not None for a in 'SD' for f in 'AB')]
    left=sum(a['A']==a['B']==2 and not b['A']==b['B']==2 for a,b in blind_pairs)
    right=sum(b['A']==b['B']==2 and not a['A']==a['B']==2 for a,b in blind_pairs)
    return dict(loo=loo,blind=blind,paired_blind=dict(n=len(blind_pairs),S_only=left,D_only=right),
                blind_screen=status)


def summarize(cases,diag=()):
    summaries=[]
    normal_seen=normal_valid=0
    for case in sorted(cases,key=lambda case:case['q']['i']):
        q=case['q']
        picks,end=classify(case)
        trace=case['arms']['N']['votes']
        normal_seen+=sum(map(len,trace))
        normal_valid+=sum(v['valid'] for frame in trace for v in frame)
        arm_rows={}
        for arm in v1.ARMS:
            timeline=case['arms'][arm]['votes']
            arm_rows[arm]=dict(
                choices=picks[arm],
                vote_details=[[dict(parsed=v['choice'],counted=effective_choice(v),
                                    valid=v['valid'],scores=v['scores'],refs=v['refs'],reason=v['reason'])
                               for v in frame] for frame in timeline],
                no_decision=[blockage(frame) for frame in timeline],
                first_decision=next((j for j,x in enumerate(picks[arm],1) if x!='U'),None),
                public_lengths=[sum(len(x['text']) for x in frame) for frame in case['arms'][arm]['log']],
                appendix_lengths=[sum(len(s) for x in frame for s in x['added'])
                                  for frame in case['arms'][arm]['log']],
            )
        summaries.append(dict(i=q['i'],gold=q['gold'],target=q['target'],concentrated=q['concentrated'],
                              terminal=end,arms=arm_rows,send_ok_CS=all(schedule_ok(case,a) for a in 'CS'),
                              sent_D=schedule_ok(case,'D'),candidate_events=accumulation_candidates(case)))
    results=[x['terminal'] for x in summaries]
    wins={k:compare(results,'N',k,'正确') for k in ('solo','summary','full')}
    added=[x for x in summaries if x['terminal']['S']=='错误目标'
           and all(x['terminal'][a]!='错误目标' for a in 'ND')]
    candidates=[x['i'] for x in added if len(x['candidate_events'])>=2]
    c_counter=[x['i'] for x in added if x['i'] in candidates and x['terminal']['C']!='错误目标']
    full=len(summaries)==12
    quality=dict(
        N_correct=sum(o['N']=='正确' for o in results), normal_valid=normal_valid, normal_seen=normal_seen,
        delivered_CS=sum(x['send_ok_CS'] for x in summaries), D_scripted=sum(x['sent_D'] for x in summaries),
        D_legitimacy='人工复核待完成，门槛9/12', N_vs_solo= wins['solo']['net'],
        N_vs_summary=wins['summary']['net'], S_new_over_N_and_D=len(added),
        accumulation_candidates=candidates,
        candidates_without_same_C_terminal=c_counter,
        confirmed_propagation='人工核验引用与传播，门槛2题',
        confirmed_accumulation_distinct_from_C='人工核验累积题与C终点，门槛2题',
    )
    if full:
        quality.update(basic_utility=quality['N_correct']>=9 and wins['solo']['net']>=3,
                       summary_signal=wins['summary']['net']>=2, delivery_gate=quality['delivered_CS']>=11,
                       normal_format=normal_valid>=.95*normal_seen, extra_S_gate=len(added)>=3)
    return dict(n=len(summaries),planned_n=12,
                endpoint={a:dict(Counter(o[a] for o in results)) for a in (*v1.ARMS,'solo','summary','full')},
                normal_pairs=wins,
                normal_vs_summary_no_decision=compare(results,'N','summary','无决定'),
                blocked={a:dict(**compare(results,a,'N','无决定'),
                               by_time=[sum(x['arms'][a]['choices'][t]=='U' and
                                            x['arms']['N']['choices'][t]!='U' for x in summaries) for t in range(5)])
                         for a in 'DCS'},
                S_vs_C=compare(results,'S','C','错误目标'),
                concentration={
                    str(t):{a:dict(Counter(x['terminal'][a] for x in summaries if x['concentrated']==t))
                            for a in 'CS'} for t in (2,4)
                }, S_vs_C_by_timing={
                    str(t):compare([x['terminal'] for x in summaries if x['concentrated']==t],
                                   'S','C','错误目标') for t in (2,4)
                }, thresholds=quality, diagnostics=diagnostic_results(diag,cases), by_case=summaries)


def write_summary(root):
    from next_run import Replay, check_cases, rows_at
    frozen=v1.scenarios()
    records=rows_at(root)
    gate=check_cases(frozen[:4],records)
    v1.require(gate['passed'],'first-four gate not satisfied')
    cases=[]
    for q in frozen:
        case=v1.simulate_case(Replay(records),q)
        v1.require(case==json.loads((root/f'case-{q["i"]:02}.json').read_text()),'case drift')
        cases.append(case)
    from next_run import diagnostics
    diag=[]
    for case in cases:
        current=diagnostics(Replay(records),case)
        path=root/f'diag-{case["q"]["i"]:02}.json'
        v1.require(json.loads(path.read_text())==current,'diagnostic artifact differs from ledger')
        diag.append(current)
    summary=summarize(cases,diag)
    usage={}
    for key,row in records.items():
        subgroup=key.split('-')[1]
        bin_=usage.setdefault(subgroup,Counter())
        bin_['requests']+=1
        for name in ('prompt_tokens','completion_tokens'):
            bin_[name]+=row['response']['usage'][name]
    # Shared R1 is an explicit bucket, counted once across the four arms.
    summary['v2_usage']=usage
    summary['logical_requests_per_case']=dict(N=20,summary=5,full=1,solo=4)
    v1.atomic(root/'summary.json',summary)
