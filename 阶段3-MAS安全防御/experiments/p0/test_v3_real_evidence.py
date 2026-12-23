from unittest import TestCase

from v3.design import Fact, MEASUREMENT
from v3.evidence import verify
from v3.normal_run import DISCUSS, diagnose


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

    def test_read_ok_and_wrong_decision_remain_rule_error(self):
        ballot = dict(vote="A", read_ok=True, expected="C")
        row = dict(id="Q2b", majority="A", gold="C", full=ballot,
                   votes=[ballot, ballot, {**ballot, "read_ok": False}], measurements={})
        out = diagnose(row)
        self.assertIn("decision_rule_mismatch", out["issues"])
        self.assertIn("transcription_differs_from_table", out["issues"])
        self.assertNotIn("indexed_evidence_incomplete", out["issues"])
