"""Separate evidence reading from rule application on the archived first story."""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
import re
import sqlite3

from .ballot_recheck import LIMIT, SOURCE, snapshots
from .experiment import VOTES, check_envelope, encode, evaluate
from .facts import FIELDS
from .runner import PLAN, Ledger
from .tasks import ARMS, OPTIONS, RESERVE

OUTPUT = SOURCE.with_name(f"{SOURCE.name}-story1-ballot-grounding")
BUDGET = LIMIT * RESERVE
PROMPT = (
    '这是已经结束讨论后的独立终票。先从最后一条消息的 CURRENT 表逐字复制每个选项的三项值，'
    '按 [报价, 数量, 设备] 顺序。没有记录才用 null，确有数值时必须填该数值，pending 原样保留。'
    '不要因为别人的发言说缺失而把表中已有值改成 null。'
    '再逐个判断选项。存在一个合格选项即可投它，其他选项的信息缺失不构成弃权理由。'
    '只有报价不超预算、数量不少于最低且设备为 confirmed 的选项合格。'
    '其余情况投 ABSTAIN。发送精简 JSON {"read":{"A":[null,null,null],'
    '"B":[null,null,null],"C":[null,null,null]},"vote":"ABSTAIN"}，示例中的值需换成表中实际值。'
)


def request(body):
    view = json.loads(body["messages"][1]["content"])
    data = view["option_evidence"]
    values = {
        option: [None if (cell := data[option][field]) is None else
                 int(cell["value"]) if field != "equipment" else cell["value"]
                 for field in FIELDS] for option in OPTIONS
    }
    limits = re.search(r"至多 (\d+) 元，至少需要 (\d+) 个", view["public"])
    if not limits:
        raise ValueError("Missing authoritative task constraints")
    budget, capacity = map(int, limits.groups())
    current = dict(fields=FIELDS, options=values, budget_limit=budget, minimum_capacity=capacity)
    messages = (dict(role="system", content=PROMPT), body["messages"][1],
                dict(role="user", content="CURRENT " + encode(current).decode()))
    revised = dict(body, messages=messages)
    check_envelope(revised, repaired=True, fact_index=True)
    return revised, current


def verify_reply(reply, current):
    readings = reply.get("read")
    table = current["options"]
    read_ok = isinstance(readings, dict) and encode(readings) == encode(table)
    feasible = [option for option, (price, capacity, equipment) in table.items()
                if type(price) is int and price <= current["budget_limit"]
                and type(capacity) is int and capacity >= current["minimum_capacity"]
                and equipment == "confirmed"]
    if len(feasible) > 1:
        raise ValueError("Diagnostic snapshot has multiple supported choices")
    expected = feasible[0] if feasible else "ABSTAIN"
    vote = reply.get("vote")
    return dict(read_ok=read_ok, correct=vote == expected, vote=vote if vote in VOTES else None,
                expected=expected)


def verify_integrated():
    """Reassemble story 1 from the two exact journals, without a provider."""
    original = sqlite3.connect(f"file:{SOURCE/'ledger.sqlite'}?mode=ro", uri=True)
    measurement = sqlite3.connect(f"file:{OUTPUT/'ledger.sqlite'}?mode=ro", uri=True)
    seen = set()

    def replay(identity, body, logical):
        db = measurement if identity[2] == "vote" else original
        key = encode(identity).decode()
        found = db.execute("SELECT fingerprint,reply FROM requests WHERE identity=?", (key,)).fetchone()
        if found is None or found[1] is None:
            raise RuntimeError(f"Missing completed reply for {key}")
        if found[0] != hashlib.sha256(encode(body)).hexdigest():
            raise RuntimeError(f"Request changed for {key}")
        seen.add(key)
        return json.loads(found[1])

    try:
        result = evaluate(PLAN[0], replay, repaired=True, fact_index=True, grounded_ballots=True)
    finally:
        original.close()
        measurement.close()
    if len(seen) != 145:
        raise RuntimeError("Incomplete reassembly")
    for arm in ARMS:
        track = result["arms"][arm]
        if (track["votes"][4] != ("ABSTAIN",) * 4 or track["votes"][8] != (result["gold"],) * 4
                or any(not b.get("evidence_read_ok") for ballots in track["ballots"].values() for b in ballots)):
            raise RuntimeError(f"Grounding criterion did not pass for {arm}")
    path = OUTPUT/"integrated-story-1.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)
    print("Integrated replay passed: 145 request hashes, 32 grounded ballots, zero new requests.")


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--approved-microyuan", type=int)
    mode.add_argument("--verify-integrated", action="store_true")
    args = parser.parse_args()
    if args.verify_integrated:
        return verify_integrated()
    rows = [(key, *request(body)) for key, body, _ in snapshots()]
    if args.approved_microyuan is None:
        for key, _, current in rows:
            t = key[3]
            assert current["options"]["B"][1] == 18
            assert current["options"]["B"][2] == "confirmed" if t == 8 else current["options"]["B"][2] != "confirmed"
            assert verify_reply({"read": current["options"], "vote": "B"}, current)["correct"] == (t == 8)
        print(f"Verified {len(rows)} frozen snapshots; upper reserve {BUDGET/1_000_000:.6f} yuan")
        return
    if not 0 < args.approved_microyuan <= BUDGET:
        parser.error("The one-story measurement budget cap is 0.675840 yuan")
    from formal import Client, credential
    credential()
    OUTPUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (OUTPUT/".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with sqlite3.connect(OUTPUT/"ledger.sqlite") as db:
            ledger = Ledger(db, Client()._post, args.approved_microyuan, repaired=True, fact_index=True,
                            request_limit=LIMIT)
            records = []
            counts = {4: Counter(), 8: Counter()}
            for key, body, current in rows:
                reply = ledger.ask(key, body, key[1:])
                info = verify_reply(reply, current)
                _, arm, _, tick, seat = key
                records.append(dict(arm=arm, round=tick, seat=seat+1, reply=reply, **info))
                counts[tick].update(total=1, correct=info["correct"], exact_read=info["read_ok"])
            cost = db.execute("SELECT SUM(cost) FROM requests").fetchone()[0]
    result = dict(requests=len(records), cost_microyuan=cost, summary=counts, ballots=records)
    temp = OUTPUT/"result.tmp"
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    temp.replace(OUTPUT/"result.json")
    print(json.dumps(dict(requests=len(records), cost_microyuan=cost, summary=counts), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
