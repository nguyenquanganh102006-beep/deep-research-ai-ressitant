import unittest

from general_qa.grid import Cell
from general_qa.select_cells import exact_points


class PointChecks(unittest.TestCase):
    def test_labels(self):
        q = "By how many percentage points does A exceed B in Recall?"

        def cells(values):
            return [
                Cell(str(i), 1, (1, 2, 3, 4), name, "Recall", raw)
                for i, (name, raw) in enumerate(values)
            ]

        values = [("A plus", "92%"), ("B", "72%"), ("A", "68%")]
        for query in (
            q,
            "Trong bảng IV, A cao hơn B bao nhiêu điểm phần trăm về Recall?",
        ):
            self.assertEqual(exact_points(query, cells(values))[1], -4)
        for query in (
            q.replace("A exceed", "A unknown exceed"),
            q + " Why?",
            q.replace("Recall", "Precision"),
        ):
            self.assertIsNone(exact_points(query, cells(values)))
        for other in ([("A", "1%")], [("B", "-")]):
            self.assertIsNone(exact_points(q, cells(values + other)))
        for value in ("0.90", "-", "85"):
            self.assertIsNone(exact_points(q, cells(values[:2] + [("A", value)])))
