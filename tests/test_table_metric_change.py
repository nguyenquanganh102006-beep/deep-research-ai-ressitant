import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.table_evidence import find_table_evidence
from src.table_metric_change import find_relative_calibration_drop, find_table_metric_change


class TableMetricChangeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pdf = Path(folder.name) / "changes.pdf"

    def write_table(self, rows, *, note=None):
        with pymupdf.open() as document:
            if note:
                document.new_page().insert_text((45, 56), note, fontsize=9)
            page = document.new_page()
            for i, row in enumerate(rows):
                for x, cell in zip((45, 195, 260, 320, 388, 445), row):
                    page.insert_text((x, 95 + 16 * i), cell, fontsize=9)
            page.insert_text((45, 110 + 16 * (len(rows) - 1)), "Table 6: Development results, model scores and ECE.", fontsize=9)
            document.save(self.pdf)
        return 2 if note else 1

    def change(self, question, n):
        table = find_table_evidence(self.pdf, question, [{"page_start": n, "page_end": n}])
        self.assertIsNotNone(table)
        return find_table_metric_change(self.pdf, table, question)

    def test_named_score_column_and_step_range_keep_data_size_fixed(self):
        n = self.write_table([
            ("Models", "Data", "Steps", "BLEU", "Score-Z"),
            ("Atlas", "4GB", "100K", "21.1", "40.1"),
            ("Atlas", "4GB", "500K", "24.1", "41.4"),
            ("Atlas", "8GB", "100K", "27.1", "46.0"),
            ("Atlas", "8GB", "500K", "27.6", "49.1"),
        ])
        q = "How much did Score-Z improve from 100K to 500K steps in Table 6 with 8GB?"

        answer, _ = self.change(q, n)
        self.assertIn("Score-Z tăng 3,1 điểm (46 → 49,1)", answer)
        self.assertIsNone(self.change(q.replace("with 8GB", ""), n))
        self.assertIsNone(self.change(q.replace("500K", "250K"), n))

    def test_relative_calibration_drop_verifies_baseline_and_method_in_named_row(self):
        n = self.write_table([
            ("Data", "Uncalibrated", "Isotonic", "Temp. Scaling"),
            ("Set-X", "16.0%", "6.0%", "4.0%"),
            ("Set-Y", "8.0%", "4.0%", "2.0%"),
        ])
        q = (
            "In Table 6, Set-X changes from 16.0% before calibration to 4.0% with temperature scaling. "
            "What is the absolute drop and the relative reduction from the uncalibrated value?"
        )
        table = find_table_evidence(self.pdf, q, [{"page_start": n, "page_end": n}])
        answer = find_relative_calibration_drop(self.pdf, table, q)
        self.assertIn("12,0 điểm phần trăm", answer)
        self.assertIn("75,00%", answer)
        self.assertIsNone(find_relative_calibration_drop(self.pdf, table, q.replace("4.0%", "6.0%")))

    def test_named_rows_report_absolute_gap_and_equal_metric(self):
        n = self.write_table([
            ("Models", "Steps", "Time", "BLEU", "Avg"),
            ("Atlas", "12k", "11h", "22.4", "91.1"),
            ("Jade", "9k", "10h", "25.9", "91.1"),
        ])

        result, regions = self.change("Did Jade improve BLEU and Avg compared to Atlas in Table 6?", n)

        self.assertIn("BLEU tăng 3,5 điểm", result)
        self.assertIn("Avg giữ nguyên ở 91,1", result)
        self.assertIn("Jade (9k bước, 10h)", result)
        self.assertEqual(regions[0]["page"], 1)

    def test_paired_score_uses_the_order_printed_in_the_document(self):
        rows = [
            ("", "SQuAD2.0", "Avg"),
            ("No additional data", "70.0/81.2", "82.1"),
            ("With additional data", "74.2/80.1", "83.3"),
        ]
        question = "Thêm dữ liệu có cải thiện mọi chỉ số trong Bảng 6? Đối chiếu SQuAD2.0 F1 và Avg."
        n = self.write_table(rows)
        self.assertIsNone(self.change(question, n))

        n = self.write_table(rows, note="Throughout the tables we print the two numbers of EM and F1 for each SQuAD.")
        result, regions = self.change(question, n)
        self.assertIn("Không. SQuAD2.0 F1 giảm 1,1 điểm (81,2 → 80,1)", result)
        self.assertIn("Avg tăng 1,2 điểm", result)
        self.assertEqual([region["page"] for region in regions], [2, 1])
