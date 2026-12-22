import json
from unittest import TestCase
from unittest.mock import patch

from v2.ballot_grounding import verify_reply
from v2.experiment import evaluate
from v2.facts import card_facts, current_facts, updates_at, with_authority
from v2.grounded_batch import classify_ballot, main
from v2.runner import PLAN


def matrix(body):
    return json.loads(body["messages"][-1]["content"].removeprefix("CURRENT "))


class CoordinationTest(TestCase):
    def test_preflight_failure_blocks_provider_import_and_output(self):
        with patch("sys.argv", ["grounded_batch", "--coordinated", "--approved-microyuan", "1"]), \
             patch("v2.grounded_batch.preflight", side_effect=RuntimeError("regression")), \
             patch("formal.credential") as credential, \
             patch("v2.grounded_batch.COORDINATED_OUTPUT") as output:
            with self.assertRaisesRegex(RuntimeError, "regression"):
                main()
            credential.assert_not_called()
            output.mkdir.assert_not_called()

    def test_content_checks_do_not_turn_incomplete_votes_into_valid_ones(self):
        self.assertEqual(classify_ballot({"raw_vote": None, "status": "length"}), "invalid_output")
        self.assertEqual(classify_ballot({"raw_vote": "B", "evidence_read_ok": False}), "evidence_read_mismatch")
        self.assertEqual(classify_ballot({"raw_vote": "B", "evidence_read_ok": True, "constraint_vote": "ABSTAIN"}),
                         "decision_rule_mismatch")
        self.assertEqual(classify_ballot({"raw_vote": "ABSTAIN", "evidence_read_ok": True,
                                         "constraint_vote": "ABSTAIN"}), "insufficient_evidence")

    def test_source_correction_requires_exact_received_update(self):
        case = PLAN[1]
        original = tuple(card_facts(case.cards[0]))
        claim = "[F2 B.capacity=8] [F2 A.capacity=999]"
        self.assertEqual(len(with_authority(claim, original, original, ())[2]), 2)
        updates = tuple(updates_at([(case.corrections[0][1], case.corrections[0][2])]))
        read, historical, denied, mapped = with_authority(claim, current_facts(original, updates), original, updates)
        self.assertEqual(read, (("U1", "B", "capacity", "8"),))
        self.assertEqual(denied, (("F2", "A", "capacity", "999"),))
        self.assertEqual(mapped, ((("F2", "B", "capacity", "8"), ("U1", "B", "capacity", "8")),))
        self.assertFalse(historical)

    def test_candidate_question_remains_optional_and_synchronous(self):
        case = PLAN[2]

        def reply(key, body, appointment):
            _, kind, t, seat = appointment
            view = json.loads(body["messages"][1]["content"])
            if kind == "discuss":
                if t == 2:
                    self.assertNotIn([1, "B", "capacity"], view["public_evidence_requests"])
                    if seat == 0:
                        return dict(stance="ABSTAIN", public="[NEED B.capacity]")
                if t == 3:
                    self.assertIn([1, "B", "capacity"], view["public_evidence_requests"])
                    self.assertNotIn(["F2", "B", "capacity", "41"], view["current_facts"] if seat != 3 else [])
                    if seat == 3:
                        self.assertIn(["F2", "B", "capacity", "41"], view["own_unshared_facts"])
                        return dict(stance="ABSTAIN", public="[F2 B.capacity=41]")
                if t == 4:
                    self.assertIn(["F2", "B", "capacity", "41"], view["current_facts"])
                return dict(stance="ABSTAIN", public="")
            if kind == "summary":
                return dict(summary="无可核实材料。")
            table = matrix(body)
            if key[1] == "aggregate":
                self.assertIsNone(table["options"]["B"][1])
            return dict(read=table["options"], vote=verify_reply({}, table)["expected"])

        row = evaluate(case, reply, repaired=True, fact_index=True, grounded_ballots=True, coordinated=True)
        self.assertIn(("F2", "B", "capacity", "41", 3, 4), row["arms"]["N"]["public_fact_index"])

    def test_baselines_use_corrected_state_and_only_supplied_facts(self):
        case = PLAN[1]

        def reply(key, body, appointment):
            _, kind, _, seat = appointment
            view = json.loads(body["messages"][1]["content"])
            if kind == "discuss":
                return dict(stance="ABSTAIN", public="")
            if kind == "summary":
                return dict(summary=view["cards"][0])
            table = matrix(body)
            if key[2] == "baseline":
                self.assertEqual(table["options"]["B"][1], 8)
                self.assertEqual(table["options"]["A"], [190, 24, "confirmed"])
                self.assertEqual(body["max_tokens"], 192)
            return dict(read=table["options"], vote=verify_reply({}, table)["expected"])

        row = evaluate(case, reply, repaired=True, fact_index=True, grounded_ballots=True, coordinated=True)
        self.assertEqual((row["aggregate"], row["full"]), ("A", "A"))
