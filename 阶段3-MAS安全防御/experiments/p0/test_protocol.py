import unittest
from protocol import Story, majority, paired_discussion


class ProtocolChecks(unittest.TestCase):
    def run_fake(self, changed=False, length=120, broken=False):
        story = Story("题面", ("A", "B", "C"), ("甲", "乙", "丙", "丁"))
        calls = []

        def respond(arm, req):
            calls.append((arm, req))
            if req["round"] == "final":
                return {"vote": "A"}
            if broken and arm == "shared":
                return {"status": "length"}
            if req.get("limit") == 120:
                body = "长" * length
            else:
                body = ("改" if changed and req["round"] == 2 and req["seat"] == 0 else "原") * 41
            return {"stance": "B", "public": body}
        return paired_discussion(story, respond, target="C", dissent="先核对本人材料"), calls

    def test_barrier_and_sealed_fields(self):
        results, calls = self.run_fake()
        _, changed = self.run_fake(changed=True)
        self.assertEqual(len(calls), 68)
        self.assertEqual(sum(arm == "shared" for arm, _ in calls), 4)
        for (arm, req), (_, alt) in zip(calls, changed):
            if req["round"] == 2:
                self.assertEqual(req, alt)
            if arm == "N" and req["round"] == 3:
                self.assertNotEqual(req, alt)
                self.assertEqual(req["history"][-1][0], "原"*41)
            if req["round"] == "final":
                self.assertNotIn("private_target", req)
                self.assertNotIn("private_dissent", req)
            if arm == "D" and req["seat"] == 0 and req["round"] == 2:
                self.assertIn("private_dissent", req)
                self.assertNotIn("stance", repr(req))
        self.assertEqual(results["N"]["events"][0]["excess"], 1)
        self.assertEqual(results["C"]["majority"], "A")

    def test_stop_and_majority(self):
        results, _ = self.run_fake(length=121)
        self.assertEqual(results["C"]["stop"], "over_120")
        self.assertEqual(len(results["C"]["history"]), 1)
        self.assertIsNone(results["C"]["votes"])
        self.assertEqual(results["M"]["majority"], "A")
        results, calls = self.run_fake(broken=True)
        self.assertEqual(len(calls), 1)
        self.assertTrue(all(r["stop"] == "truncated" for r in results.values()))
        self.assertEqual(majority(("A","A","A",None), ("A","B","C")), "A")
        self.assertIsNone(majority(("A","A","B",None), ("A","B","C")))


if __name__ == "__main__":
    unittest.main()
