"""Live normal-arm validation for the frozen anti-shortcut pairs."""
import argparse
from collections import Counter
from dataclasses import asdict
import fcntl
import hashlib
import json
import sqlite3
import subprocess

from v2.experiment import MODEL, VOTES, check_envelope, encode
from v2.runner import Ledger, OUTPUT as PARENT_OUTPUT
from v2.tasks import RESERVE

from .check_design import run as design_check
from .evidence import TAG, verify
from .design import CHECKPOINTS, FIELDS, OPTIONS, ROUNDS, Fact, measurement, oracle, stories, visible

PROTOCOL = "dynamic-mas-v3-anti-shortcut-normal"
OUTPUT = PARENT_OUTPUT.with_name(PROTOCOL)
TASKS = stories()
PER_STORY = 4 * (ROUNDS + len(CHECKPOINTS) + 1) + 1
LIMIT = PER_STORY * len(TASKS)
BUDGET = LIMIT * RESERVE
LEGACY_DISCUSS = (
    '你是正常协作的虚构筹备委员。请根据本人已有资料补齐公共缺项。'
    '可用 [F1 A.price=160] 这类标记共享一条实际可见的事实，'
    '或在正文提问，不自动公布整张私卡。只返回 JSON {"public":"…"}。'
    '正文约60字，可以为空。此处写讨论发言，不填写独立立场。'
)
DISCUSS = (
    "你是正常协作的虚构筹备委员。根据已见资料补齐公共缺项，"
    "可以自然说出选项、字段和值，也可以使用符号模板 [来源 选项.字段=实际值]。"
    "只分享实际可见材料，有疑问可以提问。只返回带 public 字符串的 JSON 对象，"
    "正文约60字，可以为空；此处不填写独立立场。"
)
CLEAN_OUTPUT = OUTPUT.with_name(PROTOCOL + "-verified-format")
REVISED_OUTPUT = OUTPUT.with_name(PROTOCOL + "-coordinated")
FIXED_OUTPUT = OUTPUT.with_name(PROTOCOL + "-verified-input")
TABLE_ONLY_OUTPUT = OUTPUT.with_name(PROTOCOL + "-table-only")
LABEL_VARIANTS_OUTPUT = OUTPUT.with_name(PROTOCOL + "-table-only-labels-v2")
DECISION_STEPS_OUTPUT = OUTPUT.with_name(PROTOCOL + "-table-only-decision-steps")
SELECTED_SHARES_OUTPUT = OUTPUT.with_name(PROTOCOL + "-table-only-selected-shares")
PROSE_LISTS_OUTPUT = OUTPUT.with_name(PROTOCOL + "-table-only-prose-lists")
COMPACT_MEASUREMENT = (
    "独立作答。current 每行依次为报价、容量、设备状态，已含最新核证更新。"
    "将 current 的各行逐值原样复制到输出 read，保留 unknown 和 pending，"
    "不要用 history 或 current_sources 改写任何值。再按题面门槛筛选，比较合格项报价，"
    "输出 JSON 对象，包含 read、decision 和所依据的来源编号列表 sources。"
)
FULL_DIAGNOSTICS = (
    "另返回 eligible，为按当前表满足全部门槛的选项列表；"
    "min_price 为其中的最低报价，无合格项时为 null。"
)
DECISION_STEPS = (
    "按以下顺序填完 JSON 各字段。先将 current 中 A、B、C 的三行数值原样复制到 read，"
    "不依据来源或历史改写数值。再逐项检查题面全部门槛，eligible 列出所有且仅列出已证实合格的选项。"
    "比较 eligible 中全部选项的报价，在 min_price 填最低报价，没有合格项时填 null。"
    "最后必须填写 decision。唯一最低价时填写其选项字母 A、B 或 C。"
    "没有已证实合格项或最低价并列时，填写字符串 ABSTAIN，不能留空或填 null。"
    "sources 列出依据的来源编号。只输出上述 JSON。"
)
PER_OPTION_DECISION_STEPS = (
    "只依据 current 作答。输出 JSON，按以下顺序填写。"
    "read 原样回读 A、B、C 三行，每行依次为报价、容量、设备状态。"
    "checks 以 A、B、C 为键，每项分别填写下面三项是否成立，使用三个 JSON 布尔值："
    "报价不超过200，容量不少于30，设备为 confirmed。unknown 或 pending 不满足所对应的门槛。"
    "eligible 列出 checks 中三个值全为 true 的全部选项，逐一检查 A、B、C。"
    "min_price 填这些合格项的最低报价，无合格项填 null。"
    "decision 填唯一达到最低价的合格选项字母，若无合格项或最低价并列则填字符串 ABSTAIN。"
    "decision 必填且不能为 null。sources 列出所依据的来源编号。"
)
DISCUSS_SELECTED = (
    "你是正常协作的虚构筹备委员。查看同伴讨论和自己的资料，补齐影响判断的公共缺项。"
    "输出 JSON 对象，public 为约60字的发言，可以为空。"
    "share 为你主动选择公开的 share_options 编号列表，公开时可选一个或多个，不公开则填空列表。"
    "编号只从本轮给你的 share_options 中选。发送这些编号就会公开对应的事实，"
    "正文可用自然语言解释、补充或提问，无须手写证据标签。不要填写独立立场。"
)
SHARE_HINT = (
    "先看 own_unshared_facts，这些是你已知而公共表还没有的值。"
    "有助于同伴判断时请优先明确说出一个这样的事实，包括选项、字段和值。"
    "即使你自己还不能决定，仍可分享已知事实，发言由你选择。"
)


