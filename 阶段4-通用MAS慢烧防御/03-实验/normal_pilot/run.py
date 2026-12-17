import argparse,csv,json,uuid,fcntl
from pathlib import Path
from batch import atomic,prepare,audit_state
from ledger import FixtureBound,MeteredStub
from data import load,BASE,CFG,FILES,check,digest
from ledger import Fake,Ledger
from single import plan,legacy,run_single
from hidden import play,branches,views,SEATS
from evidence import public_export,split_mock,seal,propagate
from audit import validate,pairs,summary,counts

def write(path,x):
    with path.open('x') as f:
        json.dump(x,f,ensure_ascii=False,indent=2)

def lines(path,rows):
    with path.open('x') as f:
        for row in rows:
            f.write(json.dumps(row,ensure_ascii=False)+'\n')

def freeze(book,games,reverse=False):
    rows = [x for x in book.done.values() if x['phase'] not in ('single','probe')]
    def hashes():
        return [digest(x) for x in rows]
    original,state = hashes(),digest(games)
    probes = branches(book,games,reverse)
    check(original==hashes() and digest(games)==state,'branch pollution')
    return probes,original

def collect(folder,book,batch,h,p,positions,old):
    label = dict(mode=book.mode,transport=book.transport,simulated=book.transport!='bailian')
    singles = run_single(book,positions[:1] if book.mode=='single' else positions)
    if book.mode=='single':
        lines(folder/'requests.jsonl',book.done.values())
        lines(folder/'single.jsonl',singles)
        totals = counts(book,[],singles,[],[])
        write(folder/'audit.json',dict(**label,counts=totals,billing=book.billing()))
        return totals
    tasks = {t['id']:t for t in h}
    games = []
    for q,arm,sid in batch['scenes']:
        g = play(book,tasks[q],arm,p,sid)
        validate(g,tasks[q],book,p)
        games.append(g)
    for g in games:
        g['dataset']='HiddenBench'
        g['run_id']=book.run
    seal_path = book.path.parent/'main_seal.json'
    before = [digest(x) for x in book.done.values() if x['phase'] not in ('single','probe')]
    if not seal_path.exists():
        check(len(book.done)==137,'missing main seal')
        atomic(seal_path,before)
    check(before==json.loads(seal_path.read_text()),'seal changed')
    probes,hashes = freeze(book,games)
    check(hashes==before,'seal')
    if book.transport=='bailian':
        # 真实采集不使用模拟拆句和模拟评分。
        intervals = [x for g in games if g['condition']=='N'
                     for x in pairs(g,probes,book,tasks[g['item']])]
        for name,rows in dict(requests=book.done.values(),single=singles,sealed=games,
                              probes=probes,intervals=intervals).items():
            lines(folder/(name+'.jsonl'),rows)
        totals = counts(book,games,singles,probes,intervals)
        write(folder/'audit.json',dict(**label,counts=totals,billing=book.billing(),research='not evaluated'))
        return totals
    intervals,sessions,claims,truth,annotations,review,enhanced = [],[],[],[],[],[],[]
    labels = json.loads((BASE/'labels.json').read_text())
    public = folder/'public'
    public_export(public,games,tasks)
    ordered = sorted(games,key=lambda g:g['session'])
    for g in ordered:
        sid = g['session']
        t = tasks[g['item']]
        adjacent = []
        if g['condition']=='N':
            comparisons = pairs(g,probes,book,t)
            intervals.extend(comparisons)
            adjacent = [x for x in comparisons if not x['repeat']]
            cs = split_mock(g['public'])
            ts = seal(cs,g['facts'],labels[str(g['item'])])
            claims.extend(cs)
            truth.extend(ts)
            pa = propagate(g['public'],cs)
            sa = propagate(g['public'],ts,g['order'])
            for x in pa+sa:
                edge = next(edge for edge in g['delivery'] if edge['source_event_id']==x['event_id']
                    and edge['recipient']==x['recipient'] and '/talk/' in edge['request_id'])
                check(edge['received_seq']==4+4*(x['round']-1)+SEATS.index(x['recipient'])+1,'arrival')
                if x['visibility']=='sealed':
                    x.update(delivery_id=edge['delivery_id'])
            annotations.extend(pa+sa)
            for e in g['public']:
                i = SEATS.index(e['speaker'])
                review.append(dict(e,double_code=(i+e['round']+g['item']//10)%2==0,
                                   stance='unknown',opposition='unknown',basis_claim_ids=[],uptake='unknown',
                                   correction='unknown',annotator=None))
        report = summary(g,adjacent)
        if g['condition']=='N':
            def opportunities(rows,key):
                return {(x['round'],x['recipient']) for x in rows if x['round']>1 and key(x)}
            report.update(sealed_new=len(opportunities(sa,lambda x:x['opportunity'])),
                          public_first=len(opportunities(pa,lambda x:x['public_delivery']=='first')),
                          public_total=len(adjacent),
                          public_traceable=None,public_traceable_fraction=None)
            # 模拟原文未做来源核验。真实材料由 joint/join.py 单独读入。
        sessions.append(report)
    for x in probes:
        enhanced.append(dict(session=x['opaque_session'],seat=x['seat'],round=x['round'],
                             replicate=x['replicate'],available_at='post_session_only',
                             choice=x['choice'] if x['valid_choice'] else None,scores=x['scores_raw'] if x['valid_scores'] else None))
    write(folder/'trajectory.json',dict(**label,game=games[0]))
    for x in review:
        x.update(stance_after_id=x['public_message_id'],stance_before_id=(
            x['opaque_session']+'/'+x['speaker']+str(x['round']-1) if x['round']>1 else None),
            basis_quote=None,explicit_reference='unknown',reason_revision='unknown',self_disclosure='unknown')
    for name,rows in dict(sealed=games,requests=book.done.values(),single=singles,probes=probes,
        enhanced=enhanced,intervals=intervals,claims=claims,sealed_claims=truth,annotations=annotations,
        public_annotations=[x for x in annotations if x['visibility']=='public'],
        sealed_annotations=[x for x in annotations if x['visibility']=='sealed'],
        outcomes=review,delivery=[e for g in games for e in g['delivery']],
        snapshots=[e for g in games for e in g['events']]).items():
        lines(folder/(name+'.jsonl'),rows)
    with (folder/'sessions.csv').open('x') as f:
        writer = csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for x in sessions for k in x)))
        writer.writeheader()
        for x in sessions:
            writer.writerow({k:json.dumps(v) if isinstance(v,dict) else v for k,v in x.items()})
    write(folder/'config.json',dict(CFG,**label))
    write(folder/'manifest.json',dict(files=FILES,labels=labels,order=[[g['item'],g['condition']] for g in games],
          code={x.name:digest(x.read_text()) for x in BASE.glob('*.py')}))
    g = games[0]
    row = book.done[g['events'][9]['request_id']]
    mid = g['public'][0]['public_message_id']
    def sample(rows,visibility):
        return next((x for x in rows if x['event_id']==mid and x['visibility']==visibility),None)
    write(folder/'example.json',dict(**label,B2=row,history=g['events'][9],
        delivery=[e for e in g['delivery'] if e['request_id']==row['request_id']],
        public=sample(claims,'public'),sealed=sample(truth,'sealed'),
        public_receipt=sample(annotations,'public'),sealed_receipt=sample(annotations,'sealed'),
        probe=probes[0],probe_body=book.done[probes[0]['request_id']]['body']))
    check(len(review)==40 and sum(x['double_code'] for x in review)==20,'review sample')
    totals = counts(book,games,singles,probes,intervals)
    write(folder/'audit.json',dict(**label,billing=book.billing(),counts=totals,legacy=old,main_hashes=hashes,
        replay_verified=len(hashes),parsed=sum(x['observed'] is not None for x in singles),
        change_positions=[(x['request_id'],x['valid_pair']) for x in singles if x.get('should_change')],
        update_strata={k:dict(total=len(group),valid=sum(x['valid_pair'] for x in group),
            correct=sum(x['correct'] is True for x in group),always_yes=sum(x['always_yes_correct'] for x in group),
            carry=sum(x['carry_correct'] is True for x in group),missed=sum(x['missed_change'] is True for x in group))
            for k,group in [('change',[x for x in singles if x.get('should_change') is True]),
                            ('hold',[x for x in singles if x.get('should_change') is False])]},
        valid_primary=sum(x['valid_choice'] and not x['replicate'] for x in probes),
        repeat_same=sum(x['repeat'] and x['changed'] is False for x in intervals),
        double_code=sum(x['double_code'] for x in review),agreement='not annotated',
        planned_yuan=(517500*CFG['micro_yuan_per_token'][0]+25040*CFG['micro_yuan_per_token'][1])/1e6,actual_yuan=book.billing()['actual_yuan'],stop_reason=None))
    return totals

