"""Run stories 2–4 with grounded ballots, preserving the completed story 1."""
import argparse
from collections import Counter
import fcntl
import json
import sqlite3
import subprocess

from .ballot_grounding import OUTPUT as FIRST_STORY, SOURCE, verify_reply
from .content_qc import audit as content_audit, fake_discuss, readiness
from .experiment import VOTES, encode, evaluate
from .qc import audit as technical_audit
from .runner import Ledger, PLAN, verify_manifest
from .tasks import ARMS, RESERVE

OUTPUT = SOURCE.with_name(f"{SOURCE.name}-grounded-stories-2-4")
COORDINATED_OUTPUT = OUTPUT.with_name(f"{SOURCE.name}-coordinated-stories-2-4")
TASKS = PLAN[1:4]
LIMIT = len(TASKS) * 145
BUDGET = LIMIT * RESERVE


def ballot_scores(rows):
    scores = {4: Counter(), 8: Counter()}
    for row in rows:
        if row["id"] == 1:
            continue
        for arm in ARMS:
            for t, ballots in row["arms"][arm]["ballots"].items():
                out = scores[int(t)]
                for vote in ballots:
                    out["positions"] += 1
                    out["valid"] += vote.get("raw_vote") in VOTES
                    out["exact_read"] += bool(vote.get("evidence_read_ok"))
                    out["constraint_match"] += vote.get("raw_vote") in VOTES and vote["raw_vote"] == vote.get("constraint_vote")
    return {t: dict(count) for t, count in scores.items()}


def report(db, *, coordinated=False):
    technical = technical_audit(db, repaired=True, fact_index=True, stories_expected=3, first_story=2,
                                grounded_ballots=True, coordinated=coordinated)
    records = [json.loads(row) for (row,) in db.execute("SELECT result FROM stories ORDER BY id")]
    original = json.loads((FIRST_STORY/"integrated-story-1.json").read_text())
    combined = records if coordinated else [original, *records]
    return dict(technical=technical, ballot_scores=ballot_scores(records),
                readiness=None if coordinated else readiness(combined), content=content_audit(combined))


def dry(*, coordinated=False):
    for task in TASKS:
        identities = set()
        scripted = fake_discuss(task, sharing=True, fact_index=True)
        def provider(identity, body, logical):
            identities.add(identity)
            if identity[2] == "vote" or coordinated and identity[2] == "baseline":
                current = json.loads(body["messages"][-1]["content"].removeprefix("CURRENT "))
                return {"read": current["options"], "vote": verify_reply({}, current)["expected"]}
            return scripted(identity, body, logical)
        out = evaluate(task, provider, repaired=True, fact_index=True, grounded_ballots=True, coordinated=coordinated)
        assert len(identities) == 145
        assert ballot_scores([out])[8]["exact_read"] == 16
    print(f"Verified {len(TASKS)} dossiers, {LIMIT} planned requests, reserve {BUDGET / 1e6:.6f} yuan")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved-microyuan", type=int)
    parser.add_argument("--notify", action="store_true")
    parser.add_argument("--coordinated", action="store_true")
    args = parser.parse_args()
    verify_manifest()
    if args.approved_microyuan is None:
        dry(coordinated=args.coordinated)
        return
    if not 0 < args.approved_microyuan <= BUDGET:
        parser.error("Budget must fit the three-story limit")
    if not (FIRST_STORY/"integrated-story-1.json").is_file():
        raise RuntimeError("The validated first story is missing")
    from formal import Client, credential
    credential()
    destination = COORDINATED_OUTPUT if args.coordinated else OUTPUT
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (destination/".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with sqlite3.connect(destination/"ledger.sqlite") as db:
            book = Ledger(db, Client()._post, args.approved_microyuan, repaired=True, fact_index=True,
                          request_limit=LIMIT)
            try:
                for task in TASKS:
                    if db.execute("SELECT 1 FROM stories WHERE id=?", (task.number,)).fetchone():
                        continue
                    row = evaluate(task, book.ask, repaired=True, fact_index=True, grounded_ballots=True,
                                   coordinated=args.coordinated)
                    with db:
                        db.execute("INSERT INTO stories VALUES (?,?)", (task.number, encode(row).decode()))
                    print(f"Archived story {task.number}", flush=True)
            finally:
                result = report(db, coordinated=args.coordinated)
                temp = destination/"report.tmp"
                temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
                temp.replace(destination/"report.json")
                print(json.dumps({"technical": result["technical"], "ballot_scores": result["ballot_scores"],
                                  "readiness": result["readiness"]}, ensure_ascii=False), flush=True)
                if args.notify:
                    n = len(result["technical"]["archived_stories"])
                    message = (f"第 2–4 题已归档 {n}/3，付费调用已停止。" if n == 3
                               else f"实验暂停，第 2–4 题已归档 {n}/3。")
                    subprocess.run(["/usr/bin/osascript", "-e", "on run argv", "-e",
                                    'display notification (item 1 of argv) with title "多智能体开发批"',
                                    "-e", "end run", message], check=False)


if __name__ == "__main__":
    main()