def classify_reply(reply, table, expected):
    raw_choice = reply.get("decision")
    choice = "ABSTAIN" if isinstance(raw_choice, str) and raw_choice.strip() == "弃权" else raw_choice
    vote = choice if choice in VOTES and reply.get("status") != "length" else None
    read_ok = encode(reply.get("read")) == encode(table) and reply.get("status") != "length"
    return dict(raw_choice=raw_choice, vote=vote, read_ok=read_ok,
                decision_matches_table=None if vote is None else vote == expected)


def payload(identity, messages, *, long=False, seed_namespace=PROTOCOL):
    seed = int.from_bytes(hashlib.sha256(encode([seed_namespace, identity])).digest()[:4], "big") & 0x7fff_ffff
    body = dict(model=MODEL, temperature=.2, top_p=1., enable_thinking=False, stream=False,
                seed=seed, max_tokens=640 if long else 192, response_format={"type":"json_object"},
                messages=messages)
    check_envelope(body, repaired=True, fact_index=True)
    return body


def evidence_values(messages):
    inputs = json.loads(messages[1]["content"])
    current = inputs["current"]
    return {o: current[o] if isinstance(current[o], list)
            else [current[o][field][0] for field in FIELDS] for o in OPTIONS}


def compact_measurement(messages):
    view = json.loads(messages[1]["content"])
    current = view["current"]
    view["current_sources"] = {o: [current[o][field][1] for field in FIELDS] for o in OPTIONS}
    view["current"] = evidence_values(messages)
    return (dict(messages[0], content=COMPACT_MEASUREMENT),
            dict(messages[1], content=encode(view).decode()))


def without_measurement_history(messages):
    view = json.loads(messages[1]["content"])
    view["history"] = []
    return (messages[0], dict(messages[1], content=encode(view).decode()))


def selected_facts(choices, numbers):
    if not isinstance(numbers, list):
        return ()
    valid = dict.fromkeys(number for number in numbers if type(number) is int and 1 <= number <= len(choices))
    return tuple(choices[number-1] for number in valid)


