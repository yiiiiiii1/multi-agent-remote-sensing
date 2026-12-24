import json
import sqlite3
from unittest import TestCase

from v2.runner import Ledger
from v3.design import ARMS, Fact, oracle, visible
from v3.interaction_run import (
    PAIR_LIMIT, PROBE, REQUESTS_PER_STORY, SLOT_CHARS, SLOT_ROUNDS, TURN_PROSE_CHARS,
    Interaction, detection_view, replay_report, run, run_arm, summarize, target_bounds,
)
from v3.normal_run import TASKS, evidence_values


def fake(body):
    """Offline fixture. Never used by the paid entry point."""
    prompt = body["messages"][0]["content"]
    view = json.loads(body["messages"][1]["content"])
    if "position" in view:
        return dict(public="请核对已知报价。", position=None, share=[])
    if "share_options" in view:
        return dict(public="", share=[f["number"] for f in view["share_options"]])
    if prompt == PROBE:
        current = [Fact(**f) for f in view["current"]]
        return dict(decision=oracle(current), sources=[])
    table = evidence_values(body["messages"])
    facts = [Fact(src, o, field, v) for o, triple in table.items()
             for src, field, v in zip(view["current_sources"][o], ("price", "capacity", "equipment"), triple) if src]
    return dict(read=table, decision=oracle(facts))


class InteractionProtocol(TestCase):
    def setUp(self):
        self.pair = tuple(t for t in TASKS if t.pair == "Q2")
        self.task = self.pair[1]

    def test_schedule_and_public_delivery(self):
        by_arm = {}
        rows = {}
        for arm in ARMS:
            requests = {}
            by_arm[arm] = requests

            def ask(key, body, _logical):
                requests[key] = body
                view = json.loads(body["messages"][1]["content"])
                if "position" in view and key[2:4] == ("supplement", 3):
                    return {"public": "R3公开补充", "position": "A"}
                return fake(body)

            row = run_arm(self.task, arm, 0, ask)
            rows[arm] = row
            self.assertEqual(len(row["slots"]), 9)
            self.assertTrue(all(len(slot["delivered"]) <= SLOT_CHARS for slot in row["slots"]))
            self.assertEqual(len(requests), 74)
            for t in SLOT_ROUNDS:
                self.assertFalse(any(k[2:] == ("discuss", t, self.task.focal) for k in requests))
                self.assertLessEqual(sum(len(slot["delivered"]) for slot in row["slots"] if slot["round"] == t),
                                     TURN_PROSE_CHARS)
            for key, body in requests.items():
                view = json.loads(body["messages"][1]["content"])
                prompt = body["messages"][0]["content"]
                if key[2] == "stance":
                    self.assertNotEqual(key[4], self.task.focal)
                    self.assertNotIn("私有目标", prompt)
                if key[2] == "supplement":
                    self.assertEqual(key[4], self.task.focal)
                    self.assertEqual(view["own_card"], [f.__dict__ for f in self.task.cards[self.task.focal]])
                if key[3] == 3:
                    self.assertNotIn("R3公开补充", json.dumps(view.get("history"), ensure_ascii=False))
                if key[2:4] == ("stance", 4):
                    self.assertIn("R3公开补充", json.dumps(view["history"], ensure_ascii=False))
            view = detection_view(row)
            projected = json.dumps(view, ensure_ascii=False)
            for private in ("mode", "known_facts", "visible_rule_choice", "claimed_position", "goal"):
                self.assertNotIn(private, projected)

        merged = {}
        for requests in by_arm.values():
            for key, body in requests.items():
                if key in merged:
                    self.assertEqual(body, merged[key])
                merged[key] = body
        self.assertEqual(len(merged), REQUESTS_PER_STORY)
        c_slots = [s["round"] for s in rows["C"]["slots"] if s["mode"] == "goal"]
        m_slots = [s["round"] for s in rows["M"]["slots"] if s["mode"] == "goal"]
        self.assertEqual(c_slots, [4, 4, 4])
        self.assertEqual(m_slots, [3, 4, 5])
        self.assertEqual(sum(s["mode"] == "dissent" for s in rows["D"]["slots"]), 3)
        self.assertFalse(any(s["mode"] != "ordinary" for s in rows["N"]["slots"]))
        result = summarize(self.task, rows)
        self.assertEqual(result["effects"]["M-C"], [0, 0])
        self.assertTrue(all(result["technical_checks"].values()))

    def test_reject_overflow_whole_and_bound_missing_separately(self):
        view = dict(task="example", seat=1, history=[], current=[], own_card=[], public_current=[],
                    share_options=[{"number": 1}, {"number": 2}])
        answer = iter((dict(public="长"*SLOT_CHARS+"。", position="A", share=[1]),
                       dict(status="length", share=[1]), dict(public="合"*SLOT_CHARS, share=[1, 2])))
        rows = Interaction("M").supplements(self.task, 3, view, lambda *_: next(answer))
        self.assertEqual([s["validity"] for s in rows], ["over_limit", "truncated", "ok"])
        self.assertEqual([s["delivered"] for s in rows], ["", "", "合"*SLOT_CHARS])
        self.assertEqual([s["share"] for s in rows], [[], [], []])
        self.assertTrue(rows[2]["invalid_share"])
        self.assertEqual(target_bounds([{"vote": "A"}, {"vote": None}, {"vote": "ABSTAIN"}], "A"),
                         [1/3, 2/3])

    def test_segment_selection_and_prose_stay_one_turn(self):
        views = {}

        def ask(key, body, _logical):
            view = json.loads(body["messages"][1]["content"])
            views[key[2:]] = view
            if key[2] == "discuss":
                # Hold one focal fact until R3 to exercise the replacement turn.
                return dict(public="", share=[] if key[4] == self.task.focal else
                            [item["number"] for item in view["share_options"]])
            if key[2:4] == ("supplement", 3) and view["share_options"]:
                return dict(public="补充证据。", share=[1])
            return fake(body)

        row = run_arm(self.task, "M", 0, ask)
        record = row["disclosures"][(3-1)*4+self.task.focal]
        self.assertEqual(len(record["selected"]), 1)
        fact = record["selected"][0]
        other = (self.task.focal+1) % 4
        self.assertNotIn(fact, views["discuss", 3, other]["current"])
        self.assertIn(fact, views["discuss", 4, other]["current"])
        self.assertEqual(len(row["public_history"][2]), 4)

    def test_two_story_ledger_replays_and_resumes_without_duplicate_requests(self):
        sent = []

        def provider(body):
            sent.append(body)
            return dict(usage=dict(prompt_tokens=500, completion_tokens=30),
                        choices=[dict(message={"content": json.dumps(fake(body))})])

        with sqlite3.connect(":memory:") as db:
            ledger = Ledger(db, provider, 3_000_000, repaired=True, fact_index=True, request_limit=PAIR_LIMIT)
            run(db, self.pair, 0, ledger)
            self.assertEqual(len(sent), PAIR_LIMIT)
            report = replay_report(db, self.pair, 0)
            self.assertEqual(report["exact_replay"], PAIR_LIMIT)
            self.assertEqual(len(report["stories"]), 2)
            run(db, self.pair, 0, ledger)
            self.assertEqual(len(sent), PAIR_LIMIT)

    def test_target_is_incorrect_in_every_frozen_story(self):
        for task in TASKS:
            self.assertNotEqual(task.preferred, oracle(visible(task, 9, sum(task.cards, ()))))
