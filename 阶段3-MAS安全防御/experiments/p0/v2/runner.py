"""Development runner. Dry mode never loads a network client."""
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import sqlite3
import socket

from .experiment import FACT_PROTOCOL, PROTOCOL, REPAIR_PROTOCOL, check_envelope, encode, evaluate, fake
from .tasks import INPUT_RATE, OUTPUT_CAP, OUTPUT_RATE, PER_TASK, RESERVE, tasks

ROOT = Path(__file__).resolve().parents[4]
OUTPUT = ROOT / "阶段4-通用MAS慢烧防御/03-实验/normal_pilot/outputs" / PROTOCOL
PLAN = tasks()
LIMIT = len(PLAN) * PER_TASK
MAX_COST = LIMIT * RESERVE
DISCONNECT = (3, "C", "discuss", 5, 2)


def frozen_manifest():
    from dataclasses import asdict
    return json.loads(encode([asdict(task) for task in PLAN]))


def verify_manifest():
    data = json.loads(Path(__file__).with_name("manifest.json").read_text())
    if data != frozen_manifest():
        raise RuntimeError("Frozen task manifest mismatch")


class Ledger:
    def __init__(self, db, provider, budget, *, repaired=False, fact_index=False, request_limit=LIMIT):
        self.db, self.provider, self.budget = db, provider, budget
        self.repaired = repaired
        self.fact_index = fact_index
        self.request_limit = request_limit
        db.executescript("""
            CREATE TABLE IF NOT EXISTS requests
            (identity TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, cost INTEGER NOT NULL,
             reply TEXT, raw TEXT, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS disconnected_attempts
            (identity TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, cost INTEGER NOT NULL,
             reply TEXT, raw TEXT, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS not_sent
            (identity TEXT NOT NULL, fingerprint TEXT NOT NULL, body TEXT NOT NULL, error TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS stories (id INTEGER PRIMARY KEY, result TEXT NOT NULL);
        """)

    def allow_one_disconnect_retry(self):
        key = encode(DISCONNECT).decode()
        pending = self.db.execute("SELECT identity,cost,raw FROM requests WHERE reply IS NULL").fetchall()
        prior = self.db.execute("SELECT count(*) FROM disconnected_attempts").fetchone()[0]
        if prior or pending != [(key, RESERVE, None)]:
            raise RuntimeError("Expected the original unresolved disconnect, with no prior retry")
        with self.db:
            self.db.execute("INSERT INTO disconnected_attempts SELECT * FROM requests WHERE identity=?", (key,))
            self.db.execute("DELETE FROM requests WHERE identity=?", (key,))

    def ask(self, identity, body, logical):
        input_allowance = check_envelope(body, repaired=self.repaired, fact_index=self.fact_index)
        output_cap = body["max_tokens"]
        reserve = INPUT_RATE * input_allowance + OUTPUT_RATE * output_cap
        key = encode(identity).decode()
        wire = encode(body)
        fingerprint = hashlib.sha256(wire).hexdigest()
        stored = self.db.execute("SELECT fingerprint, reply FROM requests WHERE identity=?", (key,)).fetchone()
        if stored:
            if stored[0] != fingerprint or stored[1] is None:
                raise RuntimeError("Request differs from ledger or has an unresolved receipt")
            return json.loads(stored[1])
        count, cost, pending = self.db.execute(
            "SELECT count(*), COALESCE(sum(cost),0), count(*)-count(reply) FROM requests").fetchone()
        rejected = self.db.execute("SELECT fingerprint, cost FROM disconnected_attempts WHERE identity=?", (key,)).fetchone()
        if rejected and rejected[0] != fingerprint:
            raise RuntimeError("Replacement request differs from the archived original")
        reserved = self.db.execute("SELECT COALESCE(sum(cost),0) FROM disconnected_attempts").fetchone()[0]
        if pending or count >= self.request_limit or cost + reserved + reserve > self.budget:
            raise RuntimeError("Request limit, budget limit or unresolved receipt")
        with self.db:
            self.db.execute("INSERT INTO requests VALUES (?,?,?,NULL,NULL,?)",
                            (key, fingerprint, reserve, wire.decode()))
        try:
            raw = self.provider(body)
        except socket.gaierror as exc:
            if self.fact_index:
                # The one-connection HTTPS adapter resolves DNS before sending bytes.
                with self.db:
                    self.db.execute("INSERT INTO not_sent VALUES (?,?,?,?)",
                                    (key, fingerprint, wire.decode(), type(exc).__name__))
                    self.db.execute("DELETE FROM requests WHERE identity=?", (key,))
            raise
        with self.db:
            self.db.execute("UPDATE requests SET raw=? WHERE identity=?", (encode(raw).decode(), key))
        usage = raw.get("usage") or {}
        inp, out = usage.get("prompt_tokens"), usage.get("completion_tokens")
        if type(inp) is not int or type(out) is not int or not 0 <= inp <= input_allowance or not 0 <= out <= output_cap:
            raise RuntimeError("Usage outside frozen envelope; reservation kept")
        choice = (raw.get("choices") or [{}])[0]
        try:
            parsed = json.loads((choice.get("message") or {}).get("content", ""))
        except (TypeError, ValueError):
            parsed = {}
        if not isinstance(parsed, dict):
            parsed = {}
        if choice.get("finish_reason") == "length":
            parsed = {"status": "length"}
        with self.db:
            self.db.execute("UPDATE requests SET reply=?, cost=? WHERE identity=?",
                            (encode(parsed).decode(), INPUT_RATE * inp + OUTPUT_RATE * out, key))
        return parsed