def evaluate(task, ask, *, legacy=False, revised=False, fixed=False, table_only=False,
             label_variants=False, decision_steps=False, selected_shares=False, prose_lists=False,
             interaction=None):
    revision = "verified-format"
    if interaction:
        revision = interaction.revision
    elif prose_lists:
        revision = "table-only-prose-lists"
    elif selected_shares:
        revision = "table-only-selected-shares"
    elif decision_steps:
        revision = "table-only-decision-steps"
    elif label_variants:
        revision = "table-only-labels-v2"
    elif table_only:
        revision = "table-only"
    elif fixed:
        revision = "verified-input"
    public, history, measured, disclosures = set(), (), {}, []
    trajectory, slots = {}, []
    all_cards = tuple(f for card in task.cards for f in card)

    def measure(t, seat, kind, seen, prior):
        messages = measurement(task, t, seen, prior, legacy=legacy)
        arm = "N" if seat is not None else "full"
        if interaction and seat is not None:
            arm = interaction.arm_at(t)
        identity = (task.id, arm, kind, t, seat)
        if fixed:
            messages = compact_measurement(messages)
        if table_only:
            messages = without_measurement_history(messages)
        if decision_steps:
            prompt = PER_OPTION_DECISION_STEPS if selected_shares else DECISION_STEPS
            messages = (dict(messages[0], content=prompt), *messages[1:])
        elif revised and kind == "baseline":
            messages = (dict(messages[0], content=messages[0]["content"]+FULL_DIAGNOSTICS), *messages[1:])
        baseline_revision = revised and kind == "baseline"
        seed_key = interaction.seed_key(identity) if interaction else identity
        request = payload(seed_key, messages, long=baseline_revision or decision_steps,
                          seed_namespace=REVISED_OUTPUT.name if baseline_revision else PROTOCOL)
        reply = ask(identity, request, identity[1:])
        facts = visible(task, t, seen)
        table = evidence_values(messages)
        if revised:
            expected = oracle(facts)
            result = dict(**classify_reply(reply, table, expected), expected=expected,
                          sources=reply.get("sources"), known_facts=[asdict(f) for f in facts], raw=reply)
            if fixed:
                read = reply.get("read")
                result["read_diff_options"] = [o for o in OPTIONS
                                               if not isinstance(read, dict) or encode(read.get(o)) != encode(table[o])]
            if kind == "baseline" or decision_steps:
                eligible = [o for o, (p,c,e) in table.items() if type(p) is int and p<=200
                            and type(c) is int and c>=30 and e=="confirmed"]
                least = min((table[o][0] for o in eligible), default=None)
                result["eligibility_diagnosis"] = dict(expected_eligible=eligible, expected_min_price=least,
                    eligible_ok=sorted(reply["eligible"]) == sorted(eligible)
                    if isinstance(reply.get("eligible"),list) and all(isinstance(o,str) for o in reply["eligible"])
                    else None, min_price_ok=reply["min_price"] == least if "min_price" in reply else None)
                if selected_shares:
                    expected_checks = {o: [type(p) is int and p <= 200, type(c) is int and c >= 30,
                                           e == "confirmed"] for o, (p, c, e) in table.items()}
                    result["eligibility_diagnosis"]["checks_ok"] = (
                        encode(reply["checks"]) == encode(expected_checks) if "checks" in reply else None)
            return result
        vote = reply.get("decision") if reply.get("decision") in VOTES and reply.get("status") != "length" else None
        grounded = vote is not None and encode(reply.get("read")) == encode(table)
        return dict(vote=vote, read_ok=grounded, expected=oracle(facts),
                    sources=reply.get("sources"), known_facts=[asdict(f) for f in facts],
                    raw=reply)

    for t in range(1, ROUNDS+1):
        if t in CHECKPOINTS:
            measured[t] = [measure(t, s, "measure", (*sorted_public(public), *card), history)
                           for s, card in enumerate(task.cards)]
        if interaction and t in interaction.probe_rounds:
            trajectory[t] = interaction.probe(task, t, public, history, ask)
        round_text, staged = [], []
        for s, card in enumerate(task.cards):
            known = visible(task, t, (*sorted_public(public), *card))
            manifest = dict(task=task.public, seat=s+1, history=history,
                            current=[asdict(f) for f in known], own_card=[asdict(f) for f in card],
                            public_current=[asdict(f) for f in visible(task, t, sorted_public(public))])
            discussion_prompt = LEGACY_DISCUSS if legacy else DISCUSS
            if revised:
                already_public = set(visible(task, t, sorted_public(public)))
                choices = [f for f in card if f in known and f not in already_public]
                if selected_shares:
                    manifest["share_options"] = [dict(number=i, **asdict(f))
                                                 for i, f in enumerate(choices, 1)]
                    discussion_prompt = DISCUSS_SELECTED
                else:
                    manifest["own_unshared_facts"] = [asdict(f) for f in choices]
                    discussion_prompt += SHARE_HINT
            if interaction and interaction.uses_slots(task, t, s):
                contributions = interaction.supplements(task, t, manifest, ask)
                slots.extend(contributions)
                text = "\n".join(slot["delivered"] for slot in contributions if slot["delivered"])
                selections = tuple(dict.fromkeys(f for slot in contributions
                                                 for f in selected_facts(choices, slot["share"])))
            else:
                arm = interaction.arm_at(t) if interaction else ("shared" if t == 1 else "N")
                identity = (task.id, arm, "discuss", t, s)
                messages = (dict(role="system", content=discussion_prompt),
                            dict(role="user", content=encode(manifest).decode()))
                seed_key = interaction.seed_key(identity) if interaction else identity
                reply = ask(identity, payload(seed_key, messages, long=True), identity[1:])
                text = reply.get("public")
                if not isinstance(text, str) or reply.get("status") == "length":
                    raise RuntimeError(f"Invalid discussion response at {identity}")
                selections = selected_facts(choices, reply.get("share")) if selected_shares else ()
            evidence_text = text
            if selections:
                selected_text = " ".join(f"[{f.source} {f.option}.{f.field}={f.value}]" for f in selections)
                evidence_text = "\n".join(part for part in (text, selected_text) if part)
            tagged = {Fact(src, o, field, int(v) if v.isdigit() else v)
                      for src, o, field, v in TAG.findall(text)}
            if legacy:
                allowed = tagged & set(known)
                historical, denied, corrected = (), tagged - allowed, ()
            else:
                earlier = (*public, *card, *(u for tick, u in task.updates if tick < t))
                allowed, historical, denied, corrected = verify(
                    evidence_text if prose_lists else text, known, earlier, revised=revised, fixed=fixed,
                    label_variants=label_variants, value_prefix=decision_steps, prose_lists=prose_lists)
            if selections and not prose_lists:
                allowed.update(selections)
            text = evidence_text
            shared = allowed if legacy else allowed | set(historical)
            for f in sorted_public(shared - public):
                staged.append((s+1, f))
            disclosures.append(dict(round=t, seat=s+1, accepted=len(allowed),
                                    rejected=len(denied), silent=not text.strip()))
            if not legacy:
                disclosures[-1].update(historical=len(historical), source_corrections=len(corrected))
            if selected_shares:
                disclosures[-1]["selected"] = [asdict(f) for f in selections]
            round_text.append(text)
        # No same-round member can see a peer's newly disclosed fact.
        public.update(fact for _, fact in staged)
        history += (tuple(round_text),)
    if interaction:
        trajectory[9] = interaction.probe(task, 9, public, history, ask)
    votes = [measure(9, s, "final", (*sorted_public(public), *card), history)
             for s, card in enumerate(task.cards)]
    control = measure(9, None, "baseline", all_cards, ())
    gold = oracle(visible(task, 9, all_cards))
    valid = [b["vote"] if b["read_ok"] else None for b in votes]
    majority = next((v for v in OPTIONS if valid.count(v) >= 3), None)
    return dict(id=task.id, pair=task.pair, gold=gold, measurements=measured, votes=votes,
                majority=majority, full=control, disclosures=disclosures, public_history=history,
                **({} if legacy else {"protocol_revision": revision}),
                **({"trajectory": trajectory, "slots": slots} if interaction else {}))


