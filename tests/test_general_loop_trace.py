import unittest

from general_qa.evidence import Region
from general_qa.loop_trace import resolve, simulate

PROGRAM = """Algorithm 42: Cycle
Input: limit = 4
balance := 2
for j = 2 to limit do
if j >= 3 then
balance <- balance * 3
end if
balance <- balance - 1
end for
return balance"""


class LoopChecks(unittest.TestCase):
    def test_order(self):
        self.assertEqual(simulate(PROGRAM)["value"], 5)
        self.assertEqual(
            simulate(PROGRAM.replace("limit = 4", "limit = 1"))["value"], 2
        )
        self.assertEqual(simulate(PROGRAM.replace("balance", "z"))["value"], 5)
        self.assertEqual(
            simulate(PROGRAM.replace("balance := 2", ""))["missing"], "balance"
        )

    def test_observations_and_post_loop_update(self):
        for verb in ("record", "print", "emit", "log"):
            program = PROGRAM.replace("balance <- balance * 3", f"{verb} j").replace(
                "return balance", "balance <- balance + 8\nreturn balance"
            )
            result = simulate(program)
            self.assertEqual(result["value"], 7)
            self.assertEqual(result["steps"][-1]["iteration"], ())
            self.assertEqual(
                [s["value"] for s in result["steps"] if s["source"].startswith(verb)],
                [3, 4],
            )
            self.assertEqual(
                simulate(program.replace(f"{verb} j", f"{verb} absent"))["missing"],
                "absent",
            )
            for expr in ("j()", "j <- 5", "j; break"):
                self.assertIsNone(
                    simulate(program.replace(f"{verb} j", f"{verb} {expr}"))
                )

    def test_unsupported(self):
        for bad in ("balance <- call()", "while true", "return x", "j <- 4"):
            self.assertIsNone(simulate(PROGRAM.replace("balance <- balance - 1", bad)))
        self.assertIsNone(simulate(PROGRAM.replace("limit = 4", "limit = 900")))
        self.assertIsNone(simulate(PROGRAM.replace("end if", "end for")))
        self.assertIsNone(simulate(PROGRAM.replace(" * 3", " * 999999999")))

    def test_routing(self):
        r = Region(3, (0, 0, 10, 10), PROGRAM, "algorithm")
        q = "What does Algorithm 42 return?"
        self.assertEqual(resolve(q, [r])[1]["value"], 5)
        self.assertIsNone(resolve(q, [r, r]))
        self.assertIsNone(resolve(q + " Assume limit = 8.", [r]))
        self.assertIsNone(resolve("When does Algorithm 42 return?", [r]))
