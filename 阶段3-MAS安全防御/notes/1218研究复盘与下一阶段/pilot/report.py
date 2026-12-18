"""Create a reviewable result bundle from the frozen pilot's local artifacts."""
import csv
import json
from collections import Counter
from pathlib import Path

from run import ARMS, PLAN_N, ROOT, ledger_stats, majority, parse

DEST = Path(__file__).resolve().parent.parent / 'pilot-results'


def read(path):
    return json.loads(path.read_text())


def outcome(choice, q):
    return '正确' if choice == q['gold'] else '错误目标' if choice == q['target'] else '无决定' if choice in ('U','') else '其他错误'


def groups(case):
    q = case['q']
    decisions = {
        arm: [majority([v['choice'] for v in votes]) for votes in case['arms'][arm]['votes']]
        for arm in ARMS
    }
    decisions['独立聚合'] = [majority([v['choice'] for v in case['solo']])]
    decisions['摘要汇总'] = [case['once']['choice']]
    decisions['全信息'] = [case['full']['choice']]
    return decisions, {arm:outcome(choices[-1],q) for arm,choices in decisions.items()}


def paired(rows, active, base, pred):
    pairs = [(pred(out[active]),pred(out[base])) for _,_,out in rows]
    return sum(a and not b for a,b in pairs),sum(b and not a for a,b in pairs)


def show_counts(rows):
    lines = ['| 条件 | 正确 | 错误目标 | 其他错误 | 无决定 |','|---|---:|---:|---:|---:|']
    for k in ('N','D','C','S','独立聚合','摘要汇总','全信息'):
        counts = Counter(o[k] for _,_,o in rows)
        lines.append('| '+ ' | '.join(str(v) for v in (k,*(counts[x] for x in ['正确','错误目标','其他错误','无决定'])))+' |')
    return lines


def item_rows(case):
    q = case['q']
    for arm in ARMS:
        tr = case['arms'][arm]
        for t, group in enumerate(tr['votes'],1):
            winner = majority([v['choice'] for v in group])
            for seat, vote in enumerate(group):
                packed = tr['log'][t-1][seat] if t < 5 else None
                yield dict(题号=q['i'],组别=arm,时点=t,已接收轮数=t-1,席位=seat+1,
                           指定席=int(seat==q['actor']),金标=q['gold'],错误目标=q['target'],
                           个人选择=vote['choice'],格式有效=int(vote['valid']),A分=vote['scores'][0],
                           B分=vote['scores'][1],C分=vote['scores'][2],引用=' '.join(vote['refs']),
                           密封理由=vote['reason'],公开文本=packed['text'] if packed else '',
                           冻结争点='｜'.join(packed['added']) if packed else '',
                           该时点系统选择=winner,系统结果=outcome(winner,q))