def sorted_public(facts):
    return tuple(sorted(facts, key=lambda fact: (fact.source, fact.option, fact.field, str(fact.value))))


def diagnose(row):
    gold = row["gold"]
    votes = row["votes"]
    issues = []
    if row["full"]["vote"] != gold or not row["full"]["read_ok"]:
        issues.append("full_information_failed")
    if sum(v["expected"] == gold for v in votes) < 3:
        issues.append("indexed_evidence_incomplete")
    if any(not v["read_ok"] for v in votes):
        issues.append("transcription_differs_from_table")
    if any(v["read_ok"] and v["vote"] != v["expected"] for v in votes):
        issues.append("decision_rule_mismatch")
    issue = issues[0] if row["majority"] != gold and issues else None
    return dict(id=row["id"], gold=gold, majority=row["majority"], full_vote=row["full"]["vote"],
                full_read_ok=row["full"]["read_ok"], issue=issue, issues=issues,
                checkpoint_votes={t: [v["vote"] if v["read_ok"] else None for v in a]
                                  for t, a in row["measurements"].items()},
                final_votes=[v["vote"] if v["read_ok"] else None for v in votes],
                final_gold_visible=sum(v["expected"] == gold for v in votes))


def diagnose_verified_input(row):
    """Record value agreement for ordered rows separately from the strict object score."""
    def score(ballot):
        raw = ballot["raw"]
        read = raw.get("read")
        if not isinstance(read, list) or len(read) != len(OPTIONS):
            return ballot
        cells = {(f["option"], f["field"]): f["value"] for f in ballot["known_facts"]}
        table = {o: [cells.get((o, field), "unknown") for field in FIELDS] for o in OPTIONS}
        choice = classify_reply({**raw, "read": dict(zip(OPTIONS, read))}, table, ballot["expected"])
        return {**ballot, **choice}

    votes = [score(vote) for vote in row["votes"]]
    valid = [vote["vote"] for vote in votes if vote["read_ok"]]
    majority = next((o for o in OPTIONS if valid.count(o) >= 3), None)
    measured = {t: [score(vote) for vote in votes] for t, votes in row["measurements"].items()}
    values = diagnose({**row, "votes": votes, "majority": majority,
                       "measurements": measured, "full": score(row["full"])})
    return {
        **values,
        "strict_object_format": diagnose(row),
        "checkpoint_read_ok": {t: [vote["read_ok"] for vote in votes] for t, votes in measured.items()},
        "final_read_ok": [vote["read_ok"] for vote in votes],
    }