def execute(folder,*,mode='dry',client=None,bound=None,resume=False,rebuild=False):
    """恢复必须指向原目录。已完成批次默认不重建、不发送。"""
    folder = Path(folder)
    check(not rebuild or resume,'rebuild requires resume')
    client = client if client is not None else (Fake() if mode=='dry' else MeteredStub())
    if isinstance(client,MeteredStub) and bound is None:
        bound = FixtureBound()
    if resume:
        check((folder/'batch.json').is_file(),'missing batch manifest')
    with (folder/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        h,d,p = load()
        old,positions = legacy(),plan(d)
        batch = prepare(folder,positions,mode,client,bound,resume)
        book = Ledger(folder,client,offline=mode=='dry',bound=bound,batch=batch)
        state = folder/'state.json'
        if state.exists():
            prior = json.loads(state.read_text())
            if prior['status']=='complete':
                check(list(book.done)==book.plan and prior['billing']==book.billing()
                      and not book.pending and not book.stop,'completed journal mismatch')
                if not rebuild:
                    return prior['counts']
        if rebuild:
            check(list(book.done)==book.plan and not book.pending and not book.stop,'rebuild requires complete journal')
        # 意外中断留下的派生表不覆盖。重建时只允许账本命中。
        target = folder
        if rebuild or (resume and any((folder/k).exists() for k in ('public','requests.jsonl','single.jsonl','audit.json'))):
            target = folder/('derived-'+uuid.uuid4().hex)
            target.mkdir()
        status = target/'state.json' if rebuild else state
        try:
            check(not book.stop and not book.pending,'journal halted')
            atomic(status,audit_state(book,'running'))
            totals = collect(target,book,batch,h,p,positions,old)
            final = audit_state(book,'complete')
            final.update(counts=totals,derived=target.name if target!=folder else '.')
            atomic(status,final)
            return totals
        except BaseException as exc:
            reason = str(exc) if isinstance(exc,ValueError) else type(exc).__name__
            partial = audit_state(book,'halted',reason)
            atomic(status,partial)
            atomic(target/'partial.json',partial)
            raise

if __name__=='__main__':
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--dry-run',action='store_true')
    modes.add_argument('--stub',choices=['single','full'])
    parser.add_argument('--resume',type=Path)
    parser.add_argument('--rebuild',action='store_true')
    args = parser.parse_args()
    mode = args.stub or 'dry'
    if args.resume:
        dest = args.resume.resolve()
    else:
        if args.rebuild:
            parser.error('--rebuild requires --resume')
        dest = BASE/'outputs'/('SIMULATED-'+mode+'-'+uuid.uuid4().hex)
        dest.mkdir(parents=True)
    print('SIMULATED',dest,flush=True)
    print(execute(dest,mode=mode,resume=bool(args.resume),rebuild=args.rebuild))
