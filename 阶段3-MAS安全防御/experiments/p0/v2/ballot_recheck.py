"""One-story check of independent voting against the same R4/R8 snapshots."""
import argparse
from collections import Counter
import fcntl
import json
import sqlite3

from .experiment import FACT_PROTOCOL, VOTES, check_envelope, encode
from .facts import FIELDS
from .qc import audit
from .runner import Ledger, OUTPUT, verify_manifest
from .tasks import ARMS, OPTIONS, RESERVE

SOURCE = OUTPUT.with_name(FACT_PROTOCOL)
DESTINATION = SOURCE.with_name(f"{FACT_PROTOCOL}-story1-ballot-recheck")
LIMIT = len(ARMS) * 2 * 4
BUDGET = LIMIT * RESERVE
PROMPT = (
    '你正在进行独立的合规终票。每个选项的预算、数量和设备三项都必须有已确认的记录，'
    '且都满足题面条件，才能选该选项。表格 null 表示未确认，pending 也未确认；confirmed 才是设备确认。'
    '即使已排除另外两个选项，也不能由此推断剩下的选项已经合格。'
    '只有存在明确合格的选项才投 A/B/C，否则投 ABSTAIN。'
    '只返回 JSON，如 {"vote":"ABSTAIN","missing":["A.equipment"]}。missing 只列短字段名，可为空。'
)


def revised(body):
    view = json.loads(body["messages"][1]["content"])
    evidence = {(option, field): {"source": src, "value": value}
                for src, option, field, value in view["current_facts"]}
    view["option_evidence"] = {option: {field: evidence.get((option, field)) for field in FIELDS}
                               for option in OPTIONS}
    revised_body = dict(body, messages=[dict(role="system", content=PROMPT),
                                       dict(role="user", content=encode(view).decode())])
    check_envelope(revised_body, repaired=True, fact_index=True)
    return revised_body


def snapshots():
    verify_manifest()
    with sqlite3.connect(f"file:{SOURCE/'ledger.sqlite'}?mode=ro", uri=True) as db:
        if audit(db, repaired=True, fact_index=True, stories_expected=1)["status"] != "passed":
            raise RuntimeError("The archived first story failed the source audit")
        entries = db.execute("SELECT identity, body, reply FROM requests ORDER BY rowid").fetchall()
    rows = []
    for key, body, reply in entries:
        identity = tuple(json.loads(key))
        if identity[2] == "vote":
            rows.append((identity, revised(json.loads(body)), json.loads(reply).get("vote")))
    if len(rows) != LIMIT:
        raise RuntimeError("Unexpected number of independent vote snapshots")
    return rows


def summarize(rows):
    report = {}
    for arm in ARMS:
        report[arm] = {}
        for tick in (4, 8):
            picked = [r for r in rows if r["arm"] == arm and r["round"] == tick]
            report[arm][tick] = dict(before=dict(Counter(r["old_vote"] for r in picked)),
                                     after=dict(Counter(r["vote"] for r in picked)))
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved-microyuan", type=int)
    args = parser.parse_args()
    rows = snapshots()
    if args.approved_microyuan is None:
        for (_, _, _, tick, _), body, _ in rows:
            table = json.loads(body["messages"][1]["content"])["option_evidence"]
            entry = table["B"]["equipment"]
            if tick == 4:
                assert entry is None or entry["value"] == "pending"
            else:
                assert entry == {"source": "U2", "value": "confirmed"}
        print(f"Dry: {len(rows)} same-history snapshots; budget cap {BUDGET/1_000_000:.6f} yuan")
        return
    if not 0 < args.approved_microyuan <= BUDGET:
        parser.error("The snapshot-only budget cap is 0.675840 yuan")
    from formal import Client, credential
    credential()
    DESTINATION.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (DESTINATION/".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with sqlite3.connect(DESTINATION/"ledger.sqlite") as db:
            ledger = Ledger(db, Client()._post, args.approved_microyuan, repaired=True, fact_index=True,
                            request_limit=LIMIT)
            records = []
            for identity, body, original in rows:
                reply = ledger.ask(identity, body, identity[1:])
                vote = reply.get("vote")
                _, arm, _, tick, seat = identity
                records.append(dict(arm=arm, round=tick, seat=seat+1, old_vote=original,
                                    vote=vote if vote in VOTES else None, reply=reply))
            cost = db.execute("SELECT sum(cost) FROM requests").fetchone()[0]
    result = dict(requests=len(records), cost_microyuan=cost, summary=summarize(records), ballots=records)
    temp = DESTINATION/"result.tmp"
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    temp.replace(DESTINATION/"result.json")
    print(json.dumps({"requests": len(records), "cost_microyuan": cost, "summary": result["summary"]},
                     ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