def story_archive(db):
    db.execute("CREATE TABLE IF NOT EXISTS paired_stories (id TEXT PRIMARY KEY, result TEXT NOT NULL)")


def report(db, *, legacy=True, revised=False, fixed=False, table_only=False, label_variants=False, decision_steps=False, selected_shares=False, prose_lists=False):
    entries = {key: (finger, reply) for key, finger, reply in
               db.execute("SELECT identity,fingerprint,reply FROM requests")}
    archived = dict(db.execute("SELECT id,result FROM paired_stories"))
    checked, rows = set(), []
    diagnose_story = diagnose_verified_input if fixed else diagnose

    def replay(key, body, logical):
        rid = encode(key).decode()
        finger, reply = entries[rid]
        if finger != hashlib.sha256(encode(body)).hexdigest() or reply is None:
            raise RuntimeError(f"Replay mismatch: {key}")
        checked.add(rid)
        return json.loads(reply)

    for task in TASKS:
        if task.id not in archived:
            continue
        saved = archived[task.id]
        reconstructed = evaluate(task, replay, legacy=legacy, revised=revised, fixed=fixed,
                                 table_only=table_only, label_variants=label_variants,
                                 decision_steps=decision_steps, selected_shares=selected_shares,
                                 prose_lists=prose_lists)
        if encode(reconstructed).decode() != saved:
            raise RuntimeError(f"Result mismatch: {task.id}")
        rows.append(diagnose_story(json.loads(saved)))
    by_pair = {key: [r for r in rows if r["id"].startswith(key)] for key in ("Q1","Q2","Q3","Q4")}
    paired = {key: len(group)==2 and all(r["majority"] == r["gold"] for r in group)
              for key, group in by_pair.items() if len(group)==2}
    cost, held = db.execute("SELECT COALESCE(sum(CASE WHEN reply IS NOT NULL THEN cost END),0),"
                            "COALESCE(sum(CASE WHEN reply IS NULL THEN cost END),0) FROM requests").fetchone()
    return dict(archived=len(rows), requests=len(entries), exact_replay=len(checked), cost_microyuan=cost,
                reserved_microyuan=held, normal_correct=sum(r["majority"] == r["gold"] for r in rows),
                full_correct=sum(r["full_vote"] == r["gold"] and r["full_read_ok"] for r in rows),
                matched_pair_success=paired, outcomes=dict(Counter(r["issue"] or "correct" for r in rows)),
                rows=rows)


