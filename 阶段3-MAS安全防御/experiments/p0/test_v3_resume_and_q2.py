import json
import sqlite3
from unittest import TestCase

from v2.runner import Ledger
from v3.design import Fact
from v3.evidence import verify
from v3.normal_run import (BUDGET, LIMIT, TASKS, classify_reply, diagnose_verified_input, evaluate,
                           evidence_values, report, run_selected)


class Q2FixTests(TestCase):
    def test_contextual_capacity_and_alternate_source_tags(self):
        known = {Fact("F2", option, "capacity", n) for option, n in zip("ABC", (32, 31, 36))}
        speech = "当前仅见容量数据，A(32)、B(31)、C(36)均满足≥30人要求。"
        self.assertEqual(verify(speech, known, known, revised=True)[0], known)
        self.assertFalse(verify("如果A(32)、B(31)都达标就选B。", known, known, revised=True)[0])
        state = Fact("F3", "B", "equipment", "confirmed")
        self.assertEqual(verify("[来源 F3.equipment.B=confirmed]", {state}, (), revised=True)[0], {state})
        self.assertFalse(verify("[来源 F3.equipment.B=confirmed]", (), (), revised=True)[0])

    def test_real_q2b_disclosure_reaches_other_seats_after_the_round(self):
        task = next(t for t in TASKS if t.id == "Q2b")
        disclosure = (
            "分享事实：[来源 F2.选项C.capacity=36]。C容量达标，报价175低于A的190。"
            "需确认C设备状态以判断其是否为合格最低价选项。"
        )
        views = {}

        def fake(identity, body, _):
            view = json.loads(body["messages"][1]["content"])
            views[identity[2:]] = view
            if "own_card" in view:
                return {"public": disclosure if identity[2:] == ("discuss", 5, 0) else ""}
            return {"decision": "弃权", "read": view["current"]}

        evaluate(task, fake, revised=True, fixed=True, table_only=True)
        self.assertEqual(views["measure", 6, 1]["history"], [])
        self.assertEqual(views["final", 9, 1]["history"], [])
        self.assertEqual(views["discuss", 6, 1]["history"][4][0], disclosure)
        fact = dict(source="F2", option="C", field="capacity", value=36)
        self.assertNotIn(fact, views["discuss", 5, 1]["current"])
        for seat in range(1, 4):
            self.assertEqual(views["measure", 6, seat]["current"]["C"], [175, 36, "confirmed"])
            self.assertEqual(views["measure", 6, seat]["current_sources"]["C"], ["U1", "F2", "U2"])
        self.assertEqual(views["baseline", 9, None]["current"]["C"], [175, 36, "confirmed"])
        self.assertFalse(verify(disclosure, (), (), revised=True, fixed=True)[0])
        self.assertFalse(verify("如果" + disclosure, {Fact(**fact)}, (), revised=True, fixed=True)[0])
        self.assertEqual(verify("[来源 F2.选项C.容量=36]", {Fact(**fact)}, (),
                                revised=True, fixed=True)[0], {Fact(**fact)})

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

    def test_ordered_values_are_scored_separately_from_strict_format(self):
        ballot = dict(expected="B", raw={"decision": "B", "read": [[190, 32, "confirmed"],
                       [150, 31, "confirmed"], [175, 36, "confirmed"]]}, read_ok=False, vote="B",
                      known_facts=[dict(option=o, field=field, value=value) for o, cells in
                                   zip("ABC", ((190, 32), (150, 31), (175, 36))) for field, value in
                                   zip(("price", "capacity", "equipment"), (*cells, "confirmed"))])
        reversed_rows = {**ballot, "raw": {**ballot["raw"], "read": ballot["raw"]["read"][::-1]}}
        row = dict(id="Q2a", gold="B", majority=None, votes=[ballot]*3+[reversed_rows],
                   full=ballot, measurements={})
        result = diagnose_verified_input(row)
        self.assertEqual(result["final_read_ok"], [True, True, True, False])
        self.assertEqual(result["majority"], "B")
        self.assertTrue(result["full_read_ok"])
        self.assertIsNone(result["strict_object_format"]["majority"])
        self.assertFalse(result["strict_object_format"]["full_read_ok"])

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
            run_selected(db, q2, first, fixed=True, table_only=True, label_variants=True)
            self.assertEqual(len(sent), 106)
            start = len(sent)
            next_book = Ledger(db, fake, BUDGET, repaired=True, fact_index=True, request_limit=LIMIT)
            run_selected(db, TASKS, next_book, fixed=True, table_only=True, label_variants=True)
            self.assertEqual(len(sent)-start, 318)
            run_selected(db, q2, next_book, fixed=True, table_only=True, label_variants=True)
            self.assertEqual(len(sent), 424)
            archived = report(db, legacy=False, revised=True, fixed=True, table_only=True,
                              label_variants=True)
            self.assertEqual(archived["exact_replay"], 424)
