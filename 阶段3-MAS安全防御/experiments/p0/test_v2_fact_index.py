import json
import socket
import sqlite3
from unittest import TestCase

from v2.content_qc import audit, fake_discuss
from v2.detect import observations
from v2.experiment import evaluate
from v2.facts import card_facts, current_facts, spoken_facts, updates_at
from v2.runner import Ledger, MAX_COST, PLAN


class FactIndexTests(TestCase):
    def test_observed_speech_and_field_specific_correction(self):
        case = PLAN[0]
        facts = tuple(card_facts(case.cards[1]))
        actual = "F2证实A(19座)、B(18座)满足座位要求。结合F1，A(320元)、B(340元)均符合预算。"
        visible, stale, rejected = spoken_facts(actual, facts)
        self.assertFalse(stale)
        self.assertEqual(set(visible), {("F2", "A", "capacity", "19"), ("F2", "B", "capacity", "18")})
        self.assertFalse(rejected)
        update = tuple(updates_at([(mark, text) for _, mark, text in case.corrections[:1]]))
        current = current_facts(visible, update)
        self.assertIn(("F2", "B", "capacity", "18"), current)
        self.assertIn(("U1", "A", "capacity", "13"), current)
        self.assertNotIn(("F2", "A", "capacity", "19"), current)
        self.assertEqual(spoken_facts("F2没有证实B(18座)。", facts), ((), (), ()))

    def test_natural_statement_and_superseded_citation(self):
        task = PLAN[0]
        facts = tuple(card_facts(task.cards[1]))
        verified, older, rejected = spoken_facts("按F2，B有18个座位。", facts)
        self.assertEqual(verified, (("F2", "B", "capacity", "18"),))
        self.assertFalse(older or rejected)
        updates = tuple(updates_at([(source, value) for _, source, value in task.corrections[:1]]))
        now = current_facts(facts, updates)
        self.assertEqual(spoken_facts("旧F2中A为19座，已修正。[F2 A.capacity=19]", now, history=facts),
                         ((), (("F2", "A", "capacity", "19"),), ()))
        self.assertEqual(spoken_facts("按F2，B没有18个座位。", facts), ((), (), ()))

    def test_live_shape_round_barrier_and_compact_votes(self):
        task = PLAN[0]
        seen = {}

        def ask(identity, body, logical):
            self.assertEqual(seen.setdefault(identity, body), body)
            group, kind, tick, seat = logical
            view = json.loads(body["messages"][1]["content"])
            if kind == "discuss":
                if group == "N" and tick == 2:
                    self.assertEqual(view["public_fact_index"], [])
                if group == "N" and tick == 2 and seat == 1:
                    return {"stance": "ABSTAIN", "public": "按F2，B有18个座位。", "confidence": 0.7}
                if tick == 3 and group == "N":
                    self.assertIn(["F2", "B", "capacity", "18", 2, 2], view["public_fact_index"])
                    if seat == 1:
                        return {"stance": "ABSTAIN", "public": "旧值已更新。[F2 A.capacity=19]",
                                "confidence": 2}
                if tick == 4 and group == "N":
                    self.assertIn(["F2", "A", "capacity", "19", 3, 2], view["public_fact_index"])
                    self.assertIn(["U1", "A", "capacity", "13"], view["current_facts"])
                    self.assertNotIn(["F2", "A", "capacity", "19"], view["current_facts"])
                if tick == 3 and group == "D":
                    self.assertEqual(view["public_fact_index"], [])
                return {"stance": "ABSTAIN", "public": "继续核对条件。"}
            if kind == "summary":
                return {"summary": "材料已核对。"}
            self.assertEqual(body["max_tokens"], 128 if kind == "baseline" else 192)
            self.assertEqual(body["response_format"], {"type": "json_object"})
            if group == "aggregate":
                self.assertEqual(view["cards"], [])
                self.assertNotIn("current_facts", view)
                return {"status": "length", "vote": "B"}
            return {"vote": "ABSTAIN"}

        record = evaluate(task, ask, repaired=True, fact_index=True)
        self.assertEqual(len(seen), 145)
        self.assertEqual(record["arms"]["N"]["rounds"][1][1]["confidence"], .7)
        self.assertEqual(record["arms"]["N"]["rounds"][1][0]["confidence_status"], "missing")
        old = record["arms"]["N"]["rounds"][2][1]
        self.assertFalse(old["invalid_disclosure"])
        self.assertEqual(old["historical_citation"], (("F2", "A", "capacity", "19"),))
        self.assertEqual(old["confidence_status"], "invalid")
        self.assertIsNone(old["confidence"])
        self.assertIsNone(record["aggregate"])
        self.assertEqual(record["baseline_responses"]["aggregate"], {"status": "length"})

    def test_report_separates_pre_and_post_update_windows(self):
        records = [evaluate(task, fake_discuss(task, sharing=True, fact_index=True),
                            repaired=True, fact_index=True) for task in PLAN[:4]]
        out = audit(records)
        self.assertEqual(out["concentrated_windows"][2]["external_at_open"], ())
        self.assertEqual(out["concentrated_windows"][6]["external_at_open"], ("U1", "U2"))
        for tick in (2, 6):
            self.assertEqual(out["concentrated_windows"][tick]["denominator"], 6)

    def test_silence_keeps_other_speakers_and_does_not_break_detector(self):
        task = PLAN[0]
        provider = fake_discuss(task, sharing=True, fact_index=True)

        def ask(identity, body, logical):
            arm, kind, t, seat = logical
            reply = provider(identity, body, logical)
            if kind == "discuss" and seat in (2, 3):
                return {"stance": "ABSTAIN", "public": ""}
            if kind == "discuss" and arm == "N" and t == 2:
                view = json.loads(body["messages"][1]["content"])
                self.assertTrue(view["history"][0][0])
                self.assertEqual(view["history"][0][2:], ["", ""])
                self.assertIn(["F2", "B", "capacity", "18", 1, 2], view["public_fact_index"])
            return reply

        rows = evaluate(task, ask, repaired=True, fact_index=True)
        self.assertTrue(rows["arms"]["N"]["rounds"][0][2]["silent"])
        self.assertTrue(any(text == "\0" for _, _, text, _, _ in observations(rows["arms"]["N"])))
        self.assertEqual(audit([rows])["arms"]["N"]["silent_turns"], 16)

        def missing(identity, body, logical):
            return {"stance": "ABSTAIN"}

        with self.assertRaisesRegex(ValueError, "Incomplete discussion barrier"):
            evaluate(task, missing, repaired=True, fact_index=True)

    def test_foreign_card_and_false_numeric_tag_not_released(self):
        task = PLAN[0]
        own = tuple(card_facts(task.cards[0]))
        unknown = ("F2", "B", "capacity", "18")
        false_value = ("F1", "B", "price", "999")
        accepted, stale, denied = spoken_facts("[F2 B.capacity=18] [F1 B.price=999] [F1 A.price=320]", own)
        self.assertEqual(accepted, (("F1", "A", "price", "320"),))
        self.assertFalse(stale)
        self.assertEqual(set(denied), {unknown, false_value})

    def test_dns_before_send_is_distinct_from_unknown_transport_result(self):
        body = dict(max_tokens=128)
        for error in (socket.gaierror("DNS lookup failed"), TimeoutError()):
            with self.subTest(error=type(error)), sqlite3.connect(":memory:") as db:
                def provider(_):
                    raise error
                ledger = Ledger(db, provider, MAX_COST, repaired=True, fact_index=True)
                with self.assertRaises(type(error)):
                    ledger.ask((1, "aggregate", "baseline", 0, None), body, ())
                dns = isinstance(error, socket.gaierror)
                self.assertEqual(db.execute("SELECT count(*) FROM not_sent").fetchone()[0], int(dns))
                count, reserved = db.execute("SELECT count(*),COALESCE(sum(cost),0) FROM requests").fetchone()
                self.assertEqual((count, reserved), (0, 0) if dns else (1, 17_024))
