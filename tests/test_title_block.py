import tempfile
import unittest
from pathlib import Path

import pymupdf

from general_qa.evidence import collect


class TitleBlockTests(unittest.TestCase):
    def test_header_when_only_second_page_retrieved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.pdf"
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((50, 60), "Solar Observations in Spring\nA. Researcher")
                pdf.new_page().insert_text((50, 60), "Experimental measurements and data.")
                pdf.save(path)
            for q in ("Tên bài báo là gì?", "Who wrote this article?"):
                regions = collect(path, q, [{"page_start": 2, "page_end": 2, "content": "Data"}])
                self.assertEqual(regions[0].page, 1)
                self.assertIn("A. Researcher", regions[0].text)

    def test_anchored_captions(self):
        from general_qa.evidence import caption_context
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "labels.pdf"
            with pymupdf.open() as pdf:
                for label in ("Table 10: Wrong label", "Table 1: Evaluation metrics", "Fig. 2. Data processing"):
                    pdf.new_page().insert_text((40, 60), label)
                pdf.save(path)
            self.assertEqual(caption_context(path, "Bảng 1 so sánh những gì?")[0].page, 2)
            self.assertEqual(caption_context(path, "Explain Figure 2")[0].page, 3)
            self.assertFalse(caption_context(path, "What is the exact accuracy for X in Table 1?"))

    def test_table_caption_without_colon_keeps_column_names(self):
        from general_qa.evidence import caption_context
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "columns.pdf"
            with pymupdf.open() as pdf:
                page = pdf.new_page()
                page.insert_text((30, 40), "Table 3 Comparison of solvers")
                page.insert_text((30, 70), "Runtime     Error")
                pdf.save(path)
            regions = caption_context(path, "What does Table 3 compare?")
            self.assertTrue(any("Runtime" in r.text for r in regions))
