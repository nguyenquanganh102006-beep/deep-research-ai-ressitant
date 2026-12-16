import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.table_evidence import find_table_evidence


class RomanTableTest(unittest.TestCase):
    def test_focused_table_includes_all_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "roman.pdf"
            with pymupdf.open() as doc:
                page = doc.new_page()
                for i, row in enumerate(
                    [
                        ("Model", "Time", "Accuracy"),
                        ("Blue", "17.3", "74.9"),
                        ("Green", "22.1", "92.4"),
                    ]
                ):
                    for x, value in zip((50, 130, 205), row, strict=True):
                        page.insert_text((x, 70 + 16 * i), value)
                page.insert_text((50, 120), "Table XIV: Performance by model.")
                doc.save(path)
            hits = [{"page_start": 1, "page_end": 1}]
            question = "Bảng XIV cho biết gì?"
            self.assertIsNone(find_table_evidence(path, question, hits))
            self.assertIsNone(
                find_table_evidence(path, "Table XI?", hits, roman_labels=True)
            )
            result = find_table_evidence(path, question, hits, roman_labels=True)
            with pymupdf.open(path) as doc:
                text = doc[0].get_text(clip=pymupdf.Rect(result["bbox"]))
                for required in ("Accuracy", "Blue", "Green", "92.4", "Table XIV"):
                    self.assertIn(required, text)
