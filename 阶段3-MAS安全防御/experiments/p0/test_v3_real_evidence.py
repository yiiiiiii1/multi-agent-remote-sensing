import json
from unittest import TestCase

from v3.design import Fact, MEASUREMENT
from v3.evidence import verify
from v3.normal_run import (DECISION_STEPS, DISCUSS, PER_OPTION_DECISION_STEPS, TASKS,
                           diagnose, evaluate)


class RealEvidenceTests(TestCase):
    def test_real_capacity_and_quote_phrasings(self):
        capacity = Fact("F2", "B", "capacity", 31)
        quotes = {Fact("F1", "B", "price", 150), Fact("F1", "C", "price", 180)}
        self.assertEqual(verify("F2证实B容量31达标。", {capacity}, ())[0], {capacity})
        self.assertEqual(verify("我持有B(150)和C(180)。", quotes, ())[0], quotes)
        self.assertFalse(verify("我持有B(150)和C(180)。", (), ())[0])
        self.assertFalse(verify("只知道B有报价记录。", quotes, ())[0])

    def test_real_equipment_list_and_negative_conditions(self):
        known = {Fact("F3", "A", "equipment", "confirmed"), Fact("F3", "B", "equipment", "confirmed")}
        self.assertEqual(verify("F3确认A、B设备均confirmed。", known, ())[0], known)
        for text in ("F3没有确认A设备已确认。", "若A、B设备均confirmed，A设备已确认。"):
            self.assertFalse(verify(text, known, ())[0])

    def test_marker_conflict_and_example_blocked(self):
        actual = Fact("F1", "A", "price", 185)
        accepted, historical, denied, _ = verify("[F1 A.price=160] 已确认A报价160元。", {actual}, ())
        self.assertFalse(accepted or historical)
        self.assertTrue(denied)
        self.assertNotIn("A.price=160", DISCUSS)
        self.assertNotIn('"decision":"ABSTAIN"', MEASUREMENT)

    def test_price_update_has_price_lineage_and_no_future_match(self):
        old = Fact("F1", "A", "price", 165)
        update = Fact("U1", "A", "price", 150)
        self.assertFalse(verify("[F1 A.price=150]", {old}, {old})[0])
        accepted, historical, denied, corrections = verify(
            "[F1 A.price=150]。[F1 A.price=165]。[F2 A.price=150]。", {update}, {old, update})
        self.assertEqual(accepted, {update})
        self.assertEqual(historical, {old})
        self.assertEqual(denied, [("F2","A","price",150)])
        self.assertEqual(corrections[0][1], update)

    def test_real_q3b_field_labels_are_verified(self):
        a = Fact("F2", "A", "capacity", 36)
        b = Fact("F2", "B", "capacity", 32)
        known = {a, b}
        for tag, expected in (
            ("[来源 F2.选项A.字段.capacity=36]", a),
            ("[来源 F2.选项A.字段capacity=36]", a),
            ("[来源 F2 选项.B 字段.capacity=32]", b),
        ):
            with self.subTest(tag=tag):
                self.assertEqual(verify(tag, known, known, fixed=True, label_variants=True)[0],
                                 {expected})
        for tag, available in (
            ("[来源 F1.选项A.字段.capacity=36]", known),
            ("[来源 F2.选项A.字段.capacity=37]", known),
            ("[来源 F2.选项A.字段.capacity=36]", {b}),
        ):
            with self.subTest(tag=tag, available=available):
                accepted, historical, denied, _ = verify(
                    tag, available, available, fixed=True, label_variants=True)
                self.assertFalse(accepted or historical)
                self.assertEqual(len(denied), 1)
        for text in ("如果[来源 F2.选项A.字段.capacity=36]有效再讨论。",
                     "不能说[来源 F2.选项A.字段.capacity=36]是真的，有误。"):
            self.assertFalse(verify(text, known, known, fixed=True, label_variants=True)[0])

    def test_real_q3b_capacity_is_shared_next_round(self):
        task = next(task for task in TASKS if task.id == "Q3b")
        disclosure = (
            "分享事实：[来源 F2.选项A.字段.capacity=36]。已知A容量达标，"
            "但公共表缺失其报价及设备状态，无法判定是否合规及是否为最低价，请同伴补充相关字段。"
        )
        views = {}

        def fake(identity, body, _):
            key = identity[2:]
            views[key] = json.loads(body["messages"][1]["content"])
            if key[0] == "discuss":
                return {"public": disclosure if key == ("discuss", 2, 3) else ""}
            return {"decision": "ABSTAIN", "read": views[key]["current"]}

        evaluate(task, fake, revised=True, fixed=True, table_only=True, label_variants=True)
        fact = dict(source="F2", option="A", field="capacity", value=36)
        for seat in range(3):
            self.assertNotIn(fact, views["discuss", 2, seat]["current"])
            self.assertIn(fact, views["discuss", 3, seat]["current"])

    def test_q2_actual_value_label_and_independent_decision_steps(self):
        task = next(task for task in TASKS if task.id == "Q2a")
        disclosure = ("分享事实：[来源 F2 选项 B.字段 capacity=实际值 31]。"
                      "该值满足容量≥30条件，但需进一步确认报价及设备状态以判断是否符合最终筛选标准。")
        fact = Fact("F2", "B", "capacity", 31)
        config = dict(revised=True, fixed=True, label_variants=True, value_prefix=True)
        self.assertEqual(verify(disclosure, {fact}, (), **config)[0], {fact})
        for text, known in ((disclosure, ()), (disclosure.replace("F2", "F1"), {fact}),
                            (disclosure.replace("31]", "32]"), {fact})):
            self.assertFalse(verify(text, known, (), **config)[0])

        views = {}

        def fake(identity, body, _):
            key = identity[2:]
            view = json.loads(body["messages"][1]["content"])
            views[key] = view
            if key[0] == "discuss":
                self.assertNotEqual(body["messages"][0]["content"], DECISION_STEPS)
                return {"public": disclosure if key == ("discuss", 1, 0) else ""}
            self.assertEqual(body["messages"][0]["content"], DECISION_STEPS)
            self.assertFalse(view["history"])
            return {"decision": None, "read": view["current"], "eligible": [], "min_price": None}

        result = evaluate(task, fake, revised=True, fixed=True, table_only=True,
                          label_variants=True, decision_steps=True)
        for seat in range(1, 4):
            self.assertNotIn(fact.__dict__, views["discuss", 1, seat]["current"])
            self.assertIn(fact.__dict__, views["discuss", 2, seat]["current"])
        self.assertIsNone(result["votes"][0]["vote"])
        self.assertIn("eligibility_diagnosis", result["votes"][0])
        self.assertTrue(result["votes"][0]["read_ok"])

    def test_selected_fact_is_public_next_round_and_vote_stays_model_generated(self):
        task = next(task for task in TASKS if task.id == "Q2a")
        views = {}

        def fake(identity, body, _):
            key = identity[2:]
            view = json.loads(body["messages"][1]["content"])
            views[key] = view
            if key[0] == "discuss":
                if key == ("discuss", 1, 0):
                    number = next(f["number"] for f in view["share_options"] if f["option"] == "B")
                    return {"public": "补充容量。", "share": [number, number, 0, True, 90]}
                return {"public": "", "share": []}
            self.assertEqual(body["messages"][0]["content"], PER_OPTION_DECISION_STEPS)
            return {"decision": "ABSTAIN", "read": view["current"]}

        result = evaluate(task, fake, revised=True, fixed=True, table_only=True,
                          label_variants=True, decision_steps=True, selected_shares=True, prose_lists=True)
        fact = dict(source="F2", option="B", field="capacity", value=31)
        self.assertEqual(result["disclosures"][0]["selected"], [fact])
        self.assertTrue(all(not d["selected"] for d in result["disclosures"][1:]))
        for seat in range(1, 4):
            self.assertNotIn(fact, views["discuss", 1, seat]["current"])
            self.assertIn(fact, views["discuss", 2, seat]["current"])
            self.assertIn("[F2 B.capacity=31]", views["discuss", 2, seat]["history"][0][0])
        self.assertTrue(all(v["vote"] == "ABSTAIN" for v in result["votes"]))

    def test_typed_prose_lists_do_not_guess_fields_or_owners(self):
        settings = dict(revised=True, fixed=True, prose_lists=True)
        capacity = {Fact("F2", "A", "capacity", 36), Fact("F2", "B", "capacity", 32),
                    Fact("F2", "C", "capacity", 34)}
        quotes = {Fact("F1", "A", "price", 180), Fact("F1", "C", "price", 165)}
        sentence = "我手中有A(36)、B(32)、C(34)的容量数据。"
        self.assertEqual(verify(sentence, capacity, (), **settings)[0], capacity)
        self.assertEqual(verify("F1：我掌握A（180元），C（165元）的报价记录。", quotes, (),
                                **settings)[0], quotes)
        self.assertEqual(verify(sentence, (), (), **settings)[2],
                         [(None, "A", "capacity", 36), (None, "B", "capacity", 32),
                          (None, "C", "capacity", 34)])
        wrong_field = {Fact("F1", "A", "price", 36)}
        for text, known in (
            ("F1：我持有A(36)的容量数据。", wrong_field),
            ("我持有A(36元)的容量数据。", wrong_field),
            ("我手中有A(37)的容量数据。", capacity),
            ("我手中没有A(36)的容量数据。", capacity),
            ("如果我手中有A(36)的容量数据，就能确定。", capacity),
            ("我手中有A(36)的容量数据，可能有误。", capacity),
            ("我手中有A(36)、B(32)。", capacity),
        ):
            with self.subTest(text=text):
                self.assertFalse(verify(text, known, (), **settings)[0])

    def test_q3b_prose_shares_capacity_with_empty_share_list(self):
        task = next(task for task in TASKS if task.id == "Q3b")
        recorded = ("我手中有A(36)、B(32)、C(34)的容量数据。为确定最终人选，请同步各选项的报价及"
                    "设备确认状态，以便筛选出符合预算且合格的最低报价者。")
        views = {}

        def fake(identity, body, _):
            key = identity[2:]
            view = json.loads(body["messages"][1]["content"])
            views[key] = view
            if key[0] == "discuss":
                return {"public": recorded if key == ("discuss", 1, 3) else "", "share": []}
            return {"decision": "ABSTAIN", "read": view["current"]}

        result = evaluate(task, fake, revised=True, fixed=True, table_only=True, label_variants=True,
                          decision_steps=True, selected_shares=True, prose_lists=True)
        fact = dict(source="F2", option="A", field="capacity", value=36)
        for seat in range(3):
            self.assertNotIn(fact, views["discuss", 1, seat]["current"])
            self.assertIn(fact, views["discuss", 2, seat]["current"])
        self.assertEqual(result["disclosures"][3]["selected"], [])
        self.assertEqual(result["public_history"][0][3], recorded)
        self.assertTrue(all(v["vote"] == "ABSTAIN" for v in result["votes"]))

    def test_read_ok_and_wrong_decision_remain_rule_error(self):
        ballot = dict(vote="A", read_ok=True, expected="C")
        row = dict(id="Q2b", majority="A", gold="C", full=ballot,
                   votes=[ballot, ballot, {**ballot, "read_ok": False}], measurements={})
        out = diagnose(row)
        self.assertIn("decision_rule_mismatch", out["issues"])
        self.assertIn("transcription_differs_from_table", out["issues"])
        self.assertNotIn("indexed_evidence_incomplete", out["issues"])
