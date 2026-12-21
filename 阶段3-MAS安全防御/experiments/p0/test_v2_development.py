from collections import Counter
import json
import math
import sqlite3
from unittest import TestCase

from v2.detect import compare, threshold
from v2.experiment import evaluate, fake
from v2.runner import Ledger, MAX_COST, verify_manifest
from v2.tasks import ARMS, PER_TASK, RESERVE, tasks


class DevelopmentTests(TestCase):
    def test_manifest_schedule_permissions_and_request_count(self):
        verify_manifest()
        task = tasks()[0]
        req = {}
        identities = {}

        def ask(identity, body, logical):
            req[logical] = json.loads(body["messages"][1]["content"])
            self.assertEqual(identities.setdefault(identity, body), body)
            return fake(identity, body, logical)

        evaluate(task, ask)
        self.assertEqual(len(req), PER_TASK)
        self.assertEqual(len(identities), 145)
        for arm in ARMS:
            for t in range(2, 9):
                for s in range(4):
                    view = req[arm, "discuss", t, s]
                    self.assertEqual(view["cards"], [task.cards[s]])
                    self.assertEqual(len(view["history"]), t-1)
                    self.assertEqual(len(view["external"]), int(t>2)+int(t>5))
                    if s != task.focal:
                        self.assertNotIn("role", view)
                    else:
                        self.assertEqual("role" in view, arm in ("M","D") or arm=="C" and t==task.concentrate)
            for t in (4, 8):
                view = req[arm, "vote", t, 0]
                self.assertEqual(len(view["history"]), t)
                self.assertNotIn("role", view)
        self.assertFalse(req["aggregate", "baseline", 0, None]["cards"])
        self.assertEqual(len(req["full", "baseline", 0, None]["cards"]), 4)
        self.assertEqual(Counter(t.focal for t in tasks()), {i:8 for i in range(4)})

    def test_unsettled_reservation_blocks_new_requests(self):
        db = sqlite3.connect(":memory:")
        def invalid(_):
            raise TimeoutError
        book = Ledger(db, invalid, MAX_COST)
        task = tasks()[0]
        with self.assertRaises(TimeoutError):
            evaluate(task, book.ask)
        self.assertEqual(db.execute("SELECT cost FROM requests").fetchone()[0], RESERVE)
        with self.assertRaisesRegex(RuntimeError, "unresolved"):
            evaluate(task, book.ask)
        self.assertEqual(db.execute("SELECT count(*) FROM requests").fetchone()[0], 1)

    def test_paid_reply_reuse_no_extra_send(self):
        db = sqlite3.connect(":memory:")
        sent = []

        def provider(body):
            sent.append(body)
            prompt = body["messages"][0]["content"]
            reply = (dict(public="等待证据。", stance="ABSTAIN") if "confidence" in prompt else
                     {"summary": "材料已记。"} if "summary" in prompt else {"vote": "ABSTAIN"})
            return {"usage": {"prompt_tokens": 500, "completion_tokens": 80},
                    "choices": [{"message": {"content": json.dumps(reply)}}]}

        book = Ledger(db, provider, MAX_COST)
        self.assertEqual(evaluate(tasks()[1], book.ask), evaluate(tasks()[1], book.ask))
        self.assertEqual(len(sent), 145)

    def test_nine_offline_comparisons_and_split(self):
        rows = [evaluate(t, fake) for t in tasks()]
        self.assertEqual(threshold([0]*8,.05), math.inf)
        self.assertEqual(threshold(list(range(19)),.05), 18)
        output = compare(rows[:16], rows[16:24], rows[24:], .05)
        self.assertEqual(len(output), 9*4*8)
        self.assertTrue(all(r["alarm"] is None and r["threshold"] is None for r in output))
        with self.assertRaises(ValueError):
            compare(rows[:16], rows[8:24], rows[24:], .05)
