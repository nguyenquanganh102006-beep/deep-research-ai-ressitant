import unittest

from general_qa.table_plan import compute, index_cells


class TestTablePlan(unittest.TestCase):
    def test_scale(self):
        _, cells = index_cells("Table X\n\nfoo 1M 18.3%\nbar 45K 14.2%")

        def run(a, b, op="difference"):
            return compute({"operation": op, "left": a, "right": b}, cells)

        self.assertIn("955000", run(1, 3))
        self.assertIn("4.1 percentage points", run(2, 4))
        self.assertIsNone(run(1, 2))
        self.assertIsNone(run(4, 7))
        self.assertIsNone(run(1, 1))
        self.assertIsNone(run(1, 3, "skip"))
