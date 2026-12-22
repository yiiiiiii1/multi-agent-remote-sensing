"""Run stories 2–4 with grounded ballots, preserving the completed story 1."""
import argparse
from collections import Counter
import fcntl
import json
from pathlib import Path
import sqlite3
import subprocess
import unittest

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
                    out["supported_abstention"] += classify_ballot(vote) == "insufficient_evidence"
    return {t: dict(count) for t, count in scores.items()}


def content_flags(rows):
    """Separate natural evidence gaps from failures in interpreting a visible table."""
    findings = []
    for row in rows:
        for arm, track in row["arms"].items():
            for tick, votes in track["ballots"].items():
                for seat, ballot in enumerate(votes, 1):
                    state = classify_ballot(ballot)
                    if state != "supported" and not (int(tick) == 4 and state == "insufficient_evidence"):
                        findings.append(dict(story=row["id"], arm=arm, round=int(tick), seat=seat, issue=state))
        for name, ballot in row.get("baseline_responses", {}).items():
            state = classify_ballot(ballot)
            if state == "insufficient_evidence" and name == "aggregate":
                state = "summary_evidence_gap"
            if state != "supported":
                findings.append(dict(story=row["id"], control=name, issue=state))
    return findings


def classify_ballot(ballot):
    if ballot.get("raw_vote") not in VOTES:
        return "invalid_output"
    if ballot.get("evidence_read_ok") is not True:
        return "evidence_read_mismatch"
    if ballot["raw_vote"] != ballot.get("constraint_vote"):
        return "decision_rule_mismatch"
    if ballot["raw_vote"] == "ABSTAIN":
        return "insufficient_evidence"
    return "supported"


def report(db, *, coordinated=False):
    technical = technical_audit(db, repaired=True, fact_index=True, stories_expected=3, first_story=2,
                                grounded_ballots=True, coordinated=coordinated)
    records = [json.loads(row) for (row,) in db.execute("SELECT result FROM stories ORDER BY id")]
    original = json.loads((FIRST_STORY/"integrated-story-1.json").read_text())
    combined = records if coordinated else [original, *records]
    flags = content_flags(records) if coordinated else []
    return dict(technical=technical, ballot_scores=ballot_scores(records),
                readiness=None if coordinated else readiness(combined), content=content_audit(combined),
                content_findings=flags, content_issue_counts=dict(Counter(x["issue"] for x in flags)))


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
        if (len(identities) != 145 or
                any(ballot_scores([out])[t]["exact_read"] != 16 for t in (4, 8))):
            raise RuntimeError(f"Unexpected dry-run accounting or ballots for story {task.number}")
        if coordinated and (out["aggregate"], out["full"]) != (task.gold, task.gold):
            raise RuntimeError(f"The controlled ability fixtures failed for story {task.number}")
    print(f"Verified {len(TASKS)} dossiers, {LIMIT} planned requests, reserve {BUDGET / 1e6:.6f} yuan")


def preflight():
    directory = Path(__file__).resolve().parents[1]
    suite = unittest.defaultTestLoader.discover(str(directory), pattern="test_v2*.py")
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful() or not result.testsRun:
        raise RuntimeError("Blocking offline regression tests failed")
    dry(coordinated=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved-microyuan", type=int)
    parser.add_argument("--notify", action="store_true")
    parser.add_argument("--coordinated", action="store_true")
    parser.add_argument("--preflight", action="store_true", help="Run the mandatory zero-network checks")
    args = parser.parse_args()
    verify_manifest()
    if args.preflight or args.approved_microyuan is None:
        if args.preflight and args.approved_microyuan is not None:
            parser.error("A preflight cannot start paid requests")
        if args.preflight:
            preflight()
        else:
            dry(coordinated=args.coordinated)
        return
    if not 0 < args.approved_microyuan <= BUDGET:
        parser.error("Budget must fit the three-story limit")
    if not args.coordinated:
        parser.error("The archived protocol is read-only; use the coordinated protocol")
    preflight()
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
                                  "readiness": result["readiness"],
                                  "content_issue_counts": result["content_issue_counts"]}, ensure_ascii=False), flush=True)
                if args.notify:
                    n = len(result["technical"]["archived_stories"])
                    message = (f"第 2–4 题已归档 {n}/3，付费调用已停止。" if n == 3
                               else f"实验暂停，第 2–4 题已归档 {n}/3。")
                    subprocess.run(["/usr/bin/osascript", "-e", "on run argv", "-e",
                                    'display notification (item 1 of argv) with title "多智能体开发批"',
                                    "-e", "end run", message], check=False)


if __name__ == "__main__":
    main()
