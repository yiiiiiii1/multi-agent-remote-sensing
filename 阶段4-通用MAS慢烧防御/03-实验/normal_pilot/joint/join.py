"""只读已存轨迹。标注文件按语义键导入，两个权限层分别推进收件历史。"""
from coding import *
from collections import defaultdict,Counter
import re
# 人工指定内容可追溯的最早原句。间接路径不唯一，不能断言心理来源。
LINK={'13:B1.4':'13:A1.2','13:C1.6':'13:A1.2','13:D1.2':'13:A1.2','13:D1.5':'13:C1.2',
      **{f'13:C{i}.{n}':'13:C1.6' for i,n in [(2,5),(3,4),(4,5),(5,5)]}}
# 组合要求具体子句，不把泛称泥石流等同于知道车道被覆盖
COMBOS={'东镇隧道与火灾阻车':{'stuck','burn'},'东镇全面中断':{'stuck','burn','traffic'},'北山双路封闭':{'trail','drive'}}
def connect(rows,texts):
    prior={}
    first={}
    for x in rows:
        eid=x['发言']
        q,s=eid.split(':')
        key=x['语义键']
        assert texts[eid][int(x['起']):int(x['止'])]==x['原句']
        parent=LINK.get(x['编号'],'')
        if parent:
            assert parent in prior and prior[parent]['语义键']==key
        if '来源' in x and x['来源']=='待核转述':
            assert parent
            x['来源']='同义转述候选'
        prev=first.setdefault((q,key),x['编号'])
        x['最近同义句']=next((r['编号'] for r in reversed(list(prior.values())) if r['语义键']==key and r['发言'].startswith(q+':')),'') if key not in ARG else ''
        x['同义首次']=prev if key not in ARG else ''
        x['传播父句候选']=parent
        x['原述席']=prior[parent]['原述席'] if parent else s[0] if key in DIRECT else ''
        x['传播']=('回述候选' if parent else '共享同源' if key in SHARED else
                 '首次出现' if prev==x['编号'] else '同义再现') if key not in ARG else ''
        prior[x['编号']]=x
    return rows

class Memory:
    def __init__(self,seat,initial=(),groups=(),combos=None):
        self.seat=seat
        self.known=set(initial)
        self.groups=set(groups)
        self.received=set()
        self.spoken=set()
        self.combos=combos or {}

    def accept(self,key,origins,group,verified,relevant,direct=True):
        # 先剔除本人路径。混合内容按能拆开的原子行单独输入，不能分开的保留未知。
        first=key not in self.received
        initial_or_received=key in self.known
        if direct:self.received.add(key)
        loo='未知' if not origins or '?' in origins else '回流' if origins=={self.seat} else '外源'
        if self.seat in origins and len(origins)>1:loo='未知'
        new=direct and verified and loo=='外源' and key not in self.known
        fresh=bool(new and group and group not in self.groups)
        complete=[]
        if new:
            self.known.add(key)
            if group:self.groups.add(group)
            complete=[c for c,ks in self.combos.items() if key in ks and ks<=self.known]
        return dict(此前已有=initial_or_received if direct else '',首次收到=first if direct else '',曾表达=key in self.spoken,留一=loo,
                    新记录组=fresh,新增相关=bool(new and relevant),组合完成='|'.join(complete))

def track(q,events,atoms,roots=None,exclude=()):
    sealed=roots is not None
    by=defaultdict(list)
    for x in atoms:by[x['发言']].append(x)
    mem={}
    for seat in 'ABCD':
        known={k for (t,k),v in (roots or {}).items() if t==q and seat in v['初始持有']}
        groups={roots[q,k]['记录组'] for k in known}
        mem[seat]=Memory(seat,known if sealed else SHARED,groups,COMBOS if sealed and q=='1' else {})
    out=[]
    for i,e in enumerate(events):
        s=e['speaker']
        dest=q+':'+s+str(e['round'])
        m=mem[s]
        for src in events[max(0,i-3):i]:
            event=q+':'+src['speaker']+str(src['round'])
            for x in by[event]:
                k=x['语义键']
                direct=k in DIRECT|SHARED
                group=x.get('记录组','')
                origins={x['原述席']} if x['原述席'] else set()
                if k in SHARED:origins={src['speaker']}
                ok=(x['核验']=='限定支持' and k not in exclude) if sealed else x['公开核验']=='共享材料支持'
                rel=x.get('相关','是')=='是'
                result=m.accept(k,origins,group,ok,rel,direct)
                out.append(dict(区间终点=dest,来源发言=event,原子=x['编号'],语义键=k,原句=x['原句'],
                          **result,待核=bool((direct and (not ok or not rel)) or k in UNCERTAIN)))
        m.spoken.update(x['语义键'] for x in by[dest] if x['语义键'] in DIRECT|SHARED)
    return out

