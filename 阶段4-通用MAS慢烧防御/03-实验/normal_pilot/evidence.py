"""公开标注只依赖公开文本。密封复核在独立副本中匹配材料。"""
from data import check,digest
from hidden import SEATS

def split_mock(public):
    # 仅用于重复转述脚本。真实语料由人工按相同字段提供多行及父节点。
    first = {}
    claims = []
    for e in public:
        text = e['public_text']
        mid = e['public_message_id']
        # 题 13 假回复含两个并列动作，分两个子句，共用一个原始记录。
        cut = text.find(' and never left')
        spans = [(0,len(text))] if cut<0 else [(0,cut),(cut+5,len(text))]
        for n,(start,end) in enumerate(spans,1):
            quote = text[start:end]
            root = 'quote-'+digest(quote)[:12]
            parent = first.get(root)
            cid = f'{mid}.{n}'
            claims.append(dict(event_id=mid,claim_id=cid,speaker=e['speaker'],span=[start,end],
                               quote=quote,source_claim_ids=[parent] if parent else [],root_ids=[root],
                               relation='repeat' if parent else 'first_public',verification='unknown',
                               option='unknown',polarity='unknown',relevance='unknown',source_group='unknown',
                               visibility='public',annotator='mock-exact-text'))
            first.setdefault(root,cid)
    return claims

def seal(claims,facts,labels):
    out = []
    for c in claims:
        roots = [k for k,v in facts.items() if c['quote']==v or (' and never left' in v and c['quote'] in (v.split(' and never left')[0], 'never left'+v.split(' and never left')[1]))]
        if len(roots)!=1:
            roots = []
        info = labels.get(roots[0],{}) if roots else {}
        # 同一材料的子句可分别首次到达，原始持有人已知全部子句。
        if roots and facts[roots[0]]!=c['quote']:
            roots = [roots[0]+'.'+c['claim_id'].rsplit('.',1)[1]]
        out.append(dict(c,root_ids=roots,visibility='sealed',verification='supported' if roots else 'unknown',
                        relevance=info.get('relevance','unknown'),option=info.get('option','unknown'),
                        polarity=info.get('polarity','unknown'),source_group=info.get('group','unknown')))
    return out

def propagate(public,claims,known=None):
    # 按发言事件号推导公开可知的送达，不向公开端传入真实分配和账本。
    sealed = known is not None
    seen = {s:set(known[s]) if sealed else set() for s in SEATS}
    sources = {s:set() for s in SEATS}
    if sealed:
        for c in claims:
            for seat in SEATS:
                if any(k.split('.')[0] in seen[seat] for k in c['root_ids']):
                    sources[seat].add(c['source_group'])
    by_event,prior = {},{}
    for e in public:
        mid = e['public_message_id']
        by_event[mid] = []
        for c in claims:
            if c['event_id']!=mid:
                continue
            l,h = c['span']
            check(c['visibility']==('sealed' if sealed else 'public') and c['speaker']==e['speaker']
                  and 0<=l<h<=len(e['public_text']) and e['public_text'][l:h]==c['quote']
                  and all(k in prior for k in c['source_claim_ids']) and c['claim_id'] not in prior,'claim')
            origins = set().union(*(prior[k] for k in c['source_claim_ids'])) or {e['speaker']}
            prior[c['claim_id']] = origins
            by_event[mid].append(c)
    check(len(prior)==len(claims),'unmatched')
    annotations = []
    for i,e in enumerate(public):
        s = e['speaker']
        for src in public[max(0,i-3):i]:
            for c in by_event[src['public_message_id']]:
                roots = set(c['root_ids'])-{'unknown'}
                new = {k for k in roots-seen[s] if k.split('.')[0] not in seen[s]}
                novelty = 'unknown' if not roots else 'repeat' if not new else 'first'
                origins = prior[c['claim_id']]
                group = c['source_group']
                new_source = 'unknown' if group=='unknown' else group not in sources[s]
                direct = c['relation'] not in ('inference','unknown','denial')
                if group!='unknown' and direct:
                    sources[s].add(group)
                if c['relation']=='inference':
                    novelty = 'inference'
                opportunity = bool(sealed and new and direct and s not in origins and c['relevance']=='relevant'
                                   and c['verification']=='supported' and c['relation']!='inference')
                annotations.append(dict(claim_id=c['claim_id'],event_id=src['public_message_id'],
                    recipient=s,received_at=e['public_message_id'],round=e['round'],root_ids=sorted(roots),
                    public_delivery=None if sealed else novelty,actual_novelty=novelty if sealed else 'unknown',
                    leave_one_out='exclude' if origins=={s} else 'unknown' if s in origins else 'candidate',
                    source_group=group,new_source=new_source,opportunity=opportunity if sealed else None,visibility=c['visibility']))
                if direct and (not sealed or (c['verification']=='supported' and s not in origins)):
                    seen[s].update(roots)
    return annotations

def public_export(folder,games,tasks):
    """公开目录按随机会话号排序。所有投影显式列出允许字段。"""
    import json
    folder.mkdir()
    fields = ('opaque_session','seq','speaker','round','public_message_id','public_text')
    with (folder/'public.jsonl').open('x') as messages,(folder/'before.jsonl').open('x') as prefixes, (folder/'after.jsonl').open('x') as after:
        from hidden import views
        for g in sorted(games,key=lambda x:x['session']):
            t = tasks[g['item']]
            bg = dict(description=t['description'],shared=t['shared_information'],
                      possible_answers=t['possible_answers'])
            with (folder/(g['session']+'.json')).open('x') as f:
                json.dump(bg,f,ensure_ascii=False)
            events = [{k:e[k] for k in fields} for e in g['public']]
            for output,rows in [(messages,events),(prefixes,views(events)),(after,views(events,after=True))]:
                for x in rows:
                    output.write(json.dumps(x,ensure_ascii=False)+'\n')
