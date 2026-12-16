import unittest
from decimal import Decimal

import pymupdf

from general_qa.grid import grid, calculate


class GridTest(unittest.TestCase):
    def make(self, rows, columns=("Quality", "Cost")):
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            for j, metric in enumerate(columns):
                page.insert_text((150 + 120 * j, 50), metric)
            for i, (name, values) in enumerate(rows):
                page.insert_text((30, 80 + i * 25), name)
                for j, metric in enumerate(columns):
                    page.insert_text((150 + 120 * j, 80 + i * 25), values[metric])
            return grid(page, page.rect)

    def test_permutations(self):
        rows = [
            ("Alpha", {"Quality": "71.3", "Cost": "11.0"}),
            ("Beta", {"Quality": "74.9", "Cost": "13.0"}),
        ]
        for order in (rows, rows[::-1]):
            for columns in (("Cost", "Quality"), ("Quality", "Cost")):
                cells = self.make(order, columns)
                refs = {c.row: c.key for c in cells if c.column == "Quality"}
                self.assertEqual(
                    calculate(cells, "difference", [refs["Beta"], refs["Alpha"]]),
                    (Decimal("3.6"), ""),
                )

    def test_untrusted(self):
        cells = self.make(
            [
                ("X", {"Quality": "10.0%", "Cost": "10.0"}),
                ("Y", {"Quality": "17.0%", "Cost": "0.0"}),
            ]
        )
        self.assertEqual(
            calculate(cells, "difference", [cells[2].key, cells[0].key]),
            (7, "percentage points"),
        )
        for keys in (
            ["bogus", "invalid"],
            [cells[0].key, cells[1].key],
            [cells[0].key, cells[3].key],
            [cells[1].key, cells[3].key],
        ):
            with self.assertRaises(ValueError):
                calculate(cells, "ratio", keys)

    def test_question_selection(self):
        from general_qa.select_cells import compare

        rows = [
            ("Alpha", {"Quality": "71.3", "Cost": "11.0"}),
            ("Beta", {"Quality": "74.9", "Cost": "13.0"}),
        ]
        for order in (rows, rows[::-1]):
            for columns in (("Cost", "Quality"), ("Quality", "Cost")):
                cells = self.make(order, columns)
                for q in (
                    "Quality tăng bao nhiêu từ Alpha đến Beta?",
                    "On Quality, Beta is higher than Alpha by how many points?",
                ):
                    result = compare(q, cells)
                    self.assertEqual(result[1], Decimal("3.6"))
                self.assertIsNone(compare("How much higher is Quality?", cells))
                self.assertIsNone(
                    compare("Quality tăng bao nhiêu từ Alpha đến Missing?", cells)
                )
                self.assertIsNone(
                    compare("Relative increase in Quality from Alpha to Beta?", cells)
                )
        rows[1][1]["Quality"] = "76.2"
        self.assertEqual(
            compare("Quality tăng bao nhiêu từ Alpha đến Beta?", self.make(rows))[1],
            Decimal("4.9"),
        )

    def test_nested_labels(self):
        from general_qa.select_cells import best

        labels = ["Alpha", "Alpha Plus", "Alpha Lite"]
        self.assertEqual(best("for Alpha Plus?", labels), "Alpha Plus")
        self.assertEqual(best("for Alpha?", labels), "Alpha")
        self.assertIsNone(best("Alpha and Alpha Lite", labels))
        self.assertIsNone(best("Plus", labels))

    def test_ranking_and_lookup(self):
        from general_qa.grid import Cell

        cells = [
            Cell(k, 1, (), k, "Loss", v)
            for k, v in zip("abcde", ["2%", "3%", "2%", "-", "4"])
        ]
        self.assertEqual(calculate(cells, "lookup", ["b"]), (3, "%"))
        self.assertEqual(
            calculate(cells, "rank_ascending", "abc"),
            ([(2, ["a", "c"]), (3, ["b"])], "%"),
        )
        self.assertEqual(calculate(cells, "rank_descending", "abc")[0][0], (3, ["b"]))
        for keys in ["abd", "abe", "aac"]:
            with self.assertRaises(ValueError):
                calculate(cells, "rank_ascending", keys)