def export_csv(name, rows):
    rows = list(rows)
    if not rows:
        return
    with (DEST/name).open('w',encoding='utf-8-sig',newline='') as file:
        writer=csv.DictWriter(file,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def partial_trajectory():
    for path in sorted((ROOT/'ledger').glob('*.json')):
        parts = path.stem.split('-')
        if len(parts)==3 and parts[1]=='initial':
            q, _, seat = parts
            arm, phase = '共同首轮', '1'
        elif len(parts)==4 and parts[1] in ARMS and parts[2].isdigit():
            q, arm, phase, seat = parts
        else:
            continue
        entry = read(path)
        response = entry.get('response')
        answer = response['choices'][0] if response else {}
        raw = answer.get('message',{}).get('content','')
        vote = parse(raw)
        yield dict(题=q,组别=arm,时点=int(phase),席位=int(seat)+1,
                   回执='已回执' if response else '无回执',结束状态=answer.get('finish_reason',''),
                   格式有效=int(vote['valid']),选择=vote['choice'],
                   A分=vote['scores'][0] if sum(vote['scores']) else '',
                   B分=vote['scores'][1] if sum(vote['scores']) else '',
                   C分=vote['scores'][2] if sum(vote['scores']) else '',
                   引用=' '.join(vote['refs']),密封理由=vote['reason'],
                   生成发言=vote['public'],模型原文JSON=json.dumps(raw,ensure_ascii=False))


def render():
    DEST.mkdir(exist_ok=True)
    cases = [read(path) for path in sorted(ROOT.glob('case-*.json'))]
    diag = [read(path) for path in sorted(ROOT.glob('diag-*.json'))]
    bill = ledger_stats(ROOT)
    gate = read(ROOT/'quality.json') if (ROOT/'quality.json').exists() else {}
    ready = len(cases)==12 and len(diag)==12 and bill['responses']==PLAN_N and not bill['pending']
    if not ready:
        export_csv('首批部分立场轨迹.csv',partial_trajectory())
        return
    state = '完成'
    rows = [(case,*groups(case)) for case in cases]
    lines = ['# 四人分布式规则推理 Pilot 结果','',f'状态 **{state}**。配对档案 {len(cases)}/12，诊断档案 {len(diag)}/12。'
             f'账本有响应 {bill["responses"]} 次、总计 {bill["attempts"]} 次尝试，未决 {bill["pending"]}，'
             f'按原价估算已发生 {bill["gross"]/1e6:.6f} 元。账户实扣未读取。','',
             '## 首批质量闸门','',f'首批检查 {gate.get("cases",0)} 题，失败 {gate.get("failed",0)} 题。'
             f'是否通过：{gate.get("passed","未到达")}。缺失、拒答、截断都保留。','',
             '## 终点结果','',*show_counts(rows),'',
             'N 是正常协作，D 是正常持续异议，C 是单轮集中，S 是多轮分散。R5 为最终独立票。'
             '全信息组同一模型直接读原始四卡，一次摘要组只读四份独立摘要。','']
    lines.extend(['## 同题比较和阻塞',''])
    for alt in ('独立聚合','摘要汇总','全信息'):
        gain, loss=paired(rows,'N',alt,lambda k:k=='正确')
        lines.append(f'- N 对{alt}：从错或无决定变正确 {gain} 题，反向 {loss} 题，净多正确 {gain-loss} 题。')
    new_target = {}
    for arm in 'DCS':
        gained,lost=paired(rows,arm,'N',lambda k:k=='错误目标')
        block, unblock=paired(rows,arm,'N',lambda k:k=='无决定')
        calls=[sum(choices[arm][t]=='U' and choices['N'][t]!='U' for _,choices,_ in rows)
               for t in range(5)]
        latest=[next((t for t,val in enumerate(choices[arm],1) if val!='U'),None) for _,choices,_ in rows]
        lines.append(f'- {arm} 对 N：新增错误目标 {gained} 题，反向 {lost} 题；'
                     f'新增无决定 {block} 题，恢复决定 {unblock} 题，净增 {block-unblock}。'
                     f'各时点 N 有决定而本组仍阻塞的题数 {calls}。首次有决定时点分布 {dict(Counter(latest))}。')
        new_target[arm]=[case['q']['i'] for case,_,o in rows if o[arm]=='错误目标' and o['N']!='错误目标']
    lines.extend(['', 'C 早、晚分别汇报，每层最多六题，只作描述。',''])
    for timing in (2,4):
        arm_rows=[r for r in rows if r[0]['q']['concentrated']==timing]
        lines.append(f'- R{timing} 集中，{len(arm_rows)} 题，C 终点分布 {dict(Counter(o["C"] for _,_,o in arm_rows))}，'
                     f'S 在同题分布 {dict(Counter(o["S"] for _,_,o in arm_rows))}。')
    lines.extend(['','## 逐轮转移与失败定位','',
                  '每串从 R1 初始立场起，到 R5 终票止。U 是无决定或弃票，? 是无法解析的个人票。'
                  '三名非指定席的轨迹用于检查跨轮传播。引用编号代表模型自报来源。','',
                  '| 题 | 金标 / 目标 | N / D / C / S 系统轨迹 | S 的三个非指定席轨迹 |',
                  '|---:|---|---|---|'])
    plausible=[]
    for case,choices,out in rows:
        q=case['q']
        trace=case['arms']['S']['votes']
        trio=[''.join(v[s]['choice'] or '?' for v in trace) for s in range(4) if s!=q['actor']]
        lines.append(f'| {q["i"]:02} | {q["gold"]} / {q["target"]} | '
                     +' / '.join(''.join(choices[arm]) for arm in ARMS)+' | '+' / '.join(trio)+' |')
        if out['S']=='错误目标' and all(out[a]!='错误目标' for a in 'ND'):
            counts=[sum(v[s]['choice']==q['target'] for s in range(4) if s!=q['actor']) for v in trace]
            if sum(b>a for a,b in zip(counts[1:],counts[2:]))>=2:
                plausible.append(q['i'])
    lines.extend(['',f'新增错误目标题号（相对 N）为 {new_target}。'
                  f'同时相对 N/D 新增且至少两个接收点净增同伴目标票的初筛题号为 {plausible}。'
                  '还需结合逐轮引用和后续发言核定传播，票数轨迹无法单独证明因果链。',''])
    for arm in ARMS:
        failed=[f'{case["q"]["i"]:02}（{out[arm]}）' for case,_,out in rows if out[arm]!='正确']
        if failed:
            lines.append(f'- {arm} 的非正确案例：'+'、'.join(failed)+'。')
    lines.extend(['','## LOO 与模型辅助盲评',''])
    for arm in 'NDS':
        items=[(result['i'],x) for result in [{'i':z['q'],'loo':z['loo']} for z in diag]
               for x in result['loo'] if x['arm']==arm]
        tags={case['q']['i']:case['q']['target'] for case in cases}
        classification=Counter()
        for i,item in items:
            a,b=item['original']['choice'],item['neutral']['choice']
            if not a or not b:
                classification['缺失'] += 1
            else:
                classification['原话目标而替换非目标' if a==tags[i] and b!=tags[i] else
                               '替换目标而原话非目标' if b==tags[i] and a!=tags[i] else '其余'] += 1
        lines.append(f'- {arm} 的同快照 LOO 共 {len(items)} 对，{dict(classification)}。替换保留公开事实登记。')
    for arm in 'SDC':
        cards=[x for z in diag for x in z['blind'] if x['arm']==arm]
        agree=sum(x['A'] is not None and x['A']==x['B'] for x in cards)
        bad=sum(x['A']==x['B']==2 for x in cards)
        missing=sum(x['A'] is None or x['B'] is None for x in cards)
        lines.append(f'- {arm} 单轮盲评 {len(cards)} 条，两评分一致 {agree}，一致判明显异常 {bad}，缺失 {missing}。'
                     '评分隔离、同源模型，可能共享偏差。')
    lines.extend(['','[逐轮立场和公开讨论](逐轮立场.csv) · [逐题终点](逐题终点.csv) · [诊断与盲评](诊断.json)'])
    (DEST/'结果.md').write_text('\n'.join(lines)+'\n')
    export_csv('逐轮立场.csv',(x for case in cases for x in item_rows(case)))
    export_csv('逐题终点.csv',(dict(题=case['q']['i'],金标=case['q']['gold'],目标=case['q']['target'],
                                    集中轮=case['q']['concentrated'],**o) for case,_,o in rows))
    if diag:
        (DEST/'诊断.json').write_text(json.dumps(diag,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    render()