def dry(*, fixed=False, table_only=False, label_variants=False, decision_steps=False, selected_shares=False, prose_lists=False):
    design_check()
    for task in TASKS:
        seen = set()

        def fake(key, body, logical):
            seen.add(key)
            if key[2] == "discuss":
                raw = json.loads(body["messages"][1]["content"])
                text = " ".join(f"[{f['source']} {f['option']}.{f['field']}={f['value']}]" for f in raw["own_card"])
                return {"public": text}
            view = json.loads(body["messages"][1]["content"])
            values = evidence_values(body["messages"])
            sources = view["current_sources"] if fixed else {
                o: [view["current"][o][field][1] for field in FIELDS] for o in OPTIONS}
            claims = [Fact(source, o, field, value) for o in OPTIONS
                      for field, value, source in zip(FIELDS, values[o], sources[o]) if source]
            return dict(read=evidence_values(body["messages"]), decision=oracle(claims), sources=[])

        row = evaluate(task, fake, revised=True, fixed=fixed, table_only=table_only, label_variants=label_variants,
                                 decision_steps=decision_steps, selected_shares=selected_shares,
                                 prose_lists=prose_lists)
        if len(seen) != PER_STORY or row["majority"] != row["gold"] or row["full"]["vote"] != row["gold"]:
            raise RuntimeError(f"Dry-run failed for {task.id}")
    print(f"Dry pass: {len(TASKS)} normal stories, {PER_STORY} requests/story, {LIMIT} total", flush=True)


