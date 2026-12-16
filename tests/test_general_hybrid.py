import unittest
from unittest.mock import Mock

import pymupdf

from general_qa.evidence import Region
from general_qa.table_hybrid import read_table


class HybridTests(unittest.TestCase):
    def setUp(self):
        self.doc = pymupdf.open()
        self.doc.new_page()
        self.doc.new_page().insert_text((10, 40), "Beta 8")
        self.client = Mock()
        self.response = self.client.chat.return_value
        self.response.done_reason = "stop"
        self.response.message.content = "Beta 8"
        self.region = Region(2, (0, 0, 100, 60), "Beta 8", "table")

    def run_reader(self, region):
        from unittest.mock import patch

        with patch("general_qa.table_hybrid.pymupdf.open", return_value=self.doc):
            return read_table("Which?", "input.pdf", region, self.client, "model")

    def test_citation(self):
        result = self.run_reader(self.region)
        self.assertEqual(result["citations"], [2])
        self.assertEqual(result["table_evidence"], self.region.source())
        self.assertEqual(result["answer"], "Beta 8 [Trang 2]")
        msg = self.client.chat.call_args.kwargs["messages"][-1]
        self.assertIn("Beta 8", msg["content"])
        self.assertTrue(msg["images"][0].startswith(b"\x89PNG"))

    def test_invalid_crop(self):
        self.assertIsNone(self.run_reader(Region(2, (-10, 0, 20, 30), "test", "table")))
        self.client.chat.assert_not_called()

    def test_truncated(self):
        self.response.done_reason = "length"
        self.assertIsNone(self.run_reader(self.region))

    def test_fake_page(self):
        self.response.message.content = "Beta 8 [Trang 3]"
        self.assertIsNone(self.run_reader(self.region))

    def test_operand_guard(self):
        from general_qa.table_hybrid import verify_difference

        words = [(10, 0, 20, 10, "9.4"), (10, 20, 20, 30, "6.2")]
        text = "Gain **1.8 points** (9.4 - 6.2)"
        answer, cells = verify_difference(text, words, 4)
        self.assertEqual(answer, "Gain **3.2 points** (9.4 - 6.2)")
        self.assertEqual([c["quote"] for c in cells], ["9.4", "6.2"])
        for invalid in (words[:1], words + words, [words[0], (40, 20, 50, 30, "6.2")]):
            self.assertEqual(verify_difference(text, invalid, 4), (text, []))
        for other in ("1.8% (9.4 - 6.2)", "1.8 points (9.4 - 6.2 + 2)"):
            self.assertEqual(verify_difference(other, words, 4), (other, []))

    def test_table_scope(self):
        from general_qa.table_hybrid import try_vision

        region = Region(2, (0, 0, 100, 60), "Table III: Beta 8", "table")
        for question in ("Explain Beta", "Table II Beta?", "Table III and Table IV?"):
            self.assertIsNone(
                try_vision(question, None, region, self.client, "qwen3.5:4b", 45)
            )
        self.assertIsNone(
            try_vision(
                "Table III?",
                None,
                Region(2, region.box, region.text, "table", False),
                self.client,
                "qwen3.5:4b",
                45,
            )
        )
        self.client.chat.assert_not_called()

    def test_unsupported(self):
        from general_qa.table_hybrid import supported_reading

        words = [(0, 0, 1, 1, "7.2")]
        self.assertFalse(supported_reading("Thiếu dữ liệu 7.2", words))
        self.assertFalse(supported_reading("99.8", words))
        self.assertTrue(supported_reading("Score 7.2.", words))

    def test_multiple_sources(self):
        from general_qa.table_hybrid import try_vision

        region = Region(2, (0, 0, 100, 60), "Table 4: Beta 8", "table")
        for q in (
            "Table 4/F.2.4?",
            "Đối chiếu Bảng 4 với phụ lục.",
            "Table 4 and Fig. 8?",
            "Does the paper justify Table 4?",
        ):
            self.assertIsNone(
                try_vision(q, None, region, self.client, "qwen3.5:4b", 45)
            )
        self.client.chat.assert_not_called()