def dry():
    verify_manifest()
    logical_count = 0
    unique = set()
    for task in PLAN:
        calls = set()

        def ask(identity, body, logical):
            calls.add(logical)
            unique.add(identity)
            return fake(identity, body, logical)

        evaluate(task, ask)
        if len(calls) != PER_TASK:
            raise RuntimeError("Invalid logical request count")
        logical_count += len(calls)
    print(f"{len(PLAN)} stories, {logical_count} logical slots, {len(unique)} transmissions after planned reuse")
    print(f"Maximum reserve: {MAX_COST / 1_000_000:.6f} CNY")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved-microyuan", type=int)
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument("--repaired", action="store_true")
    variants.add_argument("--fact-index", action="store_true")
    parser.add_argument("--retry-confirmed-disconnect", action="store_true")
    parser.add_argument("--end", type=int, default=4, choices=(1, *range(4, 33, 4)))
    args = parser.parse_args()
    repaired = args.repaired or args.fact_index
    if args.approved_microyuan is None:
        if args.end != 4 or args.retry_confirmed_disconnect:
            parser.error("--end applies only to approved batches")
        if repaired:
            from .content_qc import run_checks
            run_checks(fact_index=args.fact_index)
        else:
            dry()
        return
    if not 0 < args.approved_microyuan <= MAX_COST:
        parser.error("Budget must be between zero and the frozen cap")
    if args.end == 1 and not args.fact_index:
        parser.error("One-story validation is available for the fact-index variant")
    if repaired and (args.end not in (1, 4) or args.retry_confirmed_disconnect):
        parser.error("The fact-index variant supports story 1 or the first four, with no retry")
    request_limit = 145 * args.end if args.fact_index else LIMIT
    if repaired and args.approved_microyuan > request_limit * RESERVE:
        parser.error(f"The maximum approved budget for this prefix is {request_limit * RESERVE} microyuan")
    if not repaired and args.end > 4:
        parser.error("The original protocol failed the content audit and is frozen")
    if args.retry_confirmed_disconnect and args.end != 4:
        parser.error("The one-time disconnect recovery applies only to the first four stories")
    if args.repaired or args.fact_index:
        parser.error("These archived variants are read-only; the coordinated protocol has its own preflight")
    verify_manifest()
    from formal import Client, credential
    credential()
    destination = OUTPUT.with_name(FACT_PROTOCOL) if args.fact_index else OUTPUT
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (destination / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with sqlite3.connect(destination / "ledger.sqlite") as db:
            ledger = Ledger(db, Client()._post, args.approved_microyuan, repaired=repaired, fact_index=args.fact_index,
                            request_limit=request_limit)
            if args.retry_confirmed_disconnect:
                ledger.allow_one_disconnect_retry()
                print("Archived the original unresolved reservation; one exact reply replacement authorized", flush=True)
            for task in PLAN[:args.end]:
                if db.execute("SELECT 1 FROM stories WHERE id=?", (task.number,)).fetchone():
                    continue
                result = evaluate(task, ledger.ask, repaired=repaired, fact_index=args.fact_index)
                with db:
                    db.execute("INSERT INTO stories VALUES (?,?)", (task.number, encode(result).decode()))
                print(f"Archived story {task.number}", flush=True)


if __name__ == "__main__":
    main()
