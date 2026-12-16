import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.survey_evidence import find_study_protocol


class StudyProtocolTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pdf = Path(folder.name) / "survey.pdf"
        self.table = {
            "section": "Table 5",
            "page_start": 1,
            "content": "Table 5. Further details in Appendix B.2.\n\nMethod A  72%",
        }
        self.question = "Có bao nhiêu lượt trả lời được dùng cho tỷ lệ trong Bảng 5?"

    def write_pdf(self, protocol, appendix=""):
        with pymupdf.open() as document:
            document.new_page().insert_text((50, 50), "Table 5. Preference scores.")
            methods = document.new_page()
            methods.insert_text((50, 50), "B.2 Human Evaluation")
            methods.insert_text((50, 73), protocol)
            if appendix:
                document.new_page().insert_text((50, 50), appendix)
            document.save(self.pdf)

    def test_follows_caption_and_keeps_choices_distinct_from_response_count(self):
        self.write_pdf(
            "In Table 5 we used a two-alternative forced-choice design.\n"
            "Task-1 subjects selected one of two images."
        )

        excerpt, answer = find_study_protocol(self.pdf, self.table, self.question)

        self.assertEqual(excerpt["page_start"], 2)
        self.assertEqual(excerpt["section"], "B.2 Human Evaluation")
        self.assertIn("giữa hai phương án", answer)
        self.assertIn("chưa nêu tổng số lượt trả lời", answer)
        self.assertIn("[Trang 1] [Trang 2]", answer)
        self.assertIsNone(find_study_protocol(self.pdf, self.table, "What percentage did Method A get in Table 5?"))

    def test_does_not_rule_out_a_reported_count(self):
        protocol = "In Table 5 we used a two-alternative forced-choice design."
        for count_text in ("We collected 200 participant responses.", "Sample size: 200."):
            with self.subTest(count_text=count_text):
                self.write_pdf(protocol + "\n" + count_text)
                excerpt, answer = find_study_protocol(self.pdf, self.table, self.question)
                self.assertIn(count_text, excerpt["content"])
                self.assertIsNone(answer)

        self.write_pdf(protocol, "For Table 5, we retained 180 valid votes.")
        excerpt, answer = find_study_protocol(self.pdf, self.table, self.question)
        self.assertEqual(excerpt["reported_counts"][0]["page_start"], 3)
        self.assertIn("180 valid votes", excerpt["reported_counts"][0]["content"])
        self.assertIsNone(answer)

        self.write_pdf(protocol)
        table = {**self.table, "content": self.table["content"] + "\nResponses: 180."}
        self.assertIsNone(find_study_protocol(self.pdf, table, self.question)[1])

    def test_ignores_protocol_for_different_or_multiple_tables(self):
        for reference in ("Table 6", "Table 5 and Table 6"):
            with self.subTest(reference=reference):
                self.write_pdf(f"In {reference} we used a two-alternative forced-choice design.")
                self.assertIsNone(find_study_protocol(self.pdf, self.table, self.question))
