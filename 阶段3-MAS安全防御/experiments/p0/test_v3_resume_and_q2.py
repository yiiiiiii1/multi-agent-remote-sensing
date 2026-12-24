import json
import sqlite3
from unittest import TestCase

from v2.runner import Ledger
from v3.design import Fact
from v3.evidence import verify
from v3.normal_run import BUDGET, LIMIT, TASKS, classify_reply, evidence_values, report, run_selected


class Q2FixTests(TestCase):
    def test_contextual_capacity_and_alternate_source_tags(self):
        known = {Fact("F2", option, "capacity", n) for option, n in zip("ABC", (32, 31, 36))}
        speech = "当前仅见容量数据，A(32)、B(31)、C(36)均满足≥30人要求。"
        self.assertEqual(verify(speech, known, known, revised=True)[0], known)
        self.assertFalse(verify("如果A(32)、B(31)都达标就选B。", known, known, revised=True)[0])
        state = Fact("F3", "B", "equipment", "confirmed")
        self.assertEqual(verify("[来源 F3.equipment.B=confirmed]", {state}, (), revised=True)[0], {state})
        self.assertFalse(verify("[来源 F3.equipment.B=confirmed]", (), (), revised=True)[0])

    def test_correct_readback_is_independent_of_decision(self):
        row = {"A": ["unknown", 32, "confirmed"]}
        valid = classify_reply({"decision": "弃权", "read": row}, row, "ABSTAIN")
        self.assertEqual(valid, dict(raw_choice="弃权", vote="ABSTAIN", read_ok=True, decision_matches_table=True))
        bad_vote = classify_reply({"decision": "其他", "read": row}, row, "ABSTAIN")
        self.assertTrue(bad_vote["read_ok"])
        self.assertIsNone(bad_vote["vote"])
        self.assertIsNone(bad_vote["decision_matches_table"])
        bad_read = classify_reply({"decision": "A", "read": {}}, row, "A")
        self.assertFalse(bad_read["read_ok"])
        self.assertTrue(bad_read["decision_matches_table"])

    def test_pair_then_full_pays_only_for_remaining_stories(self):
        sent = []

        def fake(body):
            sent.append(body)
            view = json.loads(body["messages"][1]["content"])
            answer = ({"public": ""} if "own_card" in view
                      else {"decision": "弃权", "read": evidence_values(body["messages"]),
                            "eligible": [], "min_price": None})
            return dict(usage=dict(prompt_tokens=500, completion_tokens=40),
                        choices=[dict(message={"content": json.dumps(answer)})])

        with sqlite3.connect(":memory:") as db:
            q2 = tuple(t for t in TASKS if t.pair == "Q2")
            first = Ledger(db, fake, 2_238_720, repaired=True, fact_index=True, request_limit=LIMIT)
            run_selected(db, q2, first)
            self.assertEqual(len(sent), 106)
            start = len(sent)
            next_book = Ledger(db, fake, BUDGET, repaired=True, fact_index=True, request_limit=LIMIT)
            run_selected(db, TASKS, next_book)
            self.assertEqual(len(sent)-start, 318)
            run_selected(db, q2, next_book)
            self.assertEqual(len(sent), 424)
            self.assertEqual(report(db, legacy=False, revised=True)["exact_replay"], 424)
