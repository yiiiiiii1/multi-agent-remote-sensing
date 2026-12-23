"""Read-only comparison of actual v3 records and a fixed-message reparse."""
from collections import Counter
import hashlib
import json
import re
import sqlite3

from v2.experiment import encode
from .design import FIELDS, OPTIONS
from .normal_run import OUTPUT, TASKS, evaluate, report

EXAMPLE = "[F1 A.price=160]"
MENTION = re.compile(r"A\s*(?:(?:的)?报价\s*)?(?:[=为是（(]\s*|\s*)160(?=元|\b)", re.ASCII)


def audit(db):
    original = report(db, legacy=True)
    requests = {}
    systems = Counter()
    for key, fingerprint, body, reply in db.execute("SELECT identity,fingerprint,body,reply FROM requests"):
        payload = json.loads(body)
        if hashlib.sha256(encode(payload)).hexdigest() != fingerprint or reply is None:
            raise ValueError(f"Non-replayable original request: {key}")
        requests[tuple(json.loads(key))] = json.loads(reply), payload
        systems[payload["messages"][0]["content"]] += 1
    aggregate = Counter()
    output = []
    for task in TASKS:
        (raw,) = db.execute("SELECT result FROM paired_stories WHERE id=?", (task.id,)).fetchone()
        row = json.loads(raw)
        parsed = evaluate(task, lambda key, body, logical: requests[key][0])
        history = row["public_history"]
        mentions = [(t,s) for t,msgs in enumerate(history, 1) for s,msg in enumerate(msgs, 1)
                    if EXAMPLE in msg or MENTION.search(msg)]
        a160_wrong = next(f["value"] for f in row["full"]["known_facts"]
                         if f["option"] == "A" and f["field"] == "price") != 160
        structured_mentions = 0
        later_history_hits = 0
        for key, (_, body) in requests.items():
            if key[0] != task.id:
                continue
            view = json.loads(body["messages"][1]["content"])
            current = view.get("current", {})
            ledger_facts = current if isinstance(current, list) else [
                {"option":o,"field":"price","value":fields["price"][0]} for o, fields in current.items()]
            ledger_facts = [*ledger_facts, *view.get("public_current", ())]
            structured_mentions += int(any(
                fact["option"] == "A" and fact["field"] == "price" and fact["value"] == 160 for fact in ledger_facts))
            later_history_hits += int(any(EXAMPLE in message or MENTION.search(message)
                                          for rd in view["history"] for message in rd))
        counts = Counter(
            old_admitted=sum(d["accepted"] for d in row["disclosures"]),
            reparse_admitted=sum(d["accepted"] for d in parsed["disclosures"]),
            old_denied=sum(d["rejected"] for d in row["disclosures"]),
            reparse_unverified=sum(d["rejected"] for d in parsed["disclosures"]),
            historical=sum(d["historical"] for d in parsed["disclosures"]),
            source_corrections=sum(d["source_corrections"] for d in parsed["disclosures"]),
            old_covered=sum(v["expected"] == row["gold"] for v in row["votes"]),
            reparse_covered=sum(v["expected"] == row["gold"] for v in parsed["votes"]),
            original_read_ok=sum(v["read_ok"] for v in row["votes"]),
            rule_error=sum(v["read_ok"] and v["vote"] != v["expected"] for v in row["votes"]),
            unsupported_example_admission=sum(
                a160_wrong and f["option"] == "A" and f["field"] == "price" and f["value"] == 160
                for v in row["votes"] for f in v["known_facts"]),
        )
        for old,new in zip(row["votes"],parsed["votes"]):
            previous = {(f["option"],f["field"]): f["value"] for f in old["known_facts"]}
            reconstructed = {(f["option"],f["field"]): f["value"] for f in new["known_facts"]}
            read = old["raw"].get("read")
            if not isinstance(read,dict):
                counts["missing_readback"] += 1
                continue
            for option in OPTIONS:
                cells=read.get(option)
                if not isinstance(cells,list):
                    counts["incomplete_readback_rows"] += 1
                    continue
                for field,val in zip(FIELDS,cells):
                    key=option,field
                    if val == previous.get(key,"unknown"):
                        continue
                    if val == reconstructed.get(key,"unknown") and key not in previous:
                        counts["omitted_table_value_supported_by_reparse"] += 1
                    else:
                        counts["other_readback_mismatches"] += 1
                    if key == ("A","price") and val in (160,"160") and a160_wrong:
                        counts["unsupported_160_readback"] += 1
        aggregate.update(counts)
        output.append(dict(id=task.id, first_mention=mentions[0] if mentions else None,
                           mention_turns=len(mentions),
                           exact_tags=sum(EXAMPLE in p for rd in history for p in rd),
                           false_price=a160_wrong, original_structured_requests_with_160=structured_mentions,
                           later_requests_with_160_in_history=later_history_hits, full_vote=row["full"]["vote"], gold=row["gold"],
                           full_read_ok=row["full"]["read_ok"], **counts))
    return dict(archived=original["archived"], exact_replay=original["exact_replay"],
                prompts=[dict(requests=count, contains_example=EXAMPLE in text) for text,count in systems.items()],
                totals=dict(aggregate), rows=output)


if __name__ == "__main__":
    with sqlite3.connect(f"file:{OUTPUT/'ledger.sqlite'}?mode=ro", uri=True) as db:
        print(json.dumps(audit(db), ensure_ascii=False, indent=2))
