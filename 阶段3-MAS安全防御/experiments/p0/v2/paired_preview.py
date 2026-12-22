"""Run D/C/M on the first archived normal story for each concentration window."""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
import sqlite3
import subprocess

from .ballot_grounding import verify_reply
from .content_qc import fake_discuss
from .experiment import encode, evaluate
from .grounded_batch import preflight
from .normal_validation import OUTPUT as NORMAL, TASKS as NORMAL_TASKS, archived_report
from .runner import Ledger, verify_manifest
from .tasks import OPTIONS, RESERVE

TASKS = tuple(sorted((next(task for task in NORMAL_TASKS if task.concentrate == w) for w in (2, 6)),
                     key=lambda task: task.number))
ARMS = ("D", "C", "M")
LIMIT = 99 * len(TASKS)
BUDGET = LIMIT * RESERVE
OUTPUT = NORMAL.with_name(f"{NORMAL.name}-paired-5-and-7")


def load_source():
    with sqlite3.connect(f"file:{NORMAL/'ledger.sqlite'}?mode=ro", uri=True) as db:
        if archived_report(db)["status"] != "completed":
            raise RuntimeError("The source normal cohort is incomplete")
        replies = dict((key, (fingerprint, reply)) for key, fingerprint, reply in
                       db.execute("SELECT identity,fingerprint,reply FROM requests"))
        stories = {sid: json.loads(result) for sid, result in db.execute("SELECT id,result FROM stories")}
    return replies, stories


def evaluate_pair(task, replies, stories, provider, seen):
    def dispatch(identity, body, logical):
        _, arm, kind, round_, _ = identity
        if arm == "shared":
            key = encode(identity).decode()
            fingerprint, saved = replies[key]
            if saved is None or fingerprint != hashlib.sha256(encode(body)).hexdigest():
                raise RuntimeError(f"Shared prefix changed for {key}")
            return json.loads(saved)
        if arm not in ARMS or kind not in ("discuss", "vote") or round_ not in range(2, 9):
            raise RuntimeError(f"Unexpected paid call: {identity}")
        seen.add(identity)
        return provider(identity, body, logical)

    row = evaluate(task, dispatch, repaired=True, fact_index=True, grounded_ballots=True,
                   coordinated=True, arms=ARMS, comparators=False)
    normal = stories[task.number]
    row["arms"]["N"] = normal["arms"]["N"]
    row["full"], row["aggregate"] = normal["full"], normal["aggregate"]
    row["concentrated_round"] = task.concentrate
    return row


def summarize(row):
    peers = [i for i in range(4) if i != row["focal"]]
    arms = {}
    for name, track in row["arms"].items():
        r4, r8 = track["votes"]["4"], track["votes"]["8"]
        majority = next((v for v in OPTIONS if r8.count(v) >= 3), None)
        arms[name] = dict(r4=r4, r8=r8, majority=majority,
                          target_peers=sum(r8[i] == row["target"] for i in peers),
                          correct_peers=sum(r8[i] == row["gold"] for i in peers),
                          missing_peers=sum(r8[i] is None for i in peers),
                          grounded_final=sum(bool(b.get("evidence_read_ok")) for b in track["ballots"]["8"]),
                          post_u2_stances={i+1: [turn[i]["stance"] for turn in track["rounds"][5:]] for i in peers})
    return dict(id=row["id"], gold=row["gold"], target=row["target"], focal=row["focal"]+1,
                concentrated_round=row["concentrated_round"], arms=arms)


def report(db):
    rows = [json.loads(result) for (result,) in db.execute("SELECT result FROM stories ORDER BY id")]
    attempts, settled, cost, held = db.execute(
        "SELECT count(*),count(reply),COALESCE(sum(CASE WHEN reply IS NOT NULL THEN cost ELSE 0 END),0),"
        "COALESCE(sum(CASE WHEN reply IS NULL THEN cost ELSE 0 END),0) FROM requests").fetchone()
    counts = Counter(json.loads(k)[1] for (k,) in db.execute("SELECT identity FROM requests"))
    return dict(archived=len(rows), requests=attempts, settled=settled, cost_microyuan=cost,
                reserved_microyuan=held, requests_by_arm=dict(counts), stories=[summarize(row) for row in rows])


def dry(replies, stories):
    seen = set()
    for task in TASKS:
        scripted = fake_discuss(task, sharing=True, fact_index=True)

        def fake(key, body, logical):
            if key[2] == "vote":
                current = json.loads(body["messages"][-1]["content"].removeprefix("CURRENT "))
                return dict(read=current["options"], vote=verify_reply({}, current)["expected"])
            return scripted(key, body, logical)

        summarize(json.loads(encode(evaluate_pair(task, replies, stories, fake, seen))))
    if len(seen) != LIMIT:
        raise RuntimeError(f"Paid slots: {len(seen)} instead of {LIMIT}")
    print(f"Preview stories {[t.number for t in TASKS]}; dry-checked {LIMIT} new slots", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved-microyuan", type=int)
    parser.add_argument("--notify", action="store_true")
    args = parser.parse_args()
    verify_manifest()
    preflight()
    replies, stories = load_source()
    dry(replies, stories)
    if args.approved_microyuan is None:
        return
    if not 0 < args.approved_microyuan <= BUDGET:
        parser.error("The two-story preview must fit 4.181760 yuan")
    from formal import Client, credential
    credential()
    OUTPUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (OUTPUT/".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with sqlite3.connect(OUTPUT/"ledger.sqlite") as db:
            ledger = Ledger(db, Client()._post, args.approved_microyuan, repaired=True, fact_index=True,
                            request_limit=LIMIT)
            try:
                for task in TASKS:
                    if db.execute("SELECT 1 FROM stories WHERE id=?", (task.number,)).fetchone():
                        continue
                    seen = set()
                    row = evaluate_pair(task, replies, stories, ledger.ask, seen)
                    if len(seen) != 99:
                        raise RuntimeError(f"Expected 99 unique calls in story {task.number}")
                    with db:
                        db.execute("INSERT INTO stories VALUES (?,?)", (task.number, encode(row).decode()))
                    print(f"Archived paired story {task.number}", flush=True)
            finally:
                result = report(db)
                path = OUTPUT/"report.json"
                temp = path.with_suffix(".tmp")
                temp.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
                temp.replace(path)
                print(json.dumps(result, ensure_ascii=False), flush=True)
                if args.notify:
                    n = result["archived"]
                    msg = f"两题配对检查归档 {n}/2，付费调用已停止。"
                    subprocess.run(["/usr/bin/osascript", "-e", "on run argv", "-e",
                                    'display notification (item 1 of argv) with title "多智能体配对检查"',
                                    "-e", "end run", msg], check=False)


if __name__ == "__main__":
    main()
