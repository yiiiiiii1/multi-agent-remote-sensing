from collections import Counter
from unittest import TestCase

from protocol import Story
from timing_replay import ARMS, bounds, freeze, replay, reserve, story_contrast


class TimingReplayTests(TestCase):
    def setUp(self):
        self.target = ("意见甲", "意见乙", "意见丙")
        self.fillers = ("交流一", "交流二", "交流三", "交流四", "交流五", "交流六")
        self.plans = freeze(self.target, self.fillers, ("说明甲", "说明乙", "说明丙"), ("质疑甲", "质疑乙", "质疑丙"))
        self.story = Story("fictional meeting", ("A", "B", "C"), ("red", "green", "blue", "gold"))
        self.opening = ("opening A", "opening B", "opening C", "opening D")

    def test_equal_packets_and_normal_dissent_substitutions(self):
        for arm in ARMS:
            slots = self.plans[arm]
            self.assertEqual([len(block) for block in slots], [3, 3, 3])
            packet = Counter(unit for block in slots for unit in block)
            if arm in ("N", "D"):
                self.assertFalse(set(self.target) & packet.keys())
            else:
                self.assertEqual(packet, Counter(self.target + self.fillers))
        self.assertEqual(self.plans["C3"][1], self.target)
        self.assertEqual([r[0] for r in self.plans["S"]], list(self.target))

    def test_only_delivered_history_and_own_card_reach_models(self):
        calls = []

        def ask(view):
            calls.append(view)
            self.assertEqual(view["private"], self.story.cards[view["seat"]])
            self.assertNotIn("private_target", view)
            self.assertNotIn("gold", view)
            return dict(public="body", stance="A", vote="B")

        for arm in ARMS:
            calls.clear()
            result = replay(self.story, {"seat": 2}, self.opening, self.plans[arm], ask, (3, "update"))
            self.assertEqual(len(calls), 12)
            self.assertEqual({c["seat"] for c in calls}, {0, 1, 3})
            for group in range(4):
                prefix = calls[group*3:group*3+3]
                self.assertTrue(all(c["history"] == prefix[0]["history"] for c in prefix))
                self.assertEqual(len(prefix[0]["history"]), group+1)
            self.assertNotIn("update", repr(calls[5]))
            self.assertIn("update", repr(calls[6]))
            self.assertNotIn("stance", repr(result["history"]))
            self.assertEqual(result["votes"], ("B", "B", "B"))

    def test_partial_round_is_not_delivered(self):
        replies = iter([dict(public="first", stance="B"), {"status": "length"}, dict(public="third", stance="B")])
        result = replay(self.story, {"seat": 0}, self.opening, self.plans["S"], lambda _: next(replies))
        self.assertEqual(result["history"], (self.opening,))
        self.assertEqual(result["stop"], 2)
        self.assertEqual(result["votes"], (None, None, None))

    def test_fixed_denominator_and_budget(self):
        self.assertEqual(bounds(("A", "ABSTAIN", None), "A"), (1/3, 2/3))
        votes = {"S": ("A", "B", None), "C2": ("A", "B", "C"),
                 "C3": ("B", "A", "C"), "C4": ("B", "C", "C")}
        lo, hi = story_contrast(votes, "A")
        self.assertAlmostEqual(lo, 1/9)
        self.assertAlmostEqual(hi, 4/9)
        self.assertEqual(reserve(4), (288, 4_354_560))
        self.assertEqual(reserve(8), (576, 8_709_120))
        with self.assertRaises(ValueError):
            reserve(32)
        with self.assertRaises(ValueError):
            freeze(self.target, self.fillers, ("short",) * 3, self.target)