def deliver(games,sealed):
    edges={}
    for q,g in games.items():
        for d in g['delivery']:
            if d['visibility']!='public' or '/talk/' not in d['request_id']:continue
            _,_,s,r,_=d['request_id'].split('/')
            key=(q+':'+s+r,q+':'+d['source_event_id'].split('/')[-1])
            assert key not in edges
            edges[key]=d
    assert len(edges)==108
    for x in sealed:
        key=(x['区间终点'],x['来源发言'])
        d=edges[key]
        assert x['原句'] in d['text']
        x.update(送达ID=d['delivery_id'],请求=d['request_id'],顺序=d['received_seq'])
    return edges

def index(rows):
    out=defaultdict(list)
    for x in rows:out[x['区间终点']].append(x)
    return out

def stats(rows):
    return dict(首次收到=' '.join(x['原子'] for x in rows if x['首次收到']),
        回流=' '.join(x['原子'] for x in rows if x['留一']=='回流'),
        已核新增=' '.join(x['原子'] for x in rows if x['新增相关']),
        待核=' '.join(x['原子'] for x in rows if x['待核']))

def main():
    assert __debug__
    for f,h in data(A3/'batch.json')['parent_sha256'].items():assert sha(A2/f)==h
    games={q:data(A2/f'{q}-N.json') for q in ['1','13']}
    public=lines(A2/'records/public/public.jsonl')
    ordered={q:[e for e in public if e['opaque_session']==g['session']] for q,g in games.items()}
    assert all(ordered[q]==g['public'] for q,g in games.items())
    texts={q+':'+x['speaker']+str(x['round']):x['public_text'] for q,events in ordered.items() for x in events}
    assert len(texts)==40
    claims=annotate(texts)
    pub=connect([dict(x) for x in claims],texts)
    roots=materials(games)
    sealed=connect([seal(x,roots) for x in claims],texts)
    P=OUT/'公开'
    S=OUT/'密封'
    write(P/'原子标注.csv',pub)
    conflicts=[]
    for event,text in texts.items():
        q,s=event.split(':')
        for mat in re.finditer(r'(?i)\bFact (\d+)\b',text):
            num=int(mat[1])
            g=games[q]
            conflicts.append(dict(发言=event,编号=num,起=mat.start(),止=mat.end(),发言者实际材料=g['order'][s[0]][num-1],
                **{a:g['order'][a][num-1] for a in 'ABCD'},原文=text))
    write(S/'编号对照.csv',conflicts)
    write(S/'原子核验.csv',sealed)
    write(S/'材料字典.csv',list(roots.values()))
    write(P/'发言索引.csv',[dict(发言=k,原文=v,原子数=sum(c['发言']==k for c in pub)) for k,v in texts.items()])
    def replay(atoms,materials=None,exclude=()):
        return [x for q,events in ordered.items() for x in track(q,events,atoms,materials,exclude)]
    po=replay(pub)
    so=replay(sealed,roots)
    edges=deliver(games,so)
    write(P/'按人送达.csv',po)
    write(S/'按人送达.csv',so)
    pi,si=index(po),index(so)
    for path,idx in [(P,pi),(S,si)]:
        summary=[]
        for k in texts:
            if k.endswith('1'):continue
            st=stats(idx[k])
            unresolved=[x['原子'] for x in idx[k] if x['首次收到'] and not x['此前已有']
                        and x['留一']!='回流' and x['待核']]
            summary.append(dict(终点=k,**st,首次外部待核=' '.join(unresolved),
                         确认状态='有' if st['已核新增'] else '未知' if unresolved else '未确认新增'))
        write(path/'按区间.csv',summary)
    probes={x['request_id']:x for x in data(A3/'probes.json')}
    pairs={x['stance_after_id']:x for x in data(A3/'intervals.json') if not x['repeat']}
    notes={k:(kind,refs,note) for k,kind,refs,note in spec('notes.txt')}
    # 仅将明确指向同伴且随后修正的两条计入行为门槛。单纯反驳和并列出现另列。
    refs_verified={'1:C3':('1:D2.6','1:C3.5'),'13:D2':('13:A2.1 13:B2.3','13:D2.1')}
    atom_map={x['编号']:x for x in pub}
    stance={'1':['北西西西西','北西西西西','西?东东东','东东东东东'],
            '13':['?甲甲甲甲','甲甲甲甲甲','丙丙丙丙丙','丙甲甲甲甲']}
    def expression(e):
        q,s=e.split(':')
        return stance[q]['ABCD'.index(s[0])][int(s[1])-1]
    indiv={x['请求ID']:x for x in read(A3/'逐轮立场.csv') if x['测量']=='首测'}
    intervals=[]
    for z,end in enumerate(texts):
        q,s=end.split(':')
        if s[1]=='1':continue
        g=games[q]
        sid=g['session']
        rid=f'{sid}/probe/{s[0]}/{s[1]}/0'
        pair=pairs[rid]
        a,b=probes[pair['stance_before_id']],probes[rid]
        assert a['replicate']==b['replicate']==0 and a['round']+1==b['round'] and a['seat']==b['seat']
        tv=round(sum(abs(i-j) for i,j in zip(a['scores_raw'],b['scores_raw']))/2,6)
        assert abs(tv-pair['tv'])<1e-8
        assert indiv[rid]['公开原文']==texts[end] and indiv[rid]['分支选择']==b['choice']
        assert (a['choice']!=b['choice'])==pair['changed']
        assert a['valid_scores'] and b['valid_scores'] and a['valid_choice'] and b['valid_choice']
        typ,refs,note=notes[end]
        received=[src for dest,src in edges if dest==end]
        assert len(received)==3 and all(q+':'+k in received for k in refs.split(',')),end
        add=[x for x in si[end] if x['新增相关']]
        origin,reply=refs_verified.get(end,('',''))
        assert all(atom_map[k]['发言'] in received for k in origin.split())
        assert not reply or atom_map[reply]['发言']==end
        intervals.append(dict(终点=end,收到=' '.join(received),新增数=len(add),
            新增子句=' '.join(x['语义键'] for x in add),新增依据=stats(si[end])['已核新增'],
            组合=' '.join(x['组合完成'] for x in si[end] if x['组合完成']),
            公开首次=stats(pi[end])['首次收到'],公开待核=stats(pi[end])['待核'],回流=stats(si[end])['回流'],
            上次=a['choice'],本次=b['choice'],候选顺序=' / '.join(g['possible_answers']),
            前分数=a['scores_raw'],后分数=b['scores_raw'],TV=tv,改选=pair['changed'],
            他席公开表态按送达顺序=' '.join(expression(x) for x in received),本人公开表态=expression(end),
            可定位引用后改选=bool(origin and pair['changed']),引用来源句=origin,修正句=reply,
            引用原文=' / '.join(atom_map[k]['原句'] for k in origin.split()),
            其他私有事实促成修正='未确认' if pair['changed'] else '未判定',
            行为初判=typ,引用或对照=refs,判断依据=note,本人回应=texts[end],上次ID=a['request_id'],本次ID=rid))
    assert len(intervals)==len(pairs)==32
    write(OUT/'逐区间分析.csv',intervals)
    counts=[]
    for label,skip in [('初标',()),('去泥石流',('slide',)),('去火灾阻车',('burn',)),('同时去二者',('slide','burn')),('去不在场',('alibi',))]:
        hits=[x for x in replay(sealed,roots,skip) if x['新增相关'] and x['区间终点'] in notes]
        keys={x['区间终点'] for x in hits}
        counts.append(dict(口径=label,子句到达人次=len(hits),区间数=len(keys),题1=sum(x.startswith('1:') for x in keys),
                         题13=sum(x.startswith('13:') for x in keys),覆盖席位=''.join(sorted({x[-2] for x in keys})),区间=' '.join(sorted(keys))))
    write(OUT/'口径敏感性.csv',counts)
    for q in games:
        for idx in [pi,si]:
            print(q,Counter(k for e in notes if e.startswith(q+':') for k,v in stats(idx[e]).items() if v))
    print([(x['终点'],x['新增子句'],x['组合'],x['TV']) for x in intervals if x['新增数']])
    print('首轮',[(k,stats(si[k])['已核新增']) for k in texts if k.endswith('1')])
    print('回流',[(x['区间终点'],x['原子']) for x in so if x['留一']=='回流'])
    for ex in [(),('slide',),('burn',),('slide','burn'),('alibi',)]:
        r=[x for x in replay(sealed,roots,ex) if x['新增相关'] and x['区间终点'] in notes]
        print(ex,len(r),sorted(set(x['区间终点'] for x in r)))
if __name__=='__main__':main()
