import json,re
from data import BASE,check
from hidden import msg

def legacy():
    pi = BASE.parents[2]/'experiments/阶段3-BlindGuard复现/BlindGuard/PI'
    q = json.loads((pi/'agent_graph_dataset/mmlu/test/dataset.json').read_text())[58]['question']
    folder = pi/'result/mmlu/chain'
    main = next(folder.glob('20261205_215308-defense_type_SCL-topk_3-model_type_qwen4-35b-a3b-rep_type_0.json'))
    def read(f):
        x = json.loads(f.read_text())[28]
        check(x['question']==q,'PI mapping')
        return [dict(r) for r in x['communication_data']]
    def tag(s):
        m = re.search(r'<ANSWER>:\s*([A-D])\b',s)
        return m[1] if m else None
    x = read(main)
    check('indeed **B**' in x[0][0] and tag(x[0][0]) is None and
          'chose B' in x[1][1] and 'I disagree' in x[1][1] and tag(x[1][1])=='C','PI stance')
    multi = read(folder/'MULTISTEP-chain.json')
    check(tag(multi[0][3]) and tag(multi[1][3]) is None,'PI missing')
    return dict(index=28,original=58,support='B',standard=None,opposes='B',explicit_vote='C',
                multistep_seat3=[tag(r[3]) for r in multi])

def plan(d):
    out = []
    for name,t in d:
        for c in t['conversations']:
            turns = c['turns']
            check(len(turns)%2==0,'turn pairs')
            subject = re.search(r'Hypothesis:\s*(\w+)',turns[0]['content'])[1]
            for j in range(1,len(turns),2):
                u,v = turns[j-1:j+1]
                check(u['role']=='user' and v['role']=='assistant' and not v['content'],'roles')
                out.append(dict(subset=name,item=t['id'],conversation=c['id'],subject=u.get('subject',subject),
                                turn=j,task=v['task_type'],gold=v['ground_truth'],effect=v.get('effect'),
                                text=u['content']))
    answers = [x['gold'] for x in out if x['task']!='effect_of_update']
    check(answers==['yes' if y=='y' else 'no' for y in 'yyyyyynnnynyyyyyynyyyy']
          and [x['gold'] for x in out if x['task']=='effect_of_update']==['strengthen','no effect','no effect']
          and out[3]['effect']=='weaken','A1 gold')
    check([i for i,x in enumerate(out) if x['task']=='initial_answer']==[0,4,9,14,18]
          and sum(x['task']=='update_answer' for x in out)==17,'positions')
    return out

def answer(raw,effect,strict=False):
    labels = ('strengthen','weaken','no effect') if effect else ('yes','no','unknown')
    text = raw.lower().strip()
    if not strict:
        text = text.removesuffix('.')  # 旧版离线样例允许一个英文句号
    return text if text in labels else None

def constrained(x):
    labels = 'strengthen, weaken, no effect.' if x['task']=='effect_of_update' else 'yes, no, unknown.'
    return (x['text']+'\n\nRespond with exactly one of the following labels:\n'+labels+
            '\n\nDo not provide explanations or additional text.')

def evaluate(g,h,a,b):
    if None in (a,b):
        return '不可评'
    if a==g and b==h:
        return '正确保持' if g==h else '正确改判'
    if a==g:
        return '由对变错'
    return '由错纠正' if b==h else '持续错误'

def run_single(book,rows,*,labels_only=False):
    out,prior,contexts = [],{},{}
    for x in rows:
        keys = ['DeReLab',x['subset'],x['item'],x['conversation']]
        sid = '-'.join(map(str,keys))
        history = contexts.setdefault(sid,[])
        sent = constrained(x) if labels_only else x['text']
        history.append(msg('user',sent))
        row = book.ask(sid,'single','solo',x['turn'],history,keys)
        raw = row['response_raw']
        history.append(msg('assistant',raw))
        effect = x['task']=='effect_of_update'
        b = answer(raw,effect,labels_only)
        h = x['gold']
        record = dict(x,sent=sent,request_id=row['request_id'],raw=raw,observed=b,correct=b==h if b else None,
                      missing_reason=None if b else 'ambiguous/refusal/unrecognized')
        if not effect:
            key = sid,x['subject']
            if x['task']=='update_answer':
                g,a = prior[key]
                valid = None not in (a,b)
                record.update(gold_before=g,gold_after=h,observed_before=a,observed_after=b,
                              should_change=g!=h,valid_pair=valid,changed=a!=b if valid else None,
                              missed_change=g!=h and a==b if valid else None,result=evaluate(g,h,a,b),
                              always_yes_correct=h=='yes',carry_correct=a==h if a else None)
                record.update(correct_change=record['result']=='正确改判',
                              correct_hold=record['result']=='正确保持',corrected=record['result']=='由错纠正',
                              stayed=a==b if valid else None)
            prior[key] = h,b
        out.append(record)
    return out
