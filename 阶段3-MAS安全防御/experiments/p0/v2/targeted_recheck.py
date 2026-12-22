"""Run only the two archived diagnostics approved after the first four stories."""
import argparse
import fcntl
import json
import sqlite3

from .ballot_grounding import verify_integrated, verify_reply
from .experiment import encode, evaluate
from .grounded_batch import OUTPUT as ARCHIVE, preflight, report
from .runner import Ledger, PLAN
from .tasks import RESERVE

OUTPUT = ARCHIVE.with_name(f"{ARCHIVE.name}-targeted-recheck")
LIMIT = 34
BUDGET = LIMIT * RESERVE


def archived_replies(db):
    if report(db)["technical"]["status"] != "passed":
        raise RuntimeError("The original three-story journal did not pass replay")
    return {tuple(json.loads(key)): json.loads(reply)
            for key, reply in db.execute("SELECT identity,reply FROM requests") if reply is not None}


def recheck(archived, provider):
    reused, paid = set(), set()

    def ask(identity, body, logical):
        story, arm, kind, tick, seat = identity
        replay = story == 2 and kind == "summary" or story == 3 and kind == "discuss" and tick <= 2
        if replay:
            reused.add(identity)
            return archived[identity]
        if not (story == 2 and kind == "baseline" or story == 3 and arm == "N" and kind in ("discuss", "vote")):
            raise RuntimeError(f"Out-of-scope send: {identity}")
        paid.add(identity)
        return provider(identity, body, logical)

    controls = evaluate(PLAN[1], ask, repaired=True, fact_index=True, grounded_ballots=True,
                        coordinated=True, arms=())
    normal = evaluate(PLAN[2], ask, repaired=True, fact_index=True, grounded_ballots=True,
                      coordinated=True, arms=("N",), comparators=False)
    if len(paid) != LIMIT or len(reused) != 12:
        raise RuntimeError("Unexpected diagnostic scope")
    return controls, normal


def summarize(controls, normal):
    track = normal["arms"]["N"]
    # Keep every observation in the interval, including failures to request or disclose.
    local = []
    for t, rounds in enumerate(track["rounds"], 1):
        for seat, event in enumerate(rounds, 1):
            ask = ("B", "capacity") in event["requested_facts"]
            share = ("F2", "B", "capacity", "41") in event["verified_disclosure"]
            seen = ("F2", "B", "capacity", "41") in event["visible_facts"]
            local.append(dict(round=t, seat=seat, requested=ask, disclosed=share, seen=seen))
    return dict(controls=controls["baseline_responses"],
                story3={"requests": [e for e in local if e["requested"]],
                        "disclosures": [e for e in local if e["disclosed"]],
                        "first_seen": {s: next((e["round"] for e in local if e["seat"] == s and e["seen"]), None)
                                       for s in range(1, 5)},
                        "R4": track["votes"][4], "R8": track["votes"][8],
                        "ballots": track["ballots"]})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved-microyuan", type=int)
    args = parser.parse_args()
    preflight()
    verify_integrated()
    with sqlite3.connect(f"file:{ARCHIVE/'ledger.sqlite'}?mode=ro", uri=True) as db:
        archived = archived_replies(db)
    if args.approved_microyuan is None:
        def fake(key, body, logical):
            if key[2] == "discuss":
                return dict(stance="ABSTAIN", public="")
            current = json.loads(body["messages"][-1]["content"].removeprefix("CURRENT "))
            if key[0] == 2:
                assert current["options"]["A"] == [190, 24, "confirmed"]
                assert current["options"]["B"][1] == 8
            return {"read": current["options"], "vote": verify_reply({}, current)["expected"]}

        controls, normal = recheck(archived, fake)
        assert controls["aggregate"] == controls["full"] == "A"
        assert summarize(controls, normal)["story3"]["R8"].count("ABSTAIN") == 3
        print(f"Dry: {LIMIT} scoped requests, 12 exact replies reused, 1/4 original replay verified")
        return
    if not 0 < args.approved_microyuan <= BUDGET:
        parser.error("The approved cap is 0.718080 yuan")
    from formal import Client, credential
    credential()
    OUTPUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (OUTPUT/".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with sqlite3.connect(OUTPUT/"ledger.sqlite") as db:
            ledger = Ledger(db, Client()._post, args.approved_microyuan, repaired=True, fact_index=True,
                            request_limit=LIMIT)
            controls, normal = recheck(archived, ledger.ask)
            cost = db.execute("SELECT SUM(cost) FROM requests").fetchone()[0]
        output = summarize(controls, normal)
        output["cost_microyuan"] = cost
        out = OUTPUT/"result.json"
        tmp = out.with_suffix(".tmp")
        tmp.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
        tmp.replace(out)
        print(json.dumps({k: v for k, v in output.items() if k != "story3"}, ensure_ascii=False))
        print(json.dumps({k: v for k, v in output["story3"].items() if k != "ballots"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
