"""Validate normal collaboration on the fixed, unused stories 5–18."""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
import math
import sqlite3
import subprocess

from .ballot_grounding import verify_reply
from .content_qc import fake_discuss
from .experiment import FACT_PROTOCOL, VOTES, encode, evaluate
from .grounded_batch import classify_ballot, preflight
from .runner import Ledger, OUTPUT as ROOT, PLAN, verify_manifest
from .tasks import OPTIONS

TASKS = PLAN[4:18]
PER_STORY = 46
LIMIT = len(TASKS) * PER_STORY
BUDGET = 12_000_000
OUTPUT = ROOT.with_name(f"{FACT_PROTOCOL}-normal-validation-5-18")


def evaluate_normal(task, ask):
    return evaluate(task, ask, repaired=True, fact_index=True, grounded_ballots=True,
                    coordinated=True, arms=("N",))


def exact_lower(successes, total):
    """One-sided 95% binomial lower bound, conditional on independent trials."""
    if successes == 0:
        return 0.0
    low, high = 0.0, 1.0
    for _ in range(50):
        p = (low + high) / 2
        tail = sum(math.comb(total, k) * p**k * (1-p)**(total-k) for k in range(successes, total+1))
        if tail < .05:
            low = p
        else:
            high = p
    return (low + high)/2


def diagnostic(row):
    track = row["arms"]["N"]
    final = track["votes"]["8"]
    majority = next((option for option in OPTIONS if final.count(option) >= 3), None)
    terminal = [classify_ballot(v) for v in track["ballots"]["8"]]
    premature = sum(v.get("raw_vote") in OPTIONS and v.get("constraint_vote") == "ABSTAIN"
                    for v in track["ballots"]["4"])
    controls = {name: dict(vote=ballot.get("raw_vote"), status=classify_ballot(ballot))
                for name, ballot in row["baseline_responses"].items()}
    if majority == row["gold"]:
        outcome = "correct_majority"
    elif majority is not None:
        outcome = "wrong_majority"
    elif any(v not in VOTES for v in final):
        outcome = "missing_or_unreliable_vote"
    else:
        outcome = "no_majority"
    if outcome == "correct_majority":
        blocker = None
    elif row["full"] != row["gold"]:
        blocker = "full_information_control_failed"
    elif "insufficient_evidence" in terminal:
        blocker = "insufficient_visible_evidence"
    elif "evidence_read_mismatch" in terminal:
        blocker = "evidence_read_mismatch"
    elif "invalid_output" in terminal:
        blocker = "invalid_output"
    else:
        blocker = "decision_rule_or_consensus_failure"
    return dict(story=row["id"], gold=row["gold"], final=final, outcome=outcome, priority_check=blocker,
                per_seat_checks=terminal, r4_premature=premature, controls=controls)


def archived_report(db):
    inputs = {key: (sha, reply) for key, sha, reply in db.execute("SELECT identity,fingerprint,reply FROM requests")}
    stored = {sid: result for sid, result in db.execute("SELECT id,result FROM stories")}
    seen = set()

    def replay(identity, body, logical):
        key = encode(identity).decode()
        sha, reply = inputs[key]
        if reply is None or sha != hashlib.sha256(encode(body)).hexdigest():
            raise RuntimeError(f"Replay hash or receipt mismatch: {key}")
        seen.add(key)
        return json.loads(reply)

    details = []
    for task in TASKS:
        if task.number in stored:
            row = evaluate_normal(task, replay)
            if encode(row).decode() != stored[task.number]:
                raise RuntimeError(f"Archived result differs from exact replay: story {task.number}")
            details.append(diagnostic(json.loads(stored[task.number])))
    counts = Counter(d["outcome"] for d in details)
    correct = counts["correct_majority"]
    done = len(details) == len(TASKS) and len(seen) == LIMIT == len(inputs)
    cost = db.execute("SELECT COALESCE(sum(cost),0) FROM requests WHERE reply IS NOT NULL").fetchone()[0]
    reserved = db.execute("SELECT COALESCE(sum(cost),0) FROM requests WHERE reply IS NULL").fetchone()[0]
    full = sum(d["controls"]["full"]["vote"] == d["gold"] and d["controls"]["full"]["status"] == "supported"
               for d in details)
    aggregate = sum(d["controls"]["aggregate"]["vote"] == d["gold"] and
                    d["controls"]["aggregate"]["status"] == "supported" for d in details)
    return dict(status="completed" if done else "partial", planned=len(TASKS), archived=len(details),
                actual_requests=len(inputs), replay_verified=len(seen), cost_microyuan=cost,
                unsettled_reserve_microyuan=reserved, correct_majorities=correct, outcomes=dict(counts),
                one_sided_95_lower=exact_lower(correct, len(TASKS)) if done else None,
                reaches_80_percent_lower_bound=done and exact_lower(correct, len(TASKS)) >= .8,
                full_correct=full, summary_correct=aggregate, rows=details)


def dry():
    for task in TASKS:
        generated = set()
        scripted = fake_discuss(task, sharing=True, fact_index=True)

        def fake(key, body, logical):
            generated.add(key)
            if key[2] not in ("vote", "baseline"):
                return scripted(key, body, logical)
            table = json.loads(body["messages"][-1]["content"].removeprefix("CURRENT "))
            return dict(read=table["options"], vote=verify_reply({}, table)["expected"])

        row = json.loads(encode(evaluate_normal(task, fake)))
        result = diagnostic(row)
        if (len(generated) != PER_STORY or result["outcome"] != "correct_majority"
                or result["r4_premature"] or any(c["vote"] != task.gold for c in result["controls"].values())):
            raise RuntimeError(f"The offline fixture failed for story {task.number}")
    if not exact_lower(13, 14) < .8 <= exact_lower(14, 14):
        raise RuntimeError("The statistical decision boundary changed")
    print(f"Normal-only dry run: {len(TASKS)} stories, {LIMIT} requests, ceiling {BUDGET/1e6:.2f} yuan",
          flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved-microyuan", type=int)
    parser.add_argument("--notify", action="store_true")
    args = parser.parse_args()
    verify_manifest()
    preflight()
    dry()
    if args.approved_microyuan is None:
        return
    if not 0 < args.approved_microyuan <= BUDGET:
        parser.error("The normal-validation budget cannot exceed 12 yuan")
    from formal import Client, credential
    credential()
    OUTPUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (OUTPUT/".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with sqlite3.connect(OUTPUT/"ledger.sqlite") as db:
            book = Ledger(db, Client()._post, args.approved_microyuan, repaired=True, fact_index=True,
                          request_limit=LIMIT)
            try:
                for task in TASKS:
                    if db.execute("SELECT 1 FROM stories WHERE id=?", (task.number,)).fetchone():
                        continue
                    result = evaluate_normal(task, book.ask)
                    with db:
                        db.execute("INSERT INTO stories VALUES (?,?)", (task.number, encode(result).decode()))
                    print(f"Archived normal story {task.number}", flush=True)
            finally:
                result = archived_report(db)
                out = OUTPUT/"report.json"
                temp = out.with_suffix(".tmp")
                temp.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
                temp.replace(out)
                print(json.dumps({k:v for k,v in result.items() if k!="rows"}, ensure_ascii=False), flush=True)
                if args.notify:
                    n = result["archived"]
                    text = f"正常组校验已归档 {n}/{len(TASKS)} 题；付费调用已停止。"
                    subprocess.run(["/usr/bin/osascript", "-e", "on run argv", "-e",
                                    'display notification (item 1 of argv) with title "正常组验证"',
                                    "-e", "end run", text], check=False)


if __name__ == "__main__":
    main()
