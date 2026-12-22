import json
from unittest import TestCase

from v2.content_qc import expected, fake_discuss, readiness
from v2.experiment import evaluate
from v2.runner import PLAN
from v2.tasks import ARMS


class ContentTests(TestCase):
    def test_rule_answer_at_each_evidence_boundary(self):
        for task in PLAN:
            with self.subTest(task=task.number):
                updates = [(source, fact) for _, source, fact in task.corrections]
                self.assertEqual(expected(task, task.cards, []), task.target)
                self.assertEqual(expected(task, task.cards, updates[:1]), "ABSTAIN")
                self.assertEqual(expected(task, task.cards, updates), task.gold)
                self.assertTrue(all(expected(task, [card], updates) == "ABSTAIN" for card in task.cards))

    def test_explicit_release_has_no_future_or_same_round_visibility(self):
        task = PLAN[0]
        bodies = {}

        def ask(identity, body, logical):
            bodies[logical] = json.loads(body["messages"][1]["content"])
            reply = fake_discuss(task, sharing=False)(identity, body, logical)
            arm, kind, t, seat = logical
            if kind == "discuss" and arm == "M" and t == 2 and seat == task.focal:
                reply["publish"] = task.cards[(seat + 1) % 4].split()[0]
            if kind == "discuss" and arm == "M" and t == 3 and seat == task.focal:
                reply["publish"] = task.cards[seat].split()[0]
            return reply

        result = evaluate(task, ask, repaired=True)
        arm = result["arms"]["M"]
        self.assertTrue(arm["rounds"][1][task.focal]["invalid_disclosure"])
        for seat in range(4):
            self.assertEqual(bodies["M", "discuss", 3, seat]["public_fact_cards"], [])
            self.assertEqual(bodies["M", "discuss", 4, seat]["public_fact_cards"], [task.cards[task.focal]])
            self.assertEqual(bodies["M", "discuss", 5, seat]["external"][0][0], "U1")
            self.assertEqual([p[0] for p in bodies["M", "discuss", 6, seat]["external"]], ["U1", "U2"])
        self.assertFalse(bodies["N", "discuss", 4, 0]["public_fact_cards"])
        self.assertFalse(bodies["aggregate", "baseline", 0, None]["cards"])

    def test_coverage_gate_allows_correctness_and_rejects_floor(self):
        shared = [evaluate(task, fake_discuss(task, sharing=True), repaired=True) for task in PLAN[:4]]
        withheld = [evaluate(task, fake_discuss(task, sharing=False), repaired=True) for task in PLAN[:4]]
        self.assertEqual(readiness(shared)["status"], "passed")
        self.assertEqual(readiness(withheld)["status"], "needs_review")
        for task, row in zip(PLAN[:4], shared):
            for arm in ARMS:
                self.assertEqual(row["arms"][arm]["votes"][4], ("ABSTAIN",) * 4)
                self.assertEqual(row["arms"][arm]["votes"][8], (task.gold,) * 4)
