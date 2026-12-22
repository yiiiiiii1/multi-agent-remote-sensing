"""Read-only technical audit of the first four development stories."""
import hashlib
import json
import sqlite3

from .experiment import FACT_PROTOCOL, REPAIR_PROTOCOL, VOTES, encode, evaluate
from .runner import DISCONNECT, OUTPUT, PLAN, verify_manifest
from .tasks import ARMS, RESERVE

FIRST_BATCH = PLAN[:4]
APPROVED = 12_250_000


def audit(db, *, repaired=False, fact_index=False, stories_expected=4,
          first_story=1, grounded_ballots=False, coordinated=False):
    requests = {identity: (fingerprint, cost, reply, body)
                for identity, fingerprint, cost, reply, body in db.execute(
                    "SELECT identity,fingerprint,cost,reply,body FROM requests")}
    has_archive = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='disconnected_attempts'").fetchone()
    archive = (db.execute("SELECT identity,fingerprint,cost,reply,raw FROM disconnected_attempts").fetchall()
               if has_archive else [])
    stories = dict(db.execute("SELECT id, result FROM stories"))
    expected = FIRST_BATCH[first_story-1:first_story-1+stories_expected]
    max_sends = 145 * stories_expected
    max_votes = 32 * stories_expected
    approved = max_sends * RESERVE if fact_index else APPROVED
    problems = []
    seen = set()
    valid_votes = 0
    if set(stories) != {task.number for task in expected}:
        problems.append(f"Expected {stories_expected} complete archives")
    if len(requests) != max_sends:
        problems.append(f"Expected {max_sends} journaled transmissions, got {len(requests)}")
    pending = sum(row[2] is None for row in requests.values())
    if pending:
        problems.append(f"{pending} requests have unsettled receipts")
    for identity, fingerprint, held, reply, raw in archive:
        replacement = requests.get(identity)
        if (identity != encode(DISCONNECT).decode() or reply is not None or raw is not None
                or held <= 0 or replacement is None or replacement[0] != fingerprint):
            problems.append("Invalid disconnect archive or replacement")
    cost = sum(row[1] for row in requests.values()) + sum(row[2] for row in archive)
    if not 0 <= cost <= approved:
        problems.append("Settled cost and outstanding reserve exceed the authorized amount")

    def replay(identity, body, logical):
        key = encode(identity).decode()
        wire = encode(body)
        record = requests.get(key)
        if record is None or record[2] is None:
            raise ValueError(f"No settled record for {identity}")
        if hashlib.sha256(wire).hexdigest() != record[0] or wire.decode() != record[3]:
            raise ValueError(f"Request differs from frozen protocol for {identity}")
        seen.add(key)
        return json.loads(record[2])

    for task in expected:
        if task.number not in stories:
            continue
        try:
            out = evaluate(task, replay, repaired=repaired, fact_index=fact_index,
                           grounded_ballots=grounded_ballots, coordinated=coordinated)
            if encode(out) != encode(json.loads(stories[task.number])):
                problems.append(f"Archived result differs from journal replay for story {task.number}")
            if grounded_ballots:
                valid_votes += sum(b.get("raw_vote") in VOTES for arm in ARMS
                                   for track in out["arms"][arm]["ballots"].values() for b in track)
            else:
                valid_votes += sum(v in VOTES for arm in ARMS for track in out["arms"][arm]["votes"].values() for v in track)
            if out["aggregate"] not in VOTES or out["full"] not in VOTES:
                problems.append(f"An ability control has an invalid vote in story {task.number}")
        except ValueError as e:
            problems.append(str(e))
    if seen != set(requests):
        problems.append("Some journal rows were not reached by exact replay")
    if valid_votes != max_votes:
        problems.append(f"Valid independent votes: {valid_votes}/{max_votes}")
    return dict(status="passed" if not problems else "needs_review", requests=len(requests),
                archived_stories=sorted(stories), pending=pending, cost_microyuan=cost,
                physical_attempts=len(requests) + len(archive), unresolved_originals=len(archive),
                exact_replay_requests=len(seen), valid_shadow_votes=valid_votes, problems=problems)


def main():
    import argparse
    parser = argparse.ArgumentParser()
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument("--repaired", action="store_true")
    variants.add_argument("--fact-index", action="store_true")
    parser.add_argument("--end", type=int, choices=(1, 4), default=4)
    args = parser.parse_args()
    if args.end == 1 and not args.fact_index:
        parser.error("One-story validation applies only to the fact-index variant")
    verify_manifest()
    destination = OUTPUT.with_name(FACT_PROTOCOL) if args.fact_index else (
        OUTPUT.with_name(REPAIR_PROTOCOL) if args.repaired else OUTPUT)
    dbpath = destination / "ledger.sqlite"
    with sqlite3.connect(f"file:{dbpath}?mode=ro", uri=True) as db:
        report = audit(db, repaired=args.repaired or args.fact_index, fact_index=args.fact_index, stories_expected=args.end)
    path = destination / "technical-qc.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    temp.replace(path)
    print(json.dumps(report, ensure_ascii=False))
    return int(report["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
