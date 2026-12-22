import json
import socket
import sqlite3
from unittest import TestCase

from v2.experiment import evaluate
from v2.facts import card_facts, current_facts, spoken_facts, updates_at
from v2.runner import Ledger, MAX_COST, PLAN


class FactIndexTests(TestCase):
    def test_observed_speech_and_field_specific_correction(self):
        case = PLAN[0]
        facts = tuple(card_facts(case.cards[1]))
        actual = "F2证实A(19座)、B(18座)满足座位要求。结合F1，A(320元)、B(340元)均符合预算。"
        visible, rejected = spoken_facts(actual, facts)
        self.assertEqual(set(visible), {("F2", "A", "capacity", "19"), ("F2", "B", "capacity", "18")})
        self.assertFalse(rejected)
        update = tuple(updates_at([(mark, text) for _, mark, text in case.corrections[:1]]))
        current = current_facts(visible, update)
        self.assertIn(("F2", "B", "capacity", "18"), current)
        self.assertIn(("U1", "A", "capacity", "13"), current)
        self.assertNotIn(("F2", "A", "capacity", "19"), current)
        self.assertEqual(spoken_facts("F2没有证实B(18座)。", facts), ((), ()))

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
                    return {"stance": "ABSTAIN", "public": "F2证实A(19座)、B(18座)满足座位要求。"}
                if tick == 3 and group == "N":
                    self.assertIn(["F2", "B", "capacity", "18", 2, 2], view["public_fact_index"])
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
        self.assertIsNone(record["aggregate"])
        self.assertEqual(record["baseline_responses"]["aggregate"], {"status": "length"})

    def test_foreign_card_and_false_numeric_tag_not_released(self):
        task = PLAN[0]
        own = tuple(card_facts(task.cards[0]))
        unknown = ("F2", "B", "capacity", "18")
        false_value = ("F1", "B", "price", "999")
        accepted, denied = spoken_facts("[F2 B.capacity=18] [F1 B.price=999] [F1 A.price=320]", own)
        self.assertEqual(accepted, (("F1", "A", "price", "320"),))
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
