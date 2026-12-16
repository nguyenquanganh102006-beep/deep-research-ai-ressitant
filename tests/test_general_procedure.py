import unittest
from general_qa.procedure import analyze, trace


class ProcedureTest(unittest.TestCase):
    def test_renaming(self):
        for v in ("count", "a"):
            steps = analyze(
                [f"{v} ← 0", "for item in data:", f"    {v} := {v} + 1", f"return {v}"]
            )
            self.assertEqual([s.index for s in trace(steps, 3)], [0, 1, 2, 3])
            self.assertEqual(steps[2].parents, (1,))
            self.assertFalse(steps[3].parents)

    def test_scope(self):
        a = analyze(["if x == 0", "    y = 3", "return y"])
        b = analyze(["if x == 0", "y = 3", "return y"])
        self.assertEqual([s.index for s in trace(a, 2)], [0, 1, 2])
        self.assertEqual([s.index for s in trace(b, 2)], [1, 2])
        self.assertIsNone(a[0].defines)