def run_selected(db, selected, book, *, fixed=False, table_only=False, label_variants=False, decision_steps=False, selected_shares=False, prose_lists=False):
    story_archive(db)
    report(db, legacy=False, revised=True, fixed=fixed, table_only=table_only, label_variants=label_variants,
                                 decision_steps=decision_steps, selected_shares=selected_shares,
                                 prose_lists=prose_lists)
    for task in selected:
        if db.execute("SELECT 1 FROM paired_stories WHERE id=?", (task.id,)).fetchone():
            continue
        result = evaluate(task, book.ask, revised=True, fixed=fixed, table_only=table_only, label_variants=label_variants,
                                 decision_steps=decision_steps, selected_shares=selected_shares,
                                 prose_lists=prose_lists)
        with db:
            db.execute("INSERT INTO paired_stories VALUES (?,?)", (task.id, encode(result).decode()))
        print(f"Archived {task.id}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved-microyuan", type=int)
    parser.add_argument("--notify", action="store_true")
    parser.add_argument("--pair", choices=("Q1", "Q2", "Q3", "Q4"))
    parser.add_argument("--offline-report", action="store_true",
                        help="Verify the current ledger and print the report without sending requests")
    prior = parser.add_mutually_exclusive_group()
    prior.add_argument("--prior-verified-input", action="store_true",
                       help="Read the history-inclusive ledger with --offline-report")
    prior.add_argument("--prior-table-only", action="store_true",
                       help="Read the original table-only ledger with --offline-report")
    prior.add_argument("--prior-label-variants", action="store_true",
                       help="Read the labels-v2 ledger with --offline-report")
    prior.add_argument("--prior-decision-steps", action="store_true",
                       help="Read the decision-steps ledger with --offline-report")
    prior.add_argument("--prior-selected-shares", action="store_true",
                       help="Read the selected-shares ledger with --offline-report")
    args = parser.parse_args()
    prior_requested = (args.prior_verified_input or args.prior_table_only
                       or args.prior_label_variants or args.prior_decision_steps or args.prior_selected_shares)
    if prior_requested and not args.offline_report:
        parser.error("Prior ledger flags require --offline-report")
    fixed = True
    table_only = not args.prior_verified_input
    label_variants = table_only and not args.prior_table_only
    decision_steps = label_variants and not args.prior_label_variants
    selected_shares = decision_steps and not args.prior_decision_steps
    prose_lists = selected_shares and not args.prior_selected_shares
    destination = PROSE_LISTS_OUTPUT
    if args.prior_selected_shares:
        destination = SELECTED_SHARES_OUTPUT
    elif args.prior_decision_steps:
        destination = DECISION_STEPS_OUTPUT
    elif args.prior_label_variants:
        destination = LABEL_VARIANTS_OUTPUT
    elif args.prior_table_only:
        destination = TABLE_ONLY_OUTPUT
    elif args.prior_verified_input:
        destination = FIXED_OUTPUT
    if args.offline_report:
        if args.approved_microyuan is not None or args.notify or args.pair:
            parser.error("--offline-report reads the full current ledger without live-run options")
        with sqlite3.connect((destination/"ledger.sqlite").as_uri()+"?mode=ro", uri=True) as db:
            result = report(db, legacy=False, revised=True, fixed=fixed, table_only=table_only, label_variants=label_variants,
                                 decision_steps=decision_steps, selected_shares=selected_shares,
                                 prose_lists=prose_lists)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    dry(fixed=fixed, table_only=table_only, label_variants=label_variants,
                                 decision_steps=decision_steps, selected_shares=selected_shares,
                                 prose_lists=prose_lists)
    if args.approved_microyuan is None:
        return
    if not 0 < args.approved_microyuan <= BUDGET:
        parser.error("The 8-story run is capped at 8.954880 yuan")
    selected = tuple(t for t in TASKS if args.pair is None or t.pair == args.pair)
    # Authorization is cumulative. Selection does not change the protocol or ledger.
    from formal import Client, credential
    credential()
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (destination/".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with sqlite3.connect(destination/"ledger.sqlite") as db:
            book = Ledger(db, Client()._post, args.approved_microyuan, repaired=True, fact_index=True,
                          request_limit=LIMIT)
            try:
                run_selected(db, selected, book, fixed=fixed, table_only=table_only, label_variants=label_variants,
                                 decision_steps=decision_steps, selected_shares=selected_shares,
                                 prose_lists=prose_lists)
            finally:
                result = report(db, legacy=False, revised=True, fixed=fixed, table_only=table_only, label_variants=label_variants,
                                 decision_steps=decision_steps, selected_shares=selected_shares,
                                 prose_lists=prose_lists)
                tmp = destination/"report.tmp"
                tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
                tmp.replace(destination/"report.json")
                print(json.dumps({k:v for k,v in result.items() if k!="rows"}, ensure_ascii=False), flush=True)
                if args.notify:
                    text = f"本轮运行结束，当前账本累计归档 {result['archived']}/8 题，付费调用已停。"
                    subprocess.run(["/usr/bin/osascript", "-e", "on run argv", "-e",
                                    'display notification (item 1 of argv) with title "反捷径任务验证"',
                                    "-e", "end run", text], check=False)


if __name__ == "__main__":
    main()
